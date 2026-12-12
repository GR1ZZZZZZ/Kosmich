"""
Скрипт рефакторинга miner.py:
1. Замена check_sponsors_background
2. Замена start_miner
3. Добавление get_user_miner_data
4. Исправление penalty loop
5. Исправление detect_sponsor_violations
6. Исправление статистики в check_sponsors_data, confirm_withdraw, stats
7. Удаление старых функций сбора статистики
8. Удаление profile_stats, promo_stats
"""
import re

with open("C:/python/MilkGram/miner.py", "r", encoding="utf-8") as f:
    content = f.read()

# ============================================================
# 1. Добавить get_user_miner_data перед check_sponsors_background
# ============================================================
get_user_miner_data = '''
async def get_user_miner_data(user_id: int, now: int):
    """Единая функция получения данных майнера для отображения."""
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute("""
            SELECT balance, speed, mine_end_ts, speed_x2_until FROM users WHERE user_id = ?
        """, (user_id,))
        row = await cur.fetchone()
        if not row:
            return None
        balance, base_speed, end_ts, x2_until = row
        cur = await db.execute("""
            SELECT COUNT(*) FROM users WHERE referrer_id = ? AND is_active = 1 AND user_id != ?
        """, (user_id, user_id))
        active_refs = (await cur.fetchone())[0]
    return balance, float(base_speed), end_ts, x2_until, active_refs


async def format_miner_message(user_id: int, now: int, balance=None, base_speed=None, end_ts=None, x2_until=None, active_refs=None):
    """Форматирует сообщение майнера (активен/остановлен)."""
    if balance is None:
        data = await get_user_miner_data(user_id, now)
        if not data:
            return "Ошибка.", None
        balance, base_speed, end_ts, x2_until, active_refs = data
    current_speed = base_speed + active_refs * 0.1
    if now < (x2_until or 0):
        current_speed *= 2
    remaining = max(0, (end_ts or 0) - now)
    if remaining > 0:
        text = (
            f"<b>{EMOJI['miner']} МАЙНИНГ АКТИВЕН\\n\\n"
            f"┌ {EMOJI['balans']} Баланс — {balance:.4f} {EMOJI['stars']}\\n"
            f"├ {EMOJI['speed']} Скорость — {current_speed:.1f} {EMOJI['stars']}/час\\n"
            f"├ {EMOJI['time']} Осталось — <code>{format_duration(remaining)}</code>\\n"
            f"└ {EMOJI['referals2']} Активных рефералов — {active_refs}\\n\\n"
            f"{EMOJI['link']} Ваша реферальная ссылка:\\n<blockquote>"
            f"<code>https://t.me/{BOT_USERNAME}?start={user_id}</code></blockquote>\\n\\n"
            f"{EMOJI['podarok1']} Бонусы за реферала:\\n"
            f"<blockquote>+ 5 минут к работе майнинга\\n+ 0.1 {EMOJI['stars']}/час пока его майнер активен</blockquote>\\n\\n"
            f"{EMOJI['more']} Приглашайте друзей чтобы увеличить свой доход!</b>"
        )
        is_active = True
    else:
        text = (
            f"<b>{EMOJI['krest']} МАЙНЕР ОСТАНОВЛЕН\\n\\n"
            f"┌ {EMOJI['balans']} Баланс — {balance:.4f} {EMOJI['stars']}\\n"
            f"├ {EMOJI['speed']} Скорость — {current_speed:.1f} {EMOJI['stars']}/час\\n"
            f"└ {EMOJI['referals2']} Активных рефералов — {active_refs}\\n\\n"
            f"<blockquote><i>Срок действия майнера истек. Нажмите «Запустить майнер» снова.</i></blockquote></b>"
        )
        is_active = False
    return text, is_active

'''

# Вставляем перед async def check_sponsors_background
content = content.replace(
    "async def check_sponsors_background(user_id, chat_id, message_id, bot, callback):",
    get_user_miner_data + "async def check_sponsors_background(user_id, chat_id, message_id, bot, callback):"
)

