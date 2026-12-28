import os
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pandas as pd
import plotly.graph_objects as go
import requests
import streamlit as st

API_BASE_URL = os.environ.get("WB_API_URL", "http://127.0.0.1:8000").rstrip("/")
WB_API_TOKEN = os.environ.get("WB_API_TOKEN", "")

st.set_page_config(page_title="WB Монитор", layout="wide", initial_sidebar_state="collapsed")


def _is_local_api(url: str) -> bool:
    return url.startswith("http://127.0.0.1") or url.startswith("http://localhost")


@st.cache_resource(show_spinner=False)
def ensure_local_api(base_url: str) -> bool:
    """На Streamlit Cloud шлюз поднимается здесь же, в фоновом потоке."""
    import threading
    import time
    from urllib.parse import urlparse

    health = f"{base_url}/api/health"

    def alive() -> bool:
        try:
            return requests.get(health, timeout=0.5).status_code == 200
        except requests.RequestException:
            return False

    if alive():
        return True
    import uvicorn
    import wb_api_gateway

    port = urlparse(base_url).port or 8000
    server = uvicorn.Server(uvicorn.Config(wb_api_gateway.app, host="127.0.0.1", port=port, log_level="warning"))
    server.install_signal_handlers = lambda: None
    threading.Thread(target=server.run, name="wb-api-gateway", daemon=True).start()
    deadline = time.time() + 10
    while time.time() < deadline:
        if alive():
            return True
        time.sleep(0.2)
    return False


if "WB_API_URL" not in os.environ and _is_local_api(API_BASE_URL):
    ensure_local_api(API_BASE_URL)

# Палитра референса DataLens (YlGnBu) в тёмной теме
BG = "#12151B"
TILE = "#1B1F27"
BORDER = "#2A303C"
TEXT = "#E6E8EC"
MUTED = "#8E96A4"
GRID = "#262B35"
TEAL = "#41B6C4"
BLUE = "#1D91C0"
MINT = "#7FCDBB"
DBLUE = "#225EA8"
DEEP = "#1E3A8A"
LMINT = "#A1DAB4"
PALETTE = [BLUE, TEAL, MINT, DBLUE, DEEP, LMINT, "#0C2C84", "#C7E9B4"]
UP = "#34D399"
DOWN = "#EF4444"

