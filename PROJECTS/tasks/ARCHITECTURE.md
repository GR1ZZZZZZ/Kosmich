# tasks bot

Новый основной бот проекта (монетизация через спонсоров). Файл: `bots/tasks.py`.

## Стек
- aiogram 3.34 (тот же venv `bots/.venv`), rich messages (`send_rich_message`, `<table>`, `<h1>`, `<tg-button>`, `<img src="tg://photo?id=">` + `media=[InputRichMessageMedia]`).
- aiosqlite, БД `bots/data/tasks_users.db` (WAL).
- Pillow для генерации карточки профиля.

## Модель
- Внутренний баланс в USD. `users.currency` = `stars`|`usdt`|NULL (NULL = онбординг-пикер).
- `USD_PER_STAR = 0.015`. Отображение: `fmt_money`/`fmt_rich`/`card_amount`/`fmt_min_check`/`fmt_per_channel`.
- Константы выплат: `MIN_CHECK_USD=0.05`, `SUB_PAYOUT_USD=0.006` (=> ≈8 подписок до чека), `REWARD_PER_CHANNEL_USD=0.007` за канал.

## Карточка `/start`
1. Пикер валюты — идентичен miner (текст, иконки `CUR_ICON`).
2. `render_card` (Pillow): фон `_make_bg` — шаблон `bots/assets/tasks_bg_{usdt,stars}.jpg` если есть, иначе процедурный (градиент, снег, ёлка/снеговик, подарки, большой символ $/★). Оверлеи: аватар юзера + имя + username (top-left), баланс + «до чека», аватар/имя бота (bottom-left). Аватары через `get_user_profile_photos` → circle mask, fallback — буква на цветном круге.
3. `send_main_card`: send_photo → file_id → delete → `send_rich_message` с `<img src="tg://photo?id=card">` + media. Fallback: send_photo+caption.

## Кнопки
- Rich `<tg-button>` «Открыть ферму» (web_app, `TASKS_MINIAPP_URL`; disabled если пусто).
- Inline keyboard: Задания (success, callback `tasks`), Профиль/Рефералка, Топ/Помощь, «Выплачено игрокам: X» (url → `TASKS_CHANNEL_URL`||`CHANNEL_LIVE`, иначе callback `paid_out`).
- Коллбэки — заглушки (`stub_callbacks`).

## Env (.env)
- `TELEGRAM_BOT_TOKEN_TASKS` — обязательно.
- `TASKS_MINIAPP_URL` — будущий мини-апп.
- `TASKS_CHANNEL_URL` — канал выплат (default `CHANNEL_LIVE` = https://t.me/PrismNftGiftsLive).
- `PROXY_URL` — общий с остальными ботами.

## TODO / дальше
- Ядро sponsors_core: задания/спонсоры, холды, пени — порт из miner/hearts.
- Выводы (stars/usdt по образцу miner), пополнения.
- Реализация коллбэков-кнопок.
- Бот-конструктор клонов (конфиг = env + токен).

## Спонсорская монетизация (pricing)

- `sponsors_core/pricing.py`: цена задания в USD (`price_usd(source, reward)`), доля юзера `user_share_usd` / `sponsor_share_usd` (= `SPONSOR_USER_SHARE`, default 0.25; остальное владельцу).
- Валюты: SOURCE_CCY (большинство RUB, traffy/linkni USD), фикс-цены для botohub/linkni, курс ЦБ через traffy._usd_rub_rate.
- Фактические суммы: traffy webhook 'paid' -> revenue=amount_usd (USD); trafsly confirm -> revenue=credited (RUB); mgram webhook -> revenue=reward (RUB).
- При засчитанной подписке в tasks-боте: `share = await pricing.sponsor_share_usd(sp)` (fallback: event revenue -> `pricing.to_usd(source, revenue)`), начислить `share` в USD-баланс юзера (отображение через fmt_money по currency).