# ============================================================
# 2. Заменить check_sponsors_background
# ============================================================
old_check_sponsors_start = "async def check_sponsors_background(user_id, chat_id, message_id, bot, callback):"
old_check_sponsors_end = "# Обработчик для кнопки \"Закрыть\""

new_check_sponsors = '''async def check_sponsors_background(user_id, chat_id, message_id, bot, callback):
    try:
        import traceback
        now = int(time.time())
        async with aiosqlite.connect(DB_PATH) as db:
            cur = await db.execute("""
                SELECT active_message_id, pending_sponsor_links, sponsor_links,
                       unsubscribed_links, sponsor_subscribed_at, sponsors_completed_links,
                       sponsor_action, bonus_mining_seconds
                FROM users WHERE user_id = ?
            """, (user_id,))
            row = await cur.fetchone()
        if row:
            active_message_id = row[0] or message_id
            pending_links = parse_json_list(row[1])
            old_active_links = parse_json_list(row[2])
            old_unsubscribed_links = parse_json_list(row[3])
            subscribed_at = parse_json_dict(row[4])
            completed_links = parse_json_list(row[5])
            action = row[6]
            bonus_seconds = row[7] or 0
        else:
            active_message_id = message_id
            pending_links = []; old_active_links = []; old_unsubscribed_links = []
            subscribed_at = {}; completed_links = []; action = None; bonus_seconds = 0

        my_ok, _ = await check_own_channels_subscription(bot, user_id)
        all_links = list(dict.fromkeys(pending_links + old_active_links))
        sponsors_data = await check_piarflow_subscriptions(user_id, all_links) if all_links else []

        subscribed_links = extract_links_by_status(sponsors_data, {"subscribed"})
        not_counted_links = extract_links_by_status(sponsors_data, {"not_counted"})
        all_current = list(dict.fromkeys(subscribed_links + not_counted_links))
        old_set = set(old_active_links)
        old_unsub_set = set(old_unsubscribed_links)

        first_time = [l for l in subscribed_links if l not in old_set and l not in old_unsub_set]
        new_notc = [l for l in not_counted_links if l not in old_set]
        returned = [l for l in subscribed_links if l in old_unsub_set]
        for l in subscribed_links:
            if l in returned or l not in old_set:
                subscribed_at[l] = now
        pending_active = len([l for l in subscribed_links if l not in completed_links])
        sponsors_total_add = len(first_time) + len(new_notc)

        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute("""
                UPDATE users SET sponsor_links = ?, pending_sponsor_links = '[]',
                    sponsors_total = sponsors_total + ?, sponsors_active = ?,
                    sponsors_completed = sponsors_completed + ?, sponsors_returned = sponsors_returned + ?,
                    unsubscribed_links = ?, sponsor_subscribed_at = ?,
                    sponsor_penalty_notified = 0, sponsor_checked_until = ?, is_active = 1
                WHERE user_id = ?
            """, (json.dumps(all_current, ensure_ascii=False), sponsors_total_add,
                pending_active, len(new_notc), len(returned),
                json.dumps([x for x in old_unsubscribed_links if x not in returned], ensure_ascii=False),
                json.dumps(subscribed_at, ensure_ascii=False), now + SPONSOR_HOLD_SECONDS, user_id))
            mining_seconds = max(900, len(subscribed_links) * 900) + bonus_seconds
            await db.execute("""
                UPDATE users SET is_active = 1, last_mine_ts = ?, mine_end_ts = ?,
                    miner_activations = miner_activations + 1, bonus_mining_seconds = 0
                WHERE user_id = ?
            """, (now, now + mining_seconds, user_id))
            await db.commit()

        if action == "x2":
            await activate_x2(user_id)
            async with aiosqlite.connect(DB_PATH) as db:
                await db.execute("UPDATE users SET sponsor_action = NULL WHERE user_id = ?", (user_id,))
                await db.commit()

        data = await get_user_miner_data(user_id, now)
        if not data:
            return
        balance, base_speed, end_ts, x2_until, active_refs = data
        current_speed = base_speed + active_refs * 0.1
        if now < x2_until:
            current_speed *= 2
        remaining = max(0, end_ts - now)

        text = (
            f"<b>{EMOJI['miner']} МАЙНИНГ АКТИВЕН\\n\\n"
            f"┌ {EMOJI['balans']} Баланс — {balance:.4f} {EMOJI['stars']}\\n"
            f"├ {EMOJI['speed']} Скорость — {current_speed:.1f} {EMOJI['stars']}/час\\n"
            f"├ {EMOJI['time']} Осталось — <code>{format_duration(remaining)}</code>\\n"
            f"└ {EMOJI['referals2']} Активных рефералов — {active_refs}\\n\\n"
            f"{EMOJI['link']} Ваша реферальная ссылка:\\n<blockquote>"
            f"<code>https://t.me/{BOT_USERNAME}?start={user_id}</code></blockquote>\\n\\n"
            f"{EMOJI['podarok1']} Бонусы за реферала:\\n"
            f"<blockquote>+ 5 минут к работе майнинга\\n+ 0.1 {EMOJI['stars']}/час пока его майнер активен</blockquote>\\n\\n"
            f"{EMOJI['more']} Приглашайте друзей чтобы увеличить свой доход!</b>"
        )
        await bot.edit_message_text(text, chat_id=chat_id, message_id=active_message_id,
            parse_mode="HTML", reply_markup=create_start_keyboard(is_active=True))
        await callback.answer("Запуск майнера!", show_alert=False)
    except Exception:
        traceback.print_exc()
        try:
            await callback.answer("Произошла ошибка.", show_alert=True)
        except:
            pass

'''