st.markdown(
    f"""
    <style>
    .stApp {{ background-color: {BG}; color: {TEXT}; }}
    header[data-testid="stHeader"], [data-testid="stDecoration"], [data-testid="stToolbar"], [data-testid="stSidebar"], [data-testid="collapsedControl"] {{ display: none !important; height: 0 !important; }}
    .block-container {{ padding-top: 1.2rem !important; padding-bottom: 1.2rem; max-width: 1560px; }}
    div[data-testid="stVerticalBlock"] {{ gap: 14px !important; }}
    div[data-testid="stHorizontalBlock"] {{ gap: 14px !important; }}
    div[data-testid="stElementContainer"] {{ margin-bottom: 0 !important; }}
    .wb-title {{ font-size: 1.32rem; font-weight: 600; color: #F3F4F6; line-height: 1.3; padding-top: 4px; }}
    .wb-meta {{ font-size: 0.78rem; color: {MUTED}; margin-top: -2px; }}
    /* Вкладки с тонким синим подчёркиванием */
    div[data-baseweb="tab-list"] {{ gap: 22px; border-bottom: 1px solid {BORDER}; }}
    button[data-baseweb="tab"] {{ padding: 4px 0 6px 0; background: transparent; }}
    button[data-baseweb="tab"] p {{ font-size: 0.9rem; color: {MUTED}; }}
    button[data-baseweb="tab"][aria-selected="true"] p {{ color: {TEXT}; }}
    div[data-baseweb="tab-highlight"] {{ background-color: #4DA2F1; height: 2px; }}
    div[data-baseweb="tab-border"] {{ display: none; }}
    /* Плитки */
    .tile {{ background: {TILE}; border: 1px solid {BORDER}; border-radius: 6px; padding: 12px 16px; }}
    .kpi {{ height: 134px; display: flex; flex-direction: column; justify-content: space-between; margin: 0 0 16px 0; box-sizing: border-box; }}
    .kpi-label {{ font-size: 0.95rem; font-weight: 600; color: #F3F4F6; }}
    .kpi-hint {{ font-size: 0.74rem; color: {MUTED}; margin-bottom: 2px; }}
    .kpi-row {{ display: flex; align-items: center; gap: 10px; }}
    .kpi-value {{ font-size: 2.05rem; font-weight: 600; color: {TEAL}; line-height: 1.15; font-variant-numeric: tabular-nums; white-space: nowrap; }}
    .tri {{ font-size: 1.25rem; line-height: 1; }}
    .kpi-sub {{ font-size: 0.75rem; color: #B4BAC5; margin-top: 4px; font-variant-numeric: tabular-nums; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }}
    .kpi-sub b {{ color: #F3F4F6; font-weight: 700; }}
    .date-tile {{ margin: 0 0 16px 0; height: 134px; display: flex; flex-direction: column; justify-content: center; box-sizing: border-box; }}
    .date-big {{ font-size: 2.5rem; font-weight: 500; color: {MINT}; letter-spacing: 1px; line-height: 1.1; }}
    .tile-title {{ font-size: 0.86rem; font-weight: 600; color: #E6E8EC; margin: 0 0 4px 2px; }}
    /* Графики Plotly и таблица как плитки */
    div[data-testid="stPlotlyChart"] {{ background: {TILE}; border: 1px solid {BORDER}; border-radius: 6px; padding: 6px 6px 2px 6px; overflow: hidden; }}
    div[data-testid="stDataFrame"] {{ border: 1px solid {BORDER}; border-radius: 6px; }}
    div[data-testid="stVerticalBlockBorderWrapper"], div[data-testid="stLayoutWrapper"] > div[data-testid="stVerticalBlock"][height] {{ background: {TILE}; }}
    .st-key-tile_line, .st-key-tile_table, .st-key-tile_wh {{ background: {TILE}; border: 1px solid {BORDER}; border-radius: 6px; padding: 10px 12px 8px 12px; }}
    .st-key-tile_wh, .st-key-tile_line {{ height: 352px !important; min-height: 352px !important; max-height: 352px !important; flex: 0 0 352px !important; box-sizing: border-box !important; overflow: hidden; }}
    .st-key-tile_line div[data-testid="stPlotlyChart"], .st-key-tile_wh div[data-testid="stPlotlyChart"] {{ border: none; padding: 0; }}
    /* Контролы */
    div[data-baseweb="select"] > div, div[data-baseweb="input"] > div {{ background-color: {TILE} !important; border-color: {BORDER} !important; border-radius: 6px !important; }}
    div[data-testid="stWidgetLabel"] p {{ font-size: 0.78rem; color: {MUTED}; }}
    .stButton > button, .stDownloadButton > button {{ background-color: {TILE}; border: 1px solid {BORDER}; color: {TEXT}; border-radius: 6px; }}
    .stButton > button:hover, .stDownloadButton > button:hover {{ border-color: {BLUE}; color: #FFFFFF; background-color: #222733; }}
    div[data-testid="stCheckbox"] {{ padding-top: 8px; }}
    .wb-active-filter {{ font-size: 0.78rem; color: {MUTED}; padding-top: 6px; }}
    .wb-active-filter b {{ color: {TEXT}; font-weight: 600; }}
    </style>
    """,
    unsafe_allow_html=True,
)


MSK = ZoneInfo("Europe/Moscow")
FILTER_ALL = "Все"


def now_msk() -> datetime:
    return datetime.now(MSK).replace(tzinfo=None)


def fmt_int(val) -> str:
    return f"{int(round(val)):,}".replace(",", " ")


def fmt_rub(val) -> str:
    return f"{int(round(val)):,} ₽".replace(",", " ")


def fmt_short(val) -> str:
    v = float(val)
    if abs(v) >= 1_000_000:
        return f"{v / 1_000_000:.1f}M".replace(".", ",")
    if abs(v) >= 1_000:
        return f"{v / 1_000:.0f}K"
    return fmt_int(v)


def fmt_pct(val: float) -> str:
    return f"{val:.1f}%".replace(".", ",")


def _headers() -> dict:
    return {"Authorization": WB_API_TOKEN} if WB_API_TOKEN else {}


def fetch_api_data(date_from_iso: str):
    headers = _headers()
    health = {}
    try:
        r_h = requests.get(f"{API_BASE_URL}/api/health", headers=headers, timeout=3)
        if r_h.ok:
            health = r_h.json()
    except requests.RequestException:
        pass
    r_ord = requests.get(f"{API_BASE_URL}/api/v1/supplier/orders", params={"dateFrom": date_from_iso}, headers=headers, timeout=6)
    r_ord.raise_for_status()
    r_sal = requests.get(f"{API_BASE_URL}/api/v1/supplier/sales", params={"dateFrom": date_from_iso}, headers=headers, timeout=6)
    r_sal.raise_for_status()
    r_stk = requests.get(f"{API_BASE_URL}/api/v1/supplier/stocks", headers=headers, timeout=6)
    r_stk.raise_for_status()
    df_orders = pd.DataFrame(r_ord.json())
    df_sales = pd.DataFrame(r_sal.json())
    df_stocks = pd.DataFrame(r_stk.json())
    if not df_orders.empty:
        df_orders["date"] = pd.to_datetime(df_orders["date"])
        df_orders["isCancel"] = df_orders["isCancel"].astype(bool)
    if not df_sales.empty:
        df_sales["date"] = pd.to_datetime(df_sales["date"])
    return df_orders, df_sales, df_stocks, health


