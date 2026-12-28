import os
import random
import sqlite3
import threading
import time
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timedelta
from typing import Optional
from zoneinfo import ZoneInfo

import uvicorn
from fastapi import FastAPI, Query

def _resolve_db_path() -> str:
    env = os.environ.get("WB_DB_PATH")
    if env:
        return env
    here = os.path.dirname(os.path.abspath(__file__))
    if os.access(here, os.W_OK):
        return os.path.join(here, "wb_data.db")
    return os.path.join("/tmp", "wb_data.db")


DB_PATH = _resolve_db_path()
CATALOG_VERSION = "accessories-v3"
API_PORT = int(os.environ.get("API_PORT", "8000"))
MSK = ZoneInfo("Europe/Moscow")

WAREHOUSES = [
    "Коледино",
    "Электросталь",
    "Казань",
    "Краснодар",
    "Санкт-Петербург Уткина Заводь",
    "Екатеринбург",
]

WAREHOUSE_WEIGHTS = [0.30, 0.24, 0.16, 0.12, 0.10, 0.08]

# 24 реалистичных псевдо-артикула (структура и категории как в реальных выгрузках WB)
# (supplierArticle, nmId, brand, subject, base_price, discount_pct, daily_demand, buyout_rate, low_stock_flag)
CATALOG = [
    # VOLTIX: зарядки, кабели, повербанки
    ("VX-GAN65", 512340101, "VOLTIX", "Зарядные устройства", 2490.0, 30, 9.5, 0.93, False),
    ("VX-GAN30", 512340102, "VOLTIX", "Зарядные устройства", 1590.0, 28, 12.0, 0.94, True),
    ("VX-CC100", 512340201, "VOLTIX", "Кабели USB", 690.0, 25, 18.0, 0.95, False),
    ("VX-CL2M", 512340202, "VOLTIX", "Кабели USB", 590.0, 22, 15.5, 0.94, False),
    ("VX-PB10", 512340301, "VOLTIX", "Внешние аккумуляторы", 2390.0, 27, 7.5, 0.91, False),
    ("VX-PB20", 512340302, "VOLTIX", "Внешние аккумуляторы", 3490.0, 30, 5.8, 0.90, True),
    ("VX-CAR45", 512340103, "VOLTIX", "Зарядные устройства", 1290.0, 25, 8.0, 0.93, False),
    ("VX-CTL1", 512340203, "VOLTIX", "Кабели USB", 450.0, 20, 14.0, 0.95, False),
    # CASEPRO: чехлы и защитные стекла
    ("CP-SIL15", 623450101, "CASEPRO", "Чехлы для телефонов", 890.0, 35, 16.0, 0.88, False),
    ("CP-MAG15", 623450102, "CASEPRO", "Чехлы для телефонов", 1490.0, 32, 10.5, 0.87, True),
    ("CP-BOOK", 623450103, "CASEPRO", "Чехлы для телефонов", 1190.0, 30, 7.0, 0.86, False),
    ("CP-ARM", 623450104, "CASEPRO", "Чехлы для телефонов", 1790.0, 33, 5.5, 0.85, False),
    ("CP-GL9H", 623450201, "CASEPRO", "Защитные стекла", 450.0, 30, 22.0, 0.92, False),
    ("CP-GLPR", 623450202, "CASEPRO", "Защитные стекла", 690.0, 32, 13.0, 0.91, True),
    ("CP-GLCAM", 623450203, "CASEPRO", "Защитные стекла", 390.0, 25, 9.5, 0.93, False),
    ("CP-GLMAT", 623450204, "CASEPRO", "Защитные стекла", 590.0, 28, 8.0, 0.92, False),
    # MAGHOLD: держатели, MagSafe-зарядки и повербанки
    ("MH-VENT", 734560101, "MAGHOLD", "Держатели для телефонов", 990.0, 30, 11.0, 0.92, False),
    ("MH-DASH", 734560102, "MAGHOLD", "Держатели для телефонов", 1290.0, 32, 8.5, 0.91, True),
    ("MH-BIKE", 734560103, "MAGHOLD", "Держатели для телефонов", 890.0, 28, 6.0, 0.90, False),
    ("MH-QI15", 734560104, "MAGHOLD", "Держатели для телефонов", 1890.0, 35, 7.2, 0.89, False),
    ("MH-MSCH", 734560201, "MAGHOLD", "Зарядные устройства", 3190.0, 30, 5.0, 0.90, False),
    ("MH-MSPB", 734560301, "MAGHOLD", "Внешние аккумуляторы", 3990.0, 32, 6.5, 0.89, False),
    ("MH-MSPB2", 734560302, "MAGHOLD", "Внешние аккумуляторы", 4790.0, 35, 3.8, 0.88, False),
    ("MH-CMAG", 734560204, "MAGHOLD", "Кабели USB", 790.0, 25, 9.0, 0.94, False),
]