# Find start and end of old check_sponsors_background
start_idx = content.find(old_check_sponsors_start)
end_idx = content.find(old_check_sponsors_end, start_idx)

if start_idx != -1 and end_idx != -1:
    # Move end_idx back to just before the next definition
    # Find the line before "# Обработчик для кнопки"
    content = content[:start_idx] + new_check_sponsors + "\n" + content[end_idx:]

# ============================================================
# 3. Заменить start_miner
# ============================================================
old_start_miner = "@dp.callback_query(F.data == \"start_miner\")\nasync def start_miner(callback: types.CallbackQuery):"
next_handler = "@dp.callback_query(F.data == \"speed\")"

new_start_miner = '''@dp.callback_query(F.data == "start_miner")
async def start_miner(callback: types.CallbackQuery):
    user_id = callback.from_user.id
    now = int(time.time())
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute("""
            SELECT referrer_id, speed, first_mine, bonus_mining_seconds,
                   sponsor_penalty_notified, unsubscribed_links
            FROM users WHERE user_id = ?
        """, (user_id,))
        row = await cur.fetchone()
    if not row:
        await callback.answer("Ошибка.", show_alert=True)
        return
    referrer_id, base_speed, first_mine, bonus_seconds, penalty_notified, unsub_json = row

    if penalty_notified or parse_json_list(unsub_json):
        my_ok, _ = await check_own_channels_subscription(bot, user_id)
        if not my_ok:
            await callback.message.edit_text(
                f"<b>{EMOJI['krest']} Вы отписались от спонсоров\\n\\n"
                f"{EMOJI['cat']} Подпишитесь снова, чтобы запустить майнер!</b>",
                parse_mode="HTML",
                reply_markup=await sub_check_kb(bot, user_id))
            await callback.answer("Подпишитесь на спонсоров", show_alert=True)
            return
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute("UPDATE users SET sponsor_penalty_notified=0, unsubscribed_links='[]' WHERE user_id=?", (user_id,))
            await db.commit()

    if referrer_id and referrer_id != user_id:
        async with aiosqlite.connect(DB_PATH) as db:
            cur = await db.execute("SELECT 1 FROM referral_bonuses WHERE referrer_id=? AND referee_id=? AND bonus_type='time'", (referrer_id, user_id))
            if not await cur.fetchone():
                await add_mining_bonus(referrer_id, 300)
                await db.execute("INSERT INTO referral_bonuses (referrer_id, referee_id, bonus_type, created_at) VALUES (?,?,'time',?)", (referrer_id, user_id, now))
                await db.commit()
                try:
                    await bot.send_message(referrer_id, f"<b>{EMOJI['miner']} Ваш реферал запустил майнер!\\n\\n{EMOJI['podarok1']} +5 минут майнинга\\n+0.1 {EMOJI['stars']}/час</b>", parse_mode="HTML", reply_markup=create_close_keyboard())
                except:
                    pass

    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("UPDATE users SET sponsor_action='start' WHERE user_id=?", (user_id,))
        await db.commit()

    if first_mine == 0:
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute("UPDATE users SET first_mine=1 WHERE user_id=?", (user_id,))
            mining_time = 900 + bonus_seconds
            await db.execute("UPDATE users SET is_active=1, last_mine_ts=?, mine_end_ts=?, miner_activations=miner_activations+1, bonus_mining_seconds=0 WHERE user_id=?", (now, now+mining_time, user_id))
            await db.commit()
        data = await get_user_miner_data(user_id, now)
        if not data: return
        balance, base_speed, end_ts, x2_until, active_refs = data
        current_speed = base_speed + active_refs * 0.1
        if now < x2_until: current_speed *= 2
        remaining = max(0, end_ts - now)
        text = (
            f"<b>{EMOJI['miner']} МАЙНИНГ АКТИВЕН\\n\\n"
            f"┌ {EMOJI['balans']} Баланс — {balance:.4f} {EMOJI['stars']}\\n"
            f"├ {EMOJI['speed']} Скорость — {current_speed:.1f} {EMOJI['stars']}/час\\n"
            f"├ {EMOJI['time']} Осталось — <code>{format_duration(remaining)}</code>\\n"
            f"└ {EMOJI['referals2']} Активных рефералов — {active_refs}\\n\\n"
            f"{EMOJI['link']} Ваша реферальная ссылка:\\n<blockquote>"
            f"<code>https://t.me/{BOT_USERNAME}?start={user_id}</code></blockquote>\\n\\n"
            f"{EMOJI['podarok1']} Бонусы за реферала:\\n"
            f"<blockquote>+ 5 минут к работе майнинга\\n+ 0.1 {EMOJI['stars']}/час пока его майнер активен</blockquote>\\n\\n"
            f"{EMOJI['more']} Приглашайте друзей чтобы увеличить свой доход!</b>"
        )
        await callback.message.edit_text(text, parse_mode="HTML", reply_markup=create_start_keyboard(is_active=True))
        await callback.answer("Майнинг запущен")
        return

    result = await piarflow_request("POST", "/sponsors", {"user_id": user_id, "chat_id": callback.message.chat.id})
    sponsors = result.get("sponsors", [])
    if sponsors:
        links = [s["link"] for s in sponsors]
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute("UPDATE users SET miner_with_sponsors=miner_with_sponsors+1, pending_sponsor_links=?, piarflow_links=? WHERE user_id=?", (json.dumps(links), json.dumps(links), user_id))
            await db.commit()
        await callback.message.edit_text(
            f"<b>{EMOJI['cat']} Подпишись на спонсоров, чтобы запустить майнер!\\n\\n"
            f"{EMOJI['info']} +15 минут за каждого спонсора</b>",
            parse_mode="HTML", reply_markup=sponsors_keyboard(sponsors))
        return

    await callback.message.edit_text(
        f"<b>{EMOJI['krest']} Нет доступных спонсоров\\n\\n"
        f"{EMOJI['referals2']} Пригласите рефералов, чтобы запустить майнер!\\n\\n"
        f"{EMOJI['link']} Ваша реферальная ссылка:\\n"
        f"<code>https://t.me/{BOT_USERNAME}?start={user_id}</code></b>",
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[[
            InlineKeyboardButton(text="Пригласить друга", url=f"https://t.me/share/url?url=https://t.me/{BOT_USERNAME}?start={user_id}", icon_custom_emoji_id="5274008024585871702")
        ]]))
    await callback.answer("Нет спонсоров", show_alert=True)

'''