PERIODS = {"Сегодня": 1, "7 дней": 7, "14 дней": 14, "30 дней": 30}
PREV_LABEL = {"Сегодня": "Вчера", "7 дней": "Предыдущие 7 дней", "14 дней": "Предыдущие 14 дней", "30 дней": "Предыдущие 30 дней"}


def get_date_from(label: str):
    now = now_msk()
    days = PERIODS[label]
    start = (now - timedelta(days=days - 1)).replace(hour=0, minute=0, second=0, microsecond=0)
    return start, days


def base_layout(fig, height, **kw):
    fig.update_layout(
        height=height,
        paper_bgcolor=TILE,
        plot_bgcolor=TILE,
        font=dict(color=TEXT, size=11),
        hoverlabel=dict(bgcolor="#262B35", bordercolor="#3A404D", font=dict(color="#F3F4F6", size=12)),
        **kw,
    )
    return fig


# --- Шапка: название, мета, автообновление и кнопка ---
top_l, top_r1, top_r2 = st.columns([5.6, 1.45, 0.85], vertical_alignment="center")
with top_l:
    st.markdown('<div class="wb-title">WB Монитор</div>', unsafe_allow_html=True)
with top_r1:
    auto_refresh = st.checkbox("Автообновление (5 сек)", value=True)
with top_r2:
    if st.button("Обновить", width="stretch"):
        st.rerun()

try:
    r_meta = requests.get(f"{API_BASE_URL}/api/v1/supplier/stocks", headers=_headers(), timeout=4)
    meta_rows = r_meta.json() if r_meta.ok else []
except requests.RequestException:
    meta_rows = []
subjects_all = sorted({row["subject"] for row in meta_rows})
brands_all = sorted({row["brand"] for row in meta_rows})
warehouses_all = sorted({row["warehouseName"] for row in meta_rows})

if "filter_subject" not in st.session_state:
    st.session_state.filter_subject = FILTER_ALL
if "filter_brand" not in st.session_state:
    st.session_state.filter_brand = FILTER_ALL
pending_subject = st.session_state.pop("_pending_subject", None)
pending_brand = st.session_state.pop("_pending_brand", None)
if pending_subject is not None:
    st.session_state.filter_subject = pending_subject
if pending_brand is not None:
    st.session_state.filter_brand = pending_brand
if st.session_state.filter_subject not in ([FILTER_ALL] + subjects_all):
    st.session_state.filter_subject = FILTER_ALL
if st.session_state.filter_brand not in ([FILTER_ALL] + brands_all):
    st.session_state.filter_brand = FILTER_ALL

f1, f2, f3, f4, f5 = st.columns([1.0, 1.25, 1.15, 1.45, 1.65])
with f1:
    period_label = st.selectbox("Период", list(PERIODS.keys()), index=1)
with f2:
    sel_subject = st.selectbox("Группа", [FILTER_ALL] + subjects_all, key="filter_subject")
with f3:
    sel_brand = st.selectbox("Бренд", [FILTER_ALL] + brands_all, key="filter_brand")
with f4:
    sel_warehouse = st.selectbox("Склад", [FILTER_ALL] + warehouses_all)
with f5:
    search_query = st.text_input("Артикул / nmId", placeholder="Например, VX-GAN65 или 512340")


def reset_group_brand():
    st.session_state.filter_subject = FILTER_ALL
    st.session_state.filter_brand = FILTER_ALL
    st.session_state._treemap_sig = ()
    st.session_state._tm_nonce = int(st.session_state.get("_tm_nonce", 0)) + 1


if sel_subject != FILTER_ALL or sel_brand != FILTER_ALL:
    chip_l, chip_r = st.columns([5.6, 0.9], vertical_alignment="center")
    with chip_l:
        parts = []
        if sel_subject != FILTER_ALL:
            parts.append(f"Группа: <b>{sel_subject}</b>")
        if sel_brand != FILTER_ALL:
            parts.append(f"Бренд: <b>{sel_brand}</b>")
        st.markdown(f'<div class="wb-active-filter">{" · ".join(parts)}</div>', unsafe_allow_html=True)
    with chip_r:
        st.button("Сбросить", width="stretch", on_click=reset_group_brand)


