# Мониторинг продаж Wildberries

Дашборд для ежедневного контроля заказов, выкупов, отмен и остатков по артикулам. Данные идут через REST API-шлюз на FastAPI, который повторяет схему Wildberries Statistics API v1, хранит события в SQLite и каждые несколько секунд дописывает новые заказы и выкупы. Дашборд на Streamlit сам обновляется раз в 5 секунд.

![Превью дашборда](preview.png)

## Каталог

Бренды `VOLTIX`, `CASEPRO`, `MAGHOLD`. Предметы (поле `subject`) взяты из официального справочника Wildberries:
- Чехлы для телефонов
- Зарядные устройства
- Кабели USB
- Защитные стекла
- Внешние аккумуляторы
- Держатели для телефонов

## Эндпоинты (WB Statistics API v1)

Поля совпадают с официальным `https://statistics-api.wildberries.ru`:

- `GET /api/v1/supplier/orders?dateFrom=...` заказы: `date`, `warehouseName`, `supplierArticle`, `nmId`, `brand`, `subject`, `totalPrice`, `discountPercent`, `finishedPrice`, `isCancel`, `srid`
- `GET /api/v1/supplier/sales?dateFrom=...` выкупы: `date`, `warehouseName`, `supplierArticle`, `nmId`, `finishedPrice`, `forPay`, `saleID`, `srid`
- `GET /api/v1/supplier/stocks?dateFrom=...` остатки: `warehouseName`, `supplierArticle`, `nmId`, `quantity`, `inWayToClient`, `inWayFromClient`, `quantityFull`, `Price`, `Discount`
- `GET /api/health` проверка шлюза

## Формулы

- Заказы, ₽ = сумма `finishedPrice` по заказам за период
- Выкупы, ₽ = сумма `finishedPrice` по продажам за период
- Отмены, шт = число заказов с `isCancel = true`
- Процент выкупа (как в отчёте WB «Воронка продаж») = выкупы / (выкупы + отмены) × 100%. Заказы, которые ещё в пути, метрику не занижают
- Тренды считаются к такому же предыдущему периоду

## Стек

Python, FastAPI, Uvicorn, SQLite, Streamlit, Plotly, Pandas, Requests

## Локальный запуск

Windows: запустить `Start.bat`. Он поставит пакеты, поднимет шлюз на `127.0.0.1:8000` и откроет дашборд на `127.0.0.1:8501`.

Или вручную:

```
pip install -r requirements.txt
streamlit run dashboard.py
```

Отдельно запускать шлюз не обязательно: если `/api/health` не отвечает, `dashboard.py` сам поднимает его в фоновом потоке. База `wb_data.db` создаётся при первом старте с историей за 30 дней.

## Деплой на Streamlit Community Cloud

1. Залить папку проекта в публичный репозиторий на GitHub.
2. Открыть [share.streamlit.io](https://share.streamlit.io), войти через GitHub и нажать Create app.
3. Выбрать репозиторий, ветку и файл `dashboard.py`, нажать Deploy.

## Подключение к живому API WB

Задать переменные окружения `WB_API_URL=https://statistics-api.wildberries.ru` и `WB_API_TOKEN` (токен с правами «Статистика», только чтение). У WB лимит около 1 запроса в минуту на эндпоинт, поэтому для живого кабинета автообновление лучше поставить на 10–15 минут.