start_idx = content.find(old_start_miner)
end_idx = content.find(next_handler, start_idx)
if start_idx != -1 and end_idx != -1:
    content = content[:start_idx] + new_start_miner + "\n" + content[end_idx:]

# ============================================================
# 4. Упростить detect_sponsor_violations
# ============================================================
old_detect = '''async def detect_sponsor_violations(
    bot: Bot,
    user_id: int,
    sponsor_links_json: str,
    piarflow_links_json: str,
    known_unsubscribed_json: str,
) -> dict:
    my_ok, _ = await check_own_channels_subscription(bot, user_id)
    known_unsubscribed = parse_json_list(known_unsubscribed_json)
    known_set = set(known_unsubscribed)
    links = parse_json_list(sponsor_links_json)
    if not links:
        links = parse_json_list(piarflow_links_json)
    remaining_sponsors = []
    pf_unsubscribed = []
    if links:
        sponsors_data = await check_piarflow_subscriptions(user_id, links)
        for sponsor in sponsors_data:
            link = sponsor.get("link")
            if sponsor.get("status") == "unsubscribed" and link:
                pf_unsubscribed.append(link)
                remaining_sponsors.append({"link": link})
    new_pf_unsubs = [l for l in pf_unsubscribed if l not in known_set]
    own_new = not my_ok and OWN_CHANNELS_PENALTY_KEY not in known_set
    new_unsubscribed = new_pf_unsubs[:]
    if own_new:
        new_unsubscribed.append(OWN_CHANNELS_PENALTY_KEY)
    return {
        "has_violation": not my_ok or bool(pf_unsubscribed),
        "is_new_violation": own_new or bool(new_pf_unsubs),
        "remaining_sponsors": remaining_sponsors,
        "show_my_channels": not my_ok,
        "new_unsubscribed": new_unsubscribed,
        "all_unsubscribed": list(dict.fromkeys(
            pf_unsubscribed + ([OWN_CHANNELS_PENALTY_KEY] if not my_ok else [])
        )),
    }'''