def apply_filters(df: pd.DataFrame) -> pd.DataFrame:
    if df.empty:
        return df
    out = df
    if sel_subject != FILTER_ALL:
        out = out[out["subject"] == sel_subject]
    if sel_brand != FILTER_ALL:
        out = out[out["brand"] == sel_brand]
    if sel_warehouse != FILTER_ALL:
        out = out[out["warehouseName"] == sel_warehouse]
    q = search_query.strip().lower()
    if q:
        mask = out["supplierArticle"].astype(str).str.lower().str.contains(q, na=False) | out["nmId"].astype(str).str.contains(q, na=False)
        out = out[mask]
    return out


def metrics(f_orders, f_sales):
    o_cnt = len(f_orders)
    o_rub = float(f_orders["finishedPrice"].sum()) if o_cnt else 0.0
    s_cnt = len(f_sales)
    s_rub = float(f_sales["finishedPrice"].sum()) if s_cnt else 0.0
    c_cnt = int(f_orders["isCancel"].sum()) if o_cnt else 0
    # Формула WB из отчёта «Воронка продаж»: выкупы / (выкупы + отмены) * 100%
    den = s_cnt + c_cnt
    b_pct = (s_cnt / den * 100.0) if den > 0 else 0.0
    return dict(o_cnt=o_cnt, o_rub=o_rub, s_cnt=s_cnt, s_rub=s_rub, c_cnt=c_cnt, b_pct=b_pct)


def trend(cur, prev, has_prev, higher_is_better=True):
    if not has_prev or prev is None:
        return ""
    if abs(cur - prev) < 1e-9:
        return f'<span class="tri" style="color:{MUTED}">■</span>'
    better = (cur > prev) == higher_is_better
    sym = "▲" if cur > prev else "▼"
    return f'<span class="tri" style="color:{UP if better else DOWN}">{sym}</span>'


def kpi_html(label, hint, value, tri, sub):
    return (
        f'<div class="tile kpi"><div class="kpi-label">{label}</div><div class="kpi-hint">{hint}</div>'
        f'<div class="kpi-row">{tri}<span class="kpi-value">{value}</span></div>'
        f'<div class="kpi-sub">{sub}</div></div>'
    )


def donut(labels, values, center_text, title, height, legend):
    fig = go.Figure(
        go.Pie(
            labels=labels, values=values, hole=0.58, sort=True, direction="clockwise",
            marker=dict(colors=PALETTE[: len(labels)], line=dict(color=TILE, width=2)),
            textinfo="percent", textposition="inside", insidetextorientation="horizontal", textfont=dict(size=11), domain=dict(x=[0.12, 0.88], y=[0.02, 1]) if legend else dict(x=[0, 1], y=[0, 1]), hovertemplate="%{label}: %{value:,.0f} (%{percent})<extra></extra>",
        )
    )
    base_layout(
        fig, height,
        title=dict(text=title, x=0.03, y=0.96, font=dict(size=13, color=TEXT)),
        margin=dict(l=10, r=10, t=44, b=64 if legend else 10),
        showlegend=legend,
        legend=dict(orientation="h", x=0.5, xanchor="center", y=0.0, yanchor="top", font=dict(size=11, color="#C9CED6")),
        annotations=[dict(text=center_text, x=0.5, y=0.5, showarrow=False, font=dict(size=21, color="#F3F4F6"))],
        separators=", ",
    )
    return fig


def apply_treemap_selection(event) -> None:
    selection = getattr(event, "selection", None) or {}
    points = list(selection.get("points") or [])
    sig = tuple((p.get("id"), p.get("label"), p.get("parent")) for p in points)
    prev = st.session_state.get("_treemap_sig")
    if sig == prev:
        return
    st.session_state._treemap_sig = sig
    if not points:
        return
    point = points[0]
    label = str(point.get("label") or "")
    parent = str(point.get("parent") or "")
    point_id = str(point.get("id") or "")
    if parent:
        if label in subjects_all:
            st.session_state._pending_subject = label
            st.rerun()
        return
    brand = label if label in brands_all else point_id
    if brand in brands_all:
        st.session_state._pending_brand = brand
        st.rerun()