CATALOG_BY_NM = {item[1]: item for item in CATALOG}

_db_lock = threading.Lock()
_stop_event = threading.Event()
_started_at = time.time()


def get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def _reset_db_if_stale() -> None:
    """Удаляет старую базу, если в ней другой каталог (например, из прошлой версии проекта)."""
    if not os.path.exists(DB_PATH):
        return
    stale = True
    try:
        c = sqlite3.connect(DB_PATH)
        row = c.execute("SELECT value FROM meta WHERE key = 'catalog_version'").fetchone()
        stale = not row or row[0] != CATALOG_VERSION
        if not stale:
            tz_row = c.execute("SELECT value FROM meta WHERE key = 'timezone'").fetchone()
            stale = not tz_row or tz_row[0] != "Europe/Moscow"
        if not stale:
            known = {item[2] for item in CATALOG}
            brands = {r[0] for r in c.execute("SELECT DISTINCT brand FROM orders")}
            stale = bool(brands - known)
        c.close()
    except Exception:
        stale = True
    if stale:
        for suffix in ("", "-wal", "-shm", "-journal"):
            try:
                os.remove(DB_PATH + suffix)
            except FileNotFoundError:
                pass


def init_db() -> None:
    _reset_db_if_stale()
    with _db_lock:
        conn = get_conn()
        cur = conn.cursor()
        cur.executescript(
            """
            CREATE TABLE IF NOT EXISTS orders (
                srid TEXT PRIMARY KEY,
                date TEXT NOT NULL,
                lastChangeDate TEXT NOT NULL,
                warehouseName TEXT NOT NULL,
                supplierArticle TEXT NOT NULL,
                nmId INTEGER NOT NULL,
                brand TEXT NOT NULL,
                subject TEXT NOT NULL,
                totalPrice REAL NOT NULL,
                discountPercent INTEGER NOT NULL,
                finishedPrice REAL NOT NULL,
                isCancel INTEGER NOT NULL DEFAULT 0,
                cancelDate TEXT NOT NULL DEFAULT '0001-01-01T00:00:00'
            );

            CREATE TABLE IF NOT EXISTS sales (
                saleID TEXT PRIMARY KEY,
                srid TEXT NOT NULL,
                date TEXT NOT NULL,
                lastChangeDate TEXT NOT NULL,
                warehouseName TEXT NOT NULL,
                supplierArticle TEXT NOT NULL,
                nmId INTEGER NOT NULL,
                brand TEXT NOT NULL,
                subject TEXT NOT NULL,
                finishedPrice REAL NOT NULL,
                forPay REAL NOT NULL
            );

            CREATE TABLE IF NOT EXISTS stocks (
                nmId INTEGER NOT NULL,
                warehouseName TEXT NOT NULL,
                lastChangeDate TEXT NOT NULL,
                supplierArticle TEXT NOT NULL,
                brand TEXT NOT NULL,
                subject TEXT NOT NULL,
                quantity INTEGER NOT NULL,
                inWayToClient INTEGER NOT NULL,
                inWayFromClient INTEGER NOT NULL,
                quantityFull INTEGER NOT NULL,
                Price REAL NOT NULL,
                Discount INTEGER NOT NULL,
                PRIMARY KEY (nmId, warehouseName)
            );

            CREATE TABLE IF NOT EXISTS meta (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );

            CREATE INDEX IF NOT EXISTS idx_orders_date ON orders(date);
            CREATE INDEX IF NOT EXISTS idx_orders_nm ON orders(nmId);
            CREATE INDEX IF NOT EXISTS idx_sales_date ON sales(date);
            CREATE INDEX IF NOT EXISTS idx_sales_nm ON sales(nmId);
            """
        )
        cur.execute("INSERT OR REPLACE INTO meta (key, value) VALUES ('catalog_version', ?)", (CATALOG_VERSION,))
        cur.execute("INSERT OR REPLACE INTO meta (key, value) VALUES ('timezone', ?)", ("Europe/Moscow",))
        conn.commit()
        conn.close()