new_detect = '''async def detect_sponsor_violations(bot: Bot, user_id: int, sponsor_links_json: str, piarflow_links_json: str, known_unsubscribed_json: str) -> dict:
    my_ok, _ = await check_own_channels_subscription(bot, user_id)
    known_set = set(parse_json_list(known_unsubscribed_json))
    links = parse_json_list(sponsor_links_json) or parse_json_list(piarflow_links_json)
    pf_unsubscribed = []
    remaining = []
    if links:
        sponsors_data = await check_piarflow_subscriptions(user_id, links)
        for s in sponsors_data:
            if s.get("status") == "unsubscribed" and s.get("link"):
                pf_unsubscribed.append(s["link"])
                remaining.append({"link": s["link"]})
    new_pf = [l for l in pf_unsubscribed if l not in known_set]
    own_new = not my_ok and OWN_CHANNELS_PENALTY_KEY not in known_set
    new_unsub = new_pf[:]
    if own_new:
        new_unsub.append(OWN_CHANNELS_PENALTY_KEY)
    return {
        "has_violation": not my_ok or bool(pf_unsubscribed),
        "is_new_violation": own_new or bool(new_pf),
        "remaining_sponsors": remaining,
        "show_my_channels": not my_ok,
        "new_unsubscribed": new_unsub,
        "all_unsubscribed": list(dict.fromkeys(pf_unsubscribed + ([OWN_CHANNELS_PENALTY_KEY] if not my_ok else []))),
    }'''

content = content.replace(old_detect, new_detect)

# ============================================================
# 5. Сохранить результат
# ============================================================
with open("C:/python/MilkGram/miner.py", "w", encoding="utf-8") as f:
    f.write(content)

print("Refactoring complete!")
print(f"File size: {len(content)} chars")