def render_dashboard():
    start_dt, period_days = get_date_from(period_label)
    prev_start = start_dt - timedelta(days=period_days)
    try:
        df_orders, df_sales, df_stocks, health = fetch_api_data(prev_start.strftime("%Y-%m-%dT%H:%M:%S"))
    except requests.RequestException as exc:
        st.error(f"Нет связи с API ({API_BASE_URL}). Запустите wb_api_gateway.py. Детали: {exc}")
        return

    overview_slot, sku_slot = st.tabs(["Обзор", "Склады и SKU"])

    a_orders = apply_filters(df_orders)
    a_sales = apply_filters(df_sales)
    f_stocks = apply_filters(df_stocks)
    f_orders = a_orders[a_orders["date"] >= start_dt] if not a_orders.empty else a_orders
    f_sales = a_sales[a_sales["date"] >= start_dt] if not a_sales.empty else a_sales
    p_orders = a_orders[a_orders["date"] < start_dt] if not a_orders.empty else a_orders
    p_sales = a_sales[a_sales["date"] < start_dt] if not a_sales.empty else a_sales

    # Есть ли в API полные данные за предыдущий период (история шлюза и WB API ограничена)
    first_event = df_orders["date"].min() if not df_orders.empty else None
    has_prev = first_event is not None and first_event <= prev_start + timedelta(hours=12)

    cur = metrics(f_orders, f_sales)
    prev = metrics(p_orders, p_sales) if has_prev else None
    prev_name = PREV_LABEL[period_label]
    total_stock = int(f_stocks["quantity"].sum()) if not f_stocks.empty else 0
    total_in_way = int(f_stocks["inWayToClient"].sum()) if not f_stocks.empty else 0

    def prev_line(text_val):
        if has_prev:
            return f"{prev_name}: <b>{text_val}</b>"
        return f"{prev_name}: <b>нет данных</b>"

    last_ev = health.get("last_event_at", "")
    try:
        last_dt = datetime.fromisoformat(last_ev) if last_ev else now_msk()
    except ValueError:
        last_dt = now_msk()

    with overview_slot:
        # --- Ряд 1: KPI + дата ---
        k1, k2, k3, k4, k5 = st.columns([1.0, 1.0, 0.86, 0.94, 0.95])
        with k1:
            st.markdown(kpi_html(
                "Заказы", f"{period_label} · {fmt_int(cur['o_cnt'])} шт", fmt_rub(cur["o_rub"]),
                trend(cur["o_rub"], prev and prev["o_rub"], has_prev),
                prev_line(f"{fmt_rub(prev['o_rub'])} · {fmt_int(prev['o_cnt'])} шт" if prev else ""),
            ), unsafe_allow_html=True)
        with k2:
            st.markdown(kpi_html(
                "Выкупы", f"{period_label} · {fmt_int(cur['s_cnt'])} шт", fmt_rub(cur["s_rub"]),
                trend(cur["s_rub"], prev and prev["s_rub"], has_prev),
                prev_line(f"{fmt_rub(prev['s_rub'])} · {fmt_int(prev['s_cnt'])} шт" if prev else ""),
            ), unsafe_allow_html=True)
        with k3:
            st.markdown(kpi_html(
                "Процент выкупа", "выкупы / (выкупы + отмены)", fmt_pct(cur["b_pct"]),
                trend(cur["b_pct"], prev and prev["b_pct"], has_prev),
                prev_line(fmt_pct(prev["b_pct"]) if prev else ""),
            ), unsafe_allow_html=True)
        with k4:
            st.markdown(kpi_html(
                "Остаток на складах", f"В пути к клиенту: {fmt_int(total_in_way)} шт", f"{fmt_int(total_stock)} шт",
                "",
                f"Отмены за период: <b>{fmt_int(cur['c_cnt'])} шт</b> "
                + (trend(cur["c_cnt"], prev and prev["c_cnt"], has_prev, higher_is_better=False).replace('class="tri"', 'style="font-size:0.8rem"').replace('style="font-size:0.8rem" style="', 'style="font-size:0.8rem;') if has_prev else ""),
            ), unsafe_allow_html=True)
        with k5:
            st.markdown(
                f'<div class="tile date-tile"><div class="kpi-hint">Последнее событие API</div>'
                f'<div class="date-big">{last_dt.strftime("%d.%m.%Y")}</div>'
                f'<div class="kpi-sub">в <b>{last_dt.strftime("%H:%M:%S")}</b> · обновлено {now_msk().strftime("%H:%M:%S")}</div></div>',
                unsafe_allow_html=True,
            )

        # --- Ряд 2: два кольца + treemap ---
        d1, d2, d3 = st.columns([1, 1, 2])
        with d1:
            if not f_orders.empty:
                g = f_orders.groupby("subject")["finishedPrice"].sum().sort_values(ascending=False)
                st.plotly_chart(donut(list(g.index), list(g.values), fmt_int(g.sum()), "Заказы по группам, ₽", 330, False),
                                width="stretch", config={"displayModeBar": False}, key="donut_orders")
            else:
                st.info("Нет заказов по фильтрам.")
        with d2:
            if not f_stocks.empty:
                g2 = f_stocks.groupby("subject")["quantity"].sum().sort_values(ascending=False)
                st.plotly_chart(donut(list(g2.index), list(g2.values), fmt_int(g2.sum()), "Остатки на складах по группам, шт", 330, True),
                                width="stretch", config={"displayModeBar": False}, key="donut_stock")
            else:
                st.info("Нет остатков по фильтрам.")
        with d3:
            if not f_orders.empty:
                tm = f_orders.groupby(["brand", "subject"], as_index=False)["finishedPrice"].sum()
                brands = tm.groupby("brand")["finishedPrice"].sum().sort_values(ascending=False)
                ids, labels, parents, values, colors = [], [], [], [], []
                for i, (b, bv) in enumerate(brands.items()):
                    ids.append(b); labels.append(b); parents.append(""); values.append(bv); colors.append(PALETTE[i % len(PALETTE)])
                    sub = tm[tm["brand"] == b].sort_values("finishedPrice", ascending=False)
                    for j, row in enumerate(sub.itertuples()):
                        ids.append(f"{b}/{row.subject}"); labels.append(row.subject); parents.append(b)
                        values.append(row.finishedPrice); colors.append(PALETTE[(i * 2 + j) % len(PALETTE)])
                fig_tm = go.Figure(go.Treemap(
                    ids=ids, labels=labels, parents=parents, values=values, branchvalues="total",
                    marker=dict(colors=colors, line=dict(color=TILE, width=2)),
                    texttemplate="%{label}<br>%{percentRoot:.0%}", textfont=dict(size=13, color="#F3F4F6"),
                    textposition="top left", tiling=dict(pad=2), pathbar=dict(visible=False),
                    hovertemplate="%{label}: %{value:,.0f} ₽ (%{percentRoot:.1%})<extra></extra>",
                ))
                base_layout(fig_tm, 330, title=dict(text="Доля заказов по брендам и группам", x=0.5, y=0.96, font=dict(size=13, color=TEXT)),
                            margin=dict(l=8, r=8, t=44, b=8), separators=", ", uniformtext=dict(minsize=10, mode="hide"))
                tm_key = f"treemap_{int(st.session_state.get('_tm_nonce', 0))}"
                tm_event = st.plotly_chart(
                    fig_tm, width="stretch", config={"displayModeBar": False},
                    key=tm_key, on_select="rerun", selection_mode="points",
                )
                apply_treemap_selection(tm_event)

        # --- Ряд 3: склады + динамика ---
        b1, b2 = st.columns([1, 1.35])
        with b1, st.container(key="tile_wh"):
            if not f_orders.empty:
                wh = f_orders.groupby("warehouseName")["finishedPrice"].sum().sort_values(ascending=False)
                wl = [w.replace("Санкт-Петербург Уткина Заводь", "СПб Уткина Заводь") for w in wh.index]
                cols = [MINT if i % 2 == 0 else TEAL for i in range(len(wh))]
                fig_wh = go.Figure(go.Bar(
                    x=wl, y=wh.values, marker=dict(color=cols, line=dict(width=0)),
                    text=[fmt_short(v) for v in wh.values], textposition="outside", cliponaxis=False,
                    textfont=dict(size=11, color="#D1D5DB"), hovertemplate="%{x}: %{y:,.0f} ₽<extra></extra>",
                ))
                base_layout(fig_wh, 330, title=dict(text="Заказы по складам WB, ₽", x=0.01, y=0.97, font=dict(size=13, color=TEXT)),
                            margin=dict(l=12, r=12, t=52, b=10), separators=", ", bargap=0.35,
                            xaxis=dict(showgrid=False, linecolor=BORDER, tickfont=dict(size=10, color="#B4BAC5")),
                            yaxis=dict(gridcolor=GRID, zeroline=False, tickfont=dict(size=10, color=MUTED), range=[0, float(wh.max()) * 1.18], tickformat="~s"))
                st.plotly_chart(fig_wh, width="stretch", config={"displayModeBar": False}, key="wh_bar")
        with b2:
            with st.container(key="tile_line"):
                hc, tc = st.columns([2.4, 1.3], vertical_alignment="center")
                with hc:
                    gran = "по часам" if period_label == "Сегодня" else "по дням"
                    st.markdown(f'<div class="tile-title">Динамика заказов и выкупов ({gran})</div>', unsafe_allow_html=True)
                with tc:
                    mode = st.radio("Единицы", ["В рублях", "В штуках"], horizontal=True, label_visibility="collapsed", key="chart_unit_mode")
                freq = "h" if period_label == "Сегодня" else "D"
                now = now_msk()
                end_b = now.replace(minute=0, second=0, microsecond=0) if freq == "h" else now.replace(hour=0, minute=0, second=0, microsecond=0)
                idx = pd.date_range(start=start_dt, end=end_b, freq=freq)

                def series(df, id_col):
                    if df.empty:
                        return pd.Series(0.0, index=idx)
                    gb = df.assign(bucket=df["date"].dt.floor(freq)).groupby("bucket")
                    s = gb["finishedPrice"].sum() if mode == "В рублях" else gb[id_col].count()
                    return s.reindex(idx, fill_value=0)

                so, ss = series(f_orders, "srid"), series(f_sales, "saleID")
                unit = "₽" if mode == "В рублях" else "шт"
                xl = [d.strftime("%H:00") if freq == "h" else d.strftime("%d.%m") for d in idx]
                fig = go.Figure()
                fig.add_trace(go.Scatter(x=xl, y=so.values, name="Заказы", mode="lines", line=dict(color=TEAL, width=2.4),
                                         hovertemplate=f"Заказы: %{{y:,.0f}} {unit}<extra></extra>"))
                fig.add_trace(go.Scatter(x=xl, y=ss.values, name="Выкупы", mode="lines", line=dict(color=DBLUE, width=2.4),
                                         hovertemplate=f"Выкупы: %{{y:,.0f}} {unit}<extra></extra>"))
                base_layout(fig, 280, margin=dict(l=8, r=8, t=8, b=8), hovermode="x unified", separators=", ",
                            legend=dict(orientation="h", x=0, y=1.08, font=dict(size=11, color="#C9CED6")),
                            xaxis=dict(type="category", showgrid=True, gridcolor=GRID, linecolor=BORDER, tickfont=dict(size=10, color=MUTED)),
                            yaxis=dict(gridcolor=GRID, zeroline=False, tickfont=dict(size=10, color=MUTED), tickformat="~s"))
                st.plotly_chart(fig, width="stretch", config={"displayModeBar": False}, key="line")

        # --- Ряд 4: таблица ---
        render_table(f_orders, f_sales, f_stocks, period_days)

    with sku_slot:
        render_sku_tab(f_orders, f_stocks, period_days)