def _make_srid() -> str:
    return f"wb.{uuid.uuid4().hex[:18]}"


def _make_sale_id() -> str:
    return f"S{random.randint(1000000000, 9999999999)}"


def now_msk() -> datetime:
    return datetime.now(MSK).replace(tzinfo=None, microsecond=0)


def _iso(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%dT%H:%M:%S")


def seed_if_empty() -> None:
    with _db_lock:
        conn = get_conn()
        cur = conn.cursor()
        count = cur.execute("SELECT COUNT(*) FROM orders").fetchone()[0]
        if count > 0:
            conn.close()
            return

        rng = random.Random(42)
        now = now_msk()
        start_day = (now - timedelta(days=29)).replace(hour=0, minute=0, second=0)

        orders_rows = []
        sales_rows = []
        in_way_counts: dict[tuple[int, str], int] = {}

        for day_offset in range(30):
            day_dt = start_day + timedelta(days=day_offset)
            # Небольшая сезонность по дням недели (пт-вс чуть выше)
            dow_mult = 1.15 if day_dt.weekday() in (4, 5, 6) else 0.95
            is_today = day_dt.date() == now.date()
            max_sec = max(60, int((now - day_dt).total_seconds())) if is_today else 86399

            for item in CATALOG:
                art, nm_id, brand, subject, base_price, disc, daily_demand, buyout_rate, _ = item
                expected = daily_demand * dow_mult * (max_sec / 86400.0)
                n_orders = max(0, int(rng.gauss(expected, max(1.0, expected * 0.28)) + 0.5))

                for _ in range(n_orders):
                    sec = rng.randint(0, max_sec)
                    order_dt = day_dt + timedelta(seconds=sec)
                    wh = rng.choices(WAREHOUSES, weights=WAREHOUSE_WEIGHTS, k=1)[0]

                    # Небольшие колебания скидки +/- 2%
                    cur_disc = max(10, min(60, disc + rng.choice([-2, 0, 0, 2])))
                    finished = round(base_price * (1 - cur_disc / 100.0), 2)
                    srid = f"wb.{rng.getrandbits(72):018x}"

                    age_hours = (now - order_dt).total_seconds() / 3600.0
                    is_cancel = 0
                    cancel_date = "0001-01-01T00:00:00"
                    last_change = order_dt

                    delay_h = rng.randint(24, 60)
                    if order_dt + timedelta(hours=delay_h) <= now:
                        # Заказ уже доехал до ПВЗ и завершился выкупом или отменой
                        if rng.random() < buyout_rate:
                            sale_dt = order_dt + timedelta(hours=delay_h)
                            last_change = sale_dt
                            for_pay = round(finished * rng.uniform(0.76, 0.82), 2)
                            sales_rows.append(
                                (
                                    f"S{rng.randint(1000000000, 9999999999)}",
                                    srid,
                                    _iso(sale_dt),
                                    _iso(sale_dt),
                                    wh,
                                    art,
                                    nm_id,
                                    brand,
                                    subject,
                                    finished,
                                    for_pay,
                                )
                            )
                        else:
                            is_cancel = 1
                            c_dt = min(now, order_dt + timedelta(hours=rng.randint(2, delay_h)))
                            cancel_date = _iso(c_dt)
                            last_change = c_dt
                    else:
                        # Часть свежих заказов уже выкупили/отменили, часть ещё в пути
                        roll = rng.random()
                        if age_hours > 8 and roll < 0.35:
                            sale_dt = min(now, order_dt + timedelta(hours=rng.uniform(4, age_hours)))
                            last_change = sale_dt
                            for_pay = round(finished * rng.uniform(0.76, 0.82), 2)
                            sales_rows.append(
                                (
                                    f"S{rng.randint(1000000000, 9999999999)}",
                                    srid,
                                    _iso(sale_dt),
                                    _iso(sale_dt),
                                    wh,
                                    art,
                                    nm_id,
                                    brand,
                                    subject,
                                    finished,
                                    for_pay,
                                )
                            )
                        elif roll < 0.06:
                            is_cancel = 1
                            c_dt = min(now, order_dt + timedelta(minutes=rng.randint(15, 180)))
                            cancel_date = _iso(c_dt)
                            last_change = c_dt
                        else:
                            in_way_counts[(nm_id, wh)] = in_way_counts.get((nm_id, wh), 0) + 1

                    orders_rows.append(
                        (
                            srid,
                            _iso(order_dt),
                            _iso(last_change),
                            wh,
                            art,
                            nm_id,
                            brand,
                            subject,
                            base_price,
                            cur_disc,
                            finished,
                            is_cancel,
                            cancel_date,
                        )
                    )

        # Генерируем остатки по складам: для части артикулов специально мало (< 5 дней продаж)
        stocks_rows = []
        now_iso = _iso(now)
        for item in CATALOG:
            art, nm_id, brand, subject, base_price, disc, daily_demand, _, low_stock = item
            target_days = rng.uniform(1.6, 4.3) if low_stock else rng.uniform(10.0, 32.0)
            total_qty = max(4, int(round(daily_demand * target_days)))
            active_whs = WAREHOUSES[:4] if daily_demand >= 7 else WAREHOUSES[:3]
            weights = WAREHOUSE_WEIGHTS[: len(active_whs)]
            w_sum = sum(weights)

            remaining = total_qty
            for idx, wh in enumerate(active_whs):
                if idx == len(active_whs) - 1:
                    qty = max(0, remaining)
                else:
                    qty = max(0, int(round(total_qty * (weights[idx] / w_sum))))
                    remaining -= qty
                in_way_to = in_way_counts.get((nm_id, wh), rng.randint(1, 5))
                in_way_from = rng.randint(0, 2)
                qty_full = qty + in_way_to + in_way_from
                stocks_rows.append(
                    (
                        nm_id,
                        wh,
                        now_iso,
                        art,
                        brand,
                        subject,
                        qty,
                        in_way_to,
                        in_way_from,
                        qty_full,
                        base_price,
                        disc,
                    )
                )

        cur.executemany(
            """
            INSERT OR IGNORE INTO orders (
                srid, date, lastChangeDate, warehouseName, supplierArticle, nmId,
                brand, subject, totalPrice, discountPercent, finishedPrice, isCancel, cancelDate
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            orders_rows,
        )
        cur.executemany(
            """
            INSERT OR IGNORE INTO sales (
                saleID, srid, date, lastChangeDate, warehouseName, supplierArticle,
                nmId, brand, subject, finishedPrice, forPay
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            sales_rows,
        )
        cur.executemany(
            """
            INSERT OR REPLACE INTO stocks (
                nmId, warehouseName, lastChangeDate, supplierArticle, brand, subject,
                quantity, inWayToClient, inWayFromClient, quantityFull, Price, Discount
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            stocks_rows,
        )
        conn.commit()
        conn.close()


def _generate_live_events() -> None:
    """Каждые 3–5 секунд добавляет 1–2 новых события (заказ, выкуп или отмена) и обновляет остаток."""
    while not _stop_event.is_set():
        time.sleep(random.uniform(3.0, 5.0))
        if _stop_event.is_set():
            break

        now = now_msk()
        now_iso = _iso(now)
        n_events = random.choice([1, 1, 2])

        with _db_lock:
            conn = get_conn()
            cur = conn.cursor()
            try:
                for _ in range(n_events):
                    event_type = random.choices(["order", "sale", "cancel"], weights=[0.52, 0.40, 0.08], k=1)[0]

                    if event_type == "order":
                        item = random.choices(CATALOG, weights=[c[6] for c in CATALOG], k=1)[0]
                        art, nm_id, brand, subject, base_price, disc, _, _, _ = item
                        wh_row = cur.execute(
                            "SELECT warehouseName, quantity, inWayToClient, inWayFromClient FROM stocks WHERE nmId = ? AND quantity > 0 ORDER BY quantity DESC LIMIT 1",
                            (nm_id,),
                        ).fetchone()
                        wh = wh_row["warehouseName"] if wh_row else random.choices(WAREHOUSES, weights=WAREHOUSE_WEIGHTS, k=1)[0]
                        finished = round(base_price * (1 - disc / 100.0), 2)
                        srid = _make_srid()

                        cur.execute(
                            """
                            INSERT INTO orders (
                                srid, date, lastChangeDate, warehouseName, supplierArticle, nmId,
                                brand, subject, totalPrice, discountPercent, finishedPrice, isCancel, cancelDate
                            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, '0001-01-01T00:00:00')
                            """,
                            (srid, now_iso, now_iso, wh, art, nm_id, brand, subject, base_price, disc, finished),
                        )

                        if wh_row:
                            new_qty = max(0, wh_row["quantity"] - 1)
                            new_to = wh_row["inWayToClient"] + 1
                            new_full = new_qty + new_to + wh_row["inWayFromClient"]
                            cur.execute(
                                """
                                UPDATE stocks
                                SET quantity = ?, inWayToClient = ?, quantityFull = ?, lastChangeDate = ?
                                WHERE nmId = ? AND warehouseName = ?
                                """,
                                (new_qty, new_to, new_full, now_iso, nm_id, wh),
                            )

                    elif event_type == "sale":
                        # Выкуп одного из недавних незакрытых заказов
                        pending = cur.execute(
                            """
                            SELECT o.srid, o.warehouseName, o.supplierArticle, o.nmId, o.brand, o.subject, o.finishedPrice
                            FROM orders o
                            LEFT JOIN sales s ON s.srid = o.srid
                            WHERE o.isCancel = 0 AND s.srid IS NULL
                            ORDER BY o.date DESC
                            LIMIT 40
                            """
                        ).fetchall()
                        if pending:
                            row = random.choice(pending)
                            for_pay = round(row["finishedPrice"] * random.uniform(0.76, 0.82), 2)
                            cur.execute(
                                """
                                INSERT OR IGNORE INTO sales (
                                    saleID, srid, date, lastChangeDate, warehouseName, supplierArticle,
                                    nmId, brand, subject, finishedPrice, forPay
                                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                                """,
                                (
                                    _make_sale_id(),
                                    row["srid"],
                                    now_iso,
                                    now_iso,
                                    row["warehouseName"],
                                    row["supplierArticle"],
                                    row["nmId"],
                                    row["brand"],
                                    row["subject"],
                                    row["finishedPrice"],
                                    for_pay,
                                ),
                            )
                            cur.execute("UPDATE orders SET lastChangeDate = ? WHERE srid = ?", (now_iso, row["srid"]))
                            cur.execute(
                                """
                                UPDATE stocks
                                SET inWayToClient = MAX(0, inWayToClient - 1),
                                    quantityFull = MAX(0, quantity + MAX(0, inWayToClient - 1) + inWayFromClient),
                                    lastChangeDate = ?
                                WHERE nmId = ? AND warehouseName = ?
                                """,
                                (now_iso, row["nmId"], row["warehouseName"]),
                            )

                    else:
                        # Отмена одного из свежих незакрытых заказов
                        pending = cur.execute(
                            """
                            SELECT o.srid, o.warehouseName, o.nmId
                            FROM orders o
                            LEFT JOIN sales s ON s.srid = o.srid
                            WHERE o.isCancel = 0 AND s.srid IS NULL
                            ORDER BY o.date DESC
                            LIMIT 30
                            """
                        ).fetchall()
                        if pending:
                            row = random.choice(pending)
                            cur.execute(
                                "UPDATE orders SET isCancel = 1, cancelDate = ?, lastChangeDate = ? WHERE srid = ?",
                                (now_iso, now_iso, row["srid"]),
                            )
                            cur.execute(
                                """
                                UPDATE stocks
                                SET inWayToClient = MAX(0, inWayToClient - 1),
                                    inWayFromClient = inWayFromClient + 1,
                                    quantityFull = quantity + MAX(0, inWayToClient - 1) + inWayFromClient + 1,
                                    lastChangeDate = ?
                                WHERE nmId = ? AND warehouseName = ?
                                """,
                                (now_iso, row["nmId"], row["warehouseName"]),
                            )

                conn.commit()
            finally:
                conn.close()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    seed_if_empty()
    _stop_event.clear()
    worker = threading.Thread(target=_generate_live_events, daemon=True)
    worker.start()
    yield
    _stop_event.set()


app = FastAPI(title="WB Монитор — локальный API шлюз", version="1.0.0", lifespan=lifespan)


@app.get("/api/health")
def health():
    with _db_lock:
        conn = get_conn()
        cur = conn.cursor()
        orders_cnt = cur.execute("SELECT COUNT(*) FROM orders").fetchone()[0]
        sales_cnt = cur.execute("SELECT COUNT(*) FROM sales").fetchone()[0]
        stocks_cnt = cur.execute("SELECT COUNT(*) FROM stocks").fetchone()[0]
        last_order = cur.execute("SELECT MAX(lastChangeDate) FROM orders").fetchone()[0]
        last_sale = cur.execute("SELECT MAX(lastChangeDate) FROM sales").fetchone()[0]
        conn.close()
    last_event = max(filter(None, [last_order, last_sale]), default=None)
    return {
        "status": "ok",
        "orders_count": orders_cnt,
        "sales_count": sales_cnt,
        "stocks_count": stocks_cnt,
        "last_event_at": last_event,
        "uptime_sec": int(time.time() - _started_at),
    }


@app.get("/api/v1/supplier/orders")
def get_orders(dateFrom: Optional[str] = Query(default=None)):
    with _db_lock:
        conn = get_conn()
        cur = conn.cursor()
        if dateFrom:
            rows = cur.execute(
                """
                SELECT date, lastChangeDate, warehouseName, supplierArticle, nmId, brand, subject,
                       totalPrice, discountPercent, finishedPrice, isCancel, cancelDate, srid
                FROM orders
                WHERE date >= ?
                ORDER BY date ASC
                """,
                (dateFrom,),
            ).fetchall()
        else:
            rows = cur.execute(
                """
                SELECT date, lastChangeDate, warehouseName, supplierArticle, nmId, brand, subject,
                       totalPrice, discountPercent, finishedPrice, isCancel, cancelDate, srid
                FROM orders
                ORDER BY date ASC
                """
            ).fetchall()
        conn.close()

    result = []
    for r in rows:
        d = dict(r)
        d["isCancel"] = bool(d["isCancel"])
        result.append(d)
    return result


@app.get("/api/v1/supplier/sales")
def get_sales(dateFrom: Optional[str] = Query(default=None)):
    with _db_lock:
        conn = get_conn()
        cur = conn.cursor()
        if dateFrom:
            rows = cur.execute(
                """
                SELECT date, lastChangeDate, warehouseName, supplierArticle, nmId, brand, subject,
                       finishedPrice, forPay, saleID, srid
                FROM sales
                WHERE date >= ?
                ORDER BY date ASC
                """,
                (dateFrom,),
            ).fetchall()
        else:
            rows = cur.execute(
                """
                SELECT date, lastChangeDate, warehouseName, supplierArticle, nmId, brand, subject,
                       finishedPrice, forPay, saleID, srid
                FROM sales
                ORDER BY date ASC
                """
            ).fetchall()
        conn.close()
    return [dict(r) for r in rows]


@app.get("/api/v1/supplier/stocks")
def get_stocks(dateFrom: Optional[str] = Query(default=None)):
    with _db_lock:
        conn = get_conn()
        cur = conn.cursor()
        if dateFrom:
            rows = cur.execute(
                """
                SELECT lastChangeDate, warehouseName, supplierArticle, nmId, brand, subject,
                       quantity, inWayToClient, inWayFromClient, quantityFull, Price, Discount
                FROM stocks
                WHERE lastChangeDate >= ?
                ORDER BY nmId ASC, warehouseName ASC
                """,
                (dateFrom,),
            ).fetchall()
        else:
            rows = cur.execute(
                """
                SELECT lastChangeDate, warehouseName, supplierArticle, nmId, brand, subject,
                       quantity, inWayToClient, inWayFromClient, quantityFull, Price, Discount
                FROM stocks
                ORDER BY nmId ASC, warehouseName ASC
                """
            ).fetchall()
        conn.close()
    return [dict(r) for r in rows]


if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=API_PORT, log_level="warning")