def build_table(f_orders, f_sales, f_stocks, period_days):
    key_cols = ["nmId", "supplierArticle", "subject", "brand"]
    parts = [s[key_cols].drop_duplicates() for s in (f_stocks, f_orders, f_sales) if not s.empty]
    sku_base = pd.concat(parts, ignore_index=True).drop_duplicates(subset=["nmId"]) if parts else pd.DataFrame(columns=key_cols)
    agg_ord = f_orders.groupby("nmId", as_index=False).agg(orders_qty=("srid", "count"), orders_rub=("finishedPrice", "sum"), cancels_qty=("isCancel", "sum")) if not f_orders.empty else pd.DataFrame(columns=["nmId", "orders_qty", "orders_rub", "cancels_qty"])
    agg_sal = f_sales.groupby("nmId", as_index=False).agg(sales_qty=("saleID", "count"), sales_rub=("finishedPrice", "sum")) if not f_sales.empty else pd.DataFrame(columns=["nmId", "sales_qty", "sales_rub"])
    agg_stk = f_stocks.groupby("nmId", as_index=False).agg(stock_qty=("quantity", "sum"), in_way_qty=("inWayToClient", "sum")) if not f_stocks.empty else pd.DataFrame(columns=["nmId", "stock_qty", "in_way_qty"])
    tbl = sku_base.merge(agg_ord, on="nmId", how="left").merge(agg_sal, on="nmId", how="left").merge(agg_stk, on="nmId", how="left")
    for c in ["orders_qty", "cancels_qty", "sales_qty", "stock_qty", "in_way_qty", "orders_rub", "sales_rub"]:
        tbl[c] = pd.to_numeric(tbl[c], errors="coerce").fillna(0).round(0).astype(int)
    den = tbl["sales_qty"] + tbl["cancels_qty"]
    tbl["buyout_pct"] = (tbl["sales_qty"] / den.replace(0, pd.NA) * 100.0).astype("Float64").fillna(0.0).astype(float).round(1)
    avg = (tbl["orders_qty"] / float(period_days)).replace(0, pd.NA)
    tbl["days_left"] = (tbl["stock_qty"] / avg).astype("Float64").astype(float).round(1)
    tbl = tbl.sort_values("orders_rub", ascending=False).reset_index(drop=True)
    names = {"supplierArticle": "Артикул", "nmId": "Артикул WB", "subject": "Группа", "brand": "Бренд", "orders_qty": "Заказы, шт",
             "orders_rub": "Заказы, ₽", "sales_qty": "Выкупы, шт", "sales_rub": "Выкупы, ₽", "cancels_qty": "Отмены", "buyout_pct": "Выкуп, %",
             "stock_qty": "Остаток", "in_way_qty": "В пути", "days_left": "Хватит, дн."}
    return tbl.rename(columns=names)[list(names.values())]


def style_table(df):
    def low(val):
        if pd.notna(val) and float(val) < 5.0:
            return "background-color: #4A1D24; color: #FF8A94; font-weight: 600;"
        return ""
    fmt = {c: (lambda v: fmt_int(v)) for c in ["Заказы, шт", "Заказы, ₽", "Выкупы, шт", "Выкупы, ₽", "Отмены", "Остаток", "В пути"]}
    fmt["Выкуп, %"] = lambda v: f"{v:.1f}%"
    fmt["Хватит, дн."] = lambda v: "—" if pd.isna(v) else f"{float(v):.1f}"
    return df.style.map(low, subset=["Хватит, дн."]).format(fmt)


def render_table(f_orders, f_sales, f_stocks, period_days):
    df = build_table(f_orders, f_sales, f_stocks, period_days)
    low_cnt = int((df["Хватит, дн."].dropna() < 5).sum())
    with st.container(key="tile_table"):
        h, b = st.columns([5.2, 1.0], vertical_alignment="center")
        with h:
            note = f" · меньше 5 дней остатка: {low_cnt} арт." if low_cnt else ""
            st.markdown(f'<div class="tile-title">Показатели по артикулам ({len(df)} SKU{note})</div>', unsafe_allow_html=True)
        with b:
            st.download_button("Скачать CSV", data=df.to_csv(index=False, sep=";").encode("utf-8-sig"),
                               file_name=f"wb_sales_{now_msk().strftime('%Y%m%d_%H%M')}.csv", mime="text/csv", width="stretch", key="csv_main")
        st.dataframe(style_table(df), width="stretch", hide_index=True, height=490)


def render_sku_tab(f_orders, f_stocks, period_days):
    if f_stocks.empty:
        st.info("Нет остатков по выбранным фильтрам.")
        return
    c1, c2 = st.columns([1.3, 1])
    with c1:
        stk = f_stocks.groupby("warehouseName", as_index=False).agg(q=("quantity", "sum"), w=("inWayToClient", "sum")).sort_values("q", ascending=False)
        fig = go.Figure()
        fig.add_trace(go.Bar(x=stk["warehouseName"], y=stk["q"], name="Остаток", marker_color=TEAL, text=[fmt_int(v) for v in stk["q"]], textposition="outside", cliponaxis=False))
        fig.add_trace(go.Bar(x=stk["warehouseName"], y=stk["w"], name="В пути к клиенту", marker_color=DBLUE))
        base_layout(fig, 360, title=dict(text="Остатки по складам WB, шт", x=0.03, font=dict(size=13)), margin=dict(l=12, r=12, t=56, b=10), barmode="group",
                    legend=dict(orientation="h", x=0, y=1.1), separators=", ", xaxis=dict(showgrid=False, linecolor=BORDER, tickfont=dict(size=10)),
                    yaxis=dict(gridcolor=GRID, zeroline=False, tickfont=dict(size=10, color=MUTED)))
        st.plotly_chart(fig, width="stretch", config={"displayModeBar": False}, key="sku_wh")
    with c2:
        sold = f_orders.groupby("nmId").size() if not f_orders.empty else pd.Series(dtype=float)
        s = f_stocks.groupby(["nmId", "supplierArticle"], as_index=False)["quantity"].sum()
        s["days"] = s.apply(lambda r: r["quantity"] / (sold.get(r["nmId"], 0) / period_days) if sold.get(r["nmId"], 0) else None, axis=1)
        s = s.dropna().sort_values("days").head(10).iloc[::-1]
        fig2 = go.Figure(go.Bar(x=s["days"], y=s["supplierArticle"], orientation="h",
                                marker_color=[DOWN if d < 5 else MINT for d in s["days"]], text=[f"{d:.1f}" for d in s["days"]], textposition="outside", cliponaxis=False))
        base_layout(fig2, 360, title=dict(text="Меньше всего дней остатка, топ-10", x=0.03, font=dict(size=13)), margin=dict(l=12, r=30, t=56, b=10),
                    separators=", ", xaxis=dict(gridcolor=GRID, zeroline=False, tickfont=dict(size=10, color=MUTED)), yaxis=dict(tickfont=dict(size=10)))
        st.plotly_chart(fig2, width="stretch", config={"displayModeBar": False}, key="sku_days")
    det = f_stocks.groupby(["supplierArticle", "nmId", "subject", "brand", "warehouseName"], as_index=False).agg(
        Остаток=("quantity", "sum"), **{"В пути к клиенту": ("inWayToClient", "sum")}).rename(
        columns={"supplierArticle": "Артикул", "nmId": "Артикул WB", "subject": "Группа", "brand": "Бренд", "warehouseName": "Склад"})
    st.dataframe(det, width="stretch", hide_index=True, height=420)


if auto_refresh:
    @st.fragment(run_every="5s")
    def _live_view():
        render_dashboard()
    _live_view()
else:
    render_dashboard()

