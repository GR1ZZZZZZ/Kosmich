"""
Скрипт #4: замена profile_bonus на activity_bonus в miner.py
+ исправление клавиатуры "нет спонсоров"
+ исправление кнопки Назад
"""
with open("C:/python/MilkGram/miner.py", "r", encoding="utf-8") as f:
    content = f.read()

# ============================================================
# 1. Удалить profile_bonus_checker из main()
# ============================================================
content = content.replace(
    'asyncio.create_task(profile_bonus_checker())',
    '# activity bonus uses on-demand check, no loop needed'
)

# ============================================================
# 2. Заменить has_profile_bonus на check_activity_bonus
# ============================================================
old_has = '''async def has_profile_bonus(bot, user_id: int) -> bool:
    try:
        chat = await bot.get_chat(user_id)

        bio = chat.bio or ""

        return BONUS_TEXT.lower() in bio.lower()

    except Exception:
        return False'''

new_has = '''async def has_bio_bonus(bot, user_id: int) -> bool:
    try:
        chat = await bot.get_chat(user_id)
        return BONUS_TEXT.lower() in (chat.bio or "").lower()
    except Exception:
        return False

async def check_activity_bonus(db, user_id: int) -> dict:
    """Проверяет 3 условия бонуса за активность. Возвращает словарь с прогрессом."""
    cur = await db.execute("""
        SELECT total_mining_seconds, referals, activity_bonus_claimed
        FROM users WHERE user_id = ?
    """, (user_id,))
    row = await cur.fetchone()
    if not row:
        return {"mining": 0, "refs": 0, "bio": False, "claimed": False}
    mining_sec, refs, claimed = row
    mining_min = min(int(mining_sec or 0) // 60, 120)
    refs_count = min(refs or 0, 5)
    return {
        "mining": mining_min,
        "refs": refs_count,
        "bio": False,
        "claimed": bool(claimed),
        "all_done": mining_min >= 120 and refs_count >= 5,
    }'''

content = content.replace(old_has, new_has)

# ============================================================
# 3. Заменить bonus_keyboard
# ============================================================
old_bonus_kb = '''def bonus_keyboard():
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="Получить бонус",
                    callback_data="claim_profile_bonus", icon_custom_emoji_id="5274008024585871702", style="success"
                )
            ],
            [
                InlineKeyboardButton(
                    text="Назад",
                    callback_data="back_to_promo", icon_custom_emoji_id="5258236805890710909"
                )
            ]
        ]
    )'''

new_bonus_kb = '''def bonus_keyboard(claimed=False):
    buttons = []
    if not claimed:
        buttons.append([InlineKeyboardButton(
            text="Получить бонус",
            callback_data="claim_activity_bonus", icon_custom_emoji_id="5274008024585871702", style="success"
        )])
    buttons.append([InlineKeyboardButton(
        text="Назад",
        callback_data="back_to_promo", icon_custom_emoji_id="5258236805890710909"
    )])
    return InlineKeyboardMarkup(inline_keyboard=buttons)'''

content = content.replace(old_bonus_kb, new_bonus_kb)

# ============================================================
# 4. Заменить handler бонуса (@dp.callback_query(F.data == "bonus"))
# ============================================================
old_bonus_handler = '''@dp.callback_query(F.data == "bonus")
async def profile_bonus(callback: types.CallbackQuery):

    found = await has_profile_bonus(bot, callback.from_user.id)

    status = (
        f"{EMOJI['da']} Приписка активна"
        if found else
        f"{EMOJI['krest']} Приписка не найдена"
    )

    await callback.message.edit_text(
        f"<b>{EMOJI['bonus']} Бонус за приписку\\n\\n"
        f"{EMOJI['info']} Статус: {status}\\n\\n"
        f"<code>{BONUS_TEXT}</code>\\n\\n"
        f"{EMOJI['eye']} Добавьте этот текст в описание профиля и забирайте "
        f"+120 минут майнинга каждый день\\n\\n"
        f"<blockquote>"
        f"{EMOJI['dengi']} Одна приписка открывает бонусы сразу во всех наших "
        f"<a href='https://t.me/PrismG1fts'><b>проектах!</b></a>"
        f"</blockquote>\\n\\n{EMOJI['voskl']} Не убирайте приписку, если не хотите получить штраф</b>",
        parse_mode="HTML",
        reply_markup=bonus_keyboard()
    )

    await callback.answer()'''

new_bonus_handler = '''@dp.callback_query(F.data == "bonus")
async def activity_bonus_handler(callback: types.CallbackQuery):
    user_id = callback.from_user.id
    async with aiosqlite.connect(DB_PATH) as db:
        progress = await check_activity_bonus(db, user_id)
    bio_ok = await has_bio_bonus(bot, user_id)
    progress["bio"] = bio_ok
    progress["all_done"] = progress["mining"] >= 120 and progress["refs"] >= 5 and bio_ok
    mining_status = f"{EMOJI['da'] if progress['mining'] >= 120 else EMOJI['krest']} {progress['mining']}/120 мин"
    refs_status = f"{EMOJI['da'] if progress['refs'] >= 5 else EMOJI['krest']} {progress['refs']}/5 реф."
    bio_status = f"{EMOJI['da'] if bio_ok else EMOJI['krest']} {'Активен' if bio_ok else 'Не активен'}"
    status_line = f"{EMOJI['da']} Все условия выполнены!" if progress["all_done"] and not progress["claimed"] else (f"{EMOJI['da']} Бонус получен!" if progress["claimed"] else f"{EMOJI['info']} Выполните условия:")
    await callback.message.edit_text(
        f"<b>{EMOJI['bonus']} Бонус за активность\\n\\n"
        f"{status_line}\\n\\n"
        f"{EMOJI['miner']} Майнить 120 минут\\n{mining_status}\\n\\n"
        f"{EMOJI['referals2']} Пригласить 5 рефералов\\n{refs_status}\\n\\n"
        f"{EMOJI['eye']} Иметь приписку\\n{bio_status}\\n\\n"
        f"<blockquote>{EMOJI['podarok1']} Награда: +200 минут майнинга\\n"
        f"{EMOJI['info']} Приписка: <code>{BONUS_TEXT}</code></blockquote></b>",
        parse_mode="HTML",
        reply_markup=bonus_keyboard(claimed=progress["claimed"])
    )
    await callback.answer()'''

content = content.replace(old_bonus_handler, new_bonus_handler)

# ============================================================
# 5. Заменить claim_profile_bonus на claim_activity_bonus
# ============================================================
old_claim = '''@dp.callback_query(F.data == "claim_profile_bonus")
async def claim_profile_bonus(callback: types.CallbackQuery):

    user_id = callback.from_user.id
    now = int(time.time())

    if not await has_profile_bonus(bot, user_id):

        await callback.answer(
            "\\u274c Приписка не найдена",
            show_alert=True
        )
        return


    async with aiosqlite.connect(DB_PATH) as db:

        cur = await db.execute("""
            SELECT
                last_profile_bonus,
                profile_bonus_available_ts
            FROM users
            WHERE user_id = ?
        """, (user_id,))

        row = await cur.fetchone()



        if not row:
            await callback.answer(
                "Ошибка пользователя",
                show_alert=True
            )
            return



        last_bonus, available_ts = row



        if available_ts and now < available_ts:

            left = available_ts - now

            await callback.answer(
                f"Следующий бонус через {format_duration(left)}",
                show_alert=True
            )
            return




        await db.execute("""
            UPDATE users
            SET
                profile_bonus_active = 1,
                last_profile_bonus = ?,
                profile_bonus_available_ts = ?
            WHERE user_id = ?
        """, (
            now,
            now + 86400,
            user_id
        ))

        await db.commit()

    cur = await db.execute(
        """
        SELECT profile_bonus_was_removed
        FROM users
        WHERE user_id = ?
        """,
        (user_id,)
    )

    was_removed = (await cur.fetchone())[0]

    if was_removed == 1:
        await db.execute(
            """
            UPDATE users
            SET
                profile_bonus_returned = 1,
                profile_bonus_was_removed = 0
            WHERE user_id = ?
            """,
            (user_id,)
        )
    await add_mining_bonus(user_id, 7200)


    await callback.answer(
        "\\U0001f389 Вы получили +120 минут майнинга!",
        show_alert=True
    )'''

new_claim = '''@dp.callback_query(F.data == "claim_activity_bonus")
async def claim_activity_bonus(callback: types.CallbackQuery):
    user_id = callback.from_user.id
    now = int(time.time())
    async with aiosqlite.connect(DB_PATH) as db:
        progress = await check_activity_bonus(db, user_id)
    bio_ok = await has_bio_bonus(bot, user_id)
    if not (progress["mining"] >= 120 and progress["refs"] >= 5 and bio_ok):
        await callback.answer("Не все условия выполнены!", show_alert=True)
        return
    if progress["claimed"]:
        await callback.answer("Бонус уже получен!", show_alert=True)
        return
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("UPDATE users SET activity_bonus_claimed=1 WHERE user_id=?", (user_id,))
        await db.commit()
    await add_mining_bonus(user_id, 12000)
    await callback.answer("+200 минут майнинга!", show_alert=True)
    async with aiosqlite.connect(DB_PATH) as db:
        progress = await check_activity_bonus(db, user_id)
    progress["bio"] = bio_ok
    progress["all_done"] = True
    progress["claimed"] = True
    mining_status = f"{EMOJI['da']} {progress['mining']}/120 мин"
    refs_status = f"{EMOJI['da']} {progress['refs']}/5 реф."
    bio_status = f"{EMOJI['da']} Активен"
    await callback.message.edit_text(
        f"<b>{EMOJI['bonus']} Бонус за активность\\n\\n"
        f"{EMOJI['da']} Бонус получен!\\n\\n"
        f"{EMOJI['miner']} Майнить 120 минут\\n{mining_status}\\n\\n"
        f"{EMOJI['referals2']} Пригласить 5 рефералов\\n{refs_status}\\n\\n"
        f"{EMOJI['eye']} Иметь приписку\\n{bio_status}\\n\\n"
        f"<blockquote>{EMOJI['podarok1']} +200 минут майнинга начислено!</blockquote></b>",
        parse_mode="HTML",
        reply_markup=bonus_keyboard(claimed=True)
    )'''

content = content.replace(old_claim, new_claim)

# ============================================================
# 6. Удалить remove_profile_bonus и profile_bonus_checker
# ============================================================
# Find and remove remove_profile_bonus
start_marker = "async def remove_profile_bonus(user_id):"
end_marker = "async def profile_bonus_checker():"
idx1 = content.find(start_marker)
idx2 = content.find(end_marker)
if idx1 != -1 and idx2 != -1:
    content = content[:idx1] + content[idx2:]

# Find and remove profile_bonus_checker
start_marker = "async def profile_bonus_checker():"
end_marker = "@dp.callback_query(F.data == \"promo\")"
idx1 = content.find(start_marker)
idx2 = content.find(end_marker)
if idx1 != -1 and idx2 != -1:
    content = content[:idx1] + content[idx2:]

# ============================================================
# 7. Исправить клавиатуру "нет спонсоров" в start_miner
# ============================================================
old_no_sponsors_kb = '''        reply_markup=InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text="Продлить майнер",
                        callback_data="start_miner",icon_custom_emoji_id="5344026935087346880", style="success"
                    )],
                    [InlineKeyboardButton(
                        text="Пригласить друга",
                        url=f"https://t.me/share/url?url=https://t.me/{BOT_USERNAME}?start={user_id}",
                        icon_custom_emoji_id="5274008024585871702", style="primary"
                    )
                ]
            ]
        )'''

new_no_sponsors_kb = '''        reply_markup=InlineKeyboardMarkup(
            inline_keyboard=[
                [InlineKeyboardButton(
                    text="Продлить майнер",
                    callback_data="start_miner", icon_custom_emoji_id="5344026935087346880", style="success"
                )],
                [InlineKeyboardButton(
                    text="Бонус", callback_data="bonus", icon_custom_emoji_id="5278467510604160626"
                ), InlineKeyboardButton(
                    text="Промокод", callback_data="promo", icon_custom_emoji_id="5204136981218495781"
                )],
                [InlineKeyboardButton(
                    text="Вывести", callback_data="withdraw", icon_custom_emoji_id="5303257091174068625"
                )],
                [InlineKeyboardButton(
                    text="Пригласить друга",
                    url=f"https://t.me/share/url?url=https://t.me/{BOT_USERNAME}?start={user_id}",
                    icon_custom_emoji_id="5274008024585871702", style="primary"
                )]
            ]
        )'''

content = content.replace(old_no_sponsors_kb, new_no_sponsors_kb)

# ============================================================
# 8. Исправить back_to_promo - проверять no_sponsors_flag
# ============================================================
old_back_promo = '''@dp.callback_query(F.data == "back_to_promo")
async def back_to_promo(callback: types.CallbackQuery, state: FSMContext):

    await state.clear()

    user_id = callback.from_user.id

    await show_miner_menu(
        user_id,
        callback.message
    )

    await callback.answer()'''

new_back_promo = '''@dp.callback_query(F.data == "back_to_promo")
async def back_to_promo(callback: types.CallbackQuery, state: FSMContext):
    await state.clear()
    user_id = callback.from_user.id
    now = int(time.time())
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute("SELECT is_active, no_sponsors_flag FROM users WHERE user_id=?", (user_id,))
        row = await cur.fetchone()
    is_active, no_sponsors = row if row else (0, 0)
    if is_active:
        await show_miner_menu(user_id, callback.message)
    elif no_sponsors:
        data = await get_user_miner_data(user_id, now)
        if data:
            balance, base_speed, end_ts, x2_until, active_refs = data
            current_speed = base_speed + active_refs * 0.1
            if now < x2_until: current_speed *= 2
            remaining = max(0, end_ts - now)
            await callback.message.edit_text(
                f"<b>{EMOJI['krest']} Нет доступных спонсоров\\n\\n"
                f"┌ {EMOJI['balans']} Баланс — {balance:.4f} {EMOJI['stars']}\\n"
                f"├ {EMOJI['speed']} Скорость — {current_speed:.1f} {EMOJI['stars']}/час\\n"
                f"├ {EMOJI['time']} Осталось — <code>{format_duration(remaining)}</code>\\n"
                f"└ {EMOJI['referals2']} Активных рефералов — {active_refs}\\n\\n"
                f"{EMOJI['referals2']} Пригласите рефералов, чтобы запустить майнер\\n\\n"
                f"{EMOJI['link']} Ваша реферальная ссылка:\\n"
                f"<code>https://t.me/{BOT_USERNAME}?start={user_id}</code></b>",
                parse_mode="HTML",
                reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                    [InlineKeyboardButton(text="Продлить майнер", callback_data="start_miner", icon_custom_emoji_id="5344026935087346880", style="success")],
                    [InlineKeyboardButton(text="Бонус", callback_data="bonus", icon_custom_emoji_id="5278467510604160626"), InlineKeyboardButton(text="Промокод", callback_data="promo", icon_custom_emoji_id="5204136981218495781")],
                    [InlineKeyboardButton(text="Вывести", callback_data="withdraw", icon_custom_emoji_id="5303257091174068625")],
                    [InlineKeyboardButton(text="Пригласить друга", url=f"https://t.me/share/url?url=https://t.me/{BOT_USERNAME}?start={user_id}", icon_custom_emoji_id="5274008024585871702")]
                ])
            )
    else:
        await show_miner_menu(user_id, callback.message)
    await callback.answer()'''

content = content.replace(old_back_promo, new_back_promo)

# ============================================================
# 9. Добавить no_sponsors_flag в start_miner
# ============================================================
old_start_sponsors_empty = '''    await callback.answer(
        text="❌ Пригласите рефералов или подождите когда появятся спонсоры!",
        show_alert=True
    )'''

new_start_sponsors_empty = '''    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("UPDATE users SET no_sponsors_flag=1 WHERE user_id=?", (user_id,))
        await db.commit()
    await callback.answer(
        text="Пригласите рефералов или подождите когда появятся спонсоры!",
        show_alert=True
    )'''

content = content.replace(old_start_sponsors_empty, new_start_sponsors_empty)

# Also set no_sponsors_flag=0 when sponsors ARE available
old_start_sponsors_available = '''    if sponsors:
        links = [s["link"] for s in sponsors]
        total_minutes = len(sponsors) * 15

        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute(
                "UPDATE users SET miner_with_sponsors=miner_with_sponsors+1, pending_sponsor_links=?, piarflow_links=? WHERE user_id=?",
                (json.dumps(links), json.dumps(links), user_id)
            )
            await db.commit()'''

new_start_sponsors_available = '''    if sponsors:
        links = [s["link"] for s in sponsors]
        total_minutes = len(sponsors) * 15
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute(
                "UPDATE users SET miner_with_sponsors=miner_with_sponsors+1, pending_sponsor_links=?, piarflow_links=?, no_sponsors_flag=0 WHERE user_id=?",
                (json.dumps(links), json.dumps(links), user_id)
            )
            await db.commit()'''

content = content.replace(old_start_sponsors_available, new_start_sponsors_available)

# ============================================================
# 10. Исправить promo_back
# ============================================================
old_promo_back = '''@dp.callback_query(F.data == "promo_back")
async def promo_back(callback: CallbackQuery, state: FSMContext):
    await show_miner_menu(
        callback.from_user.id,
        callback.message
    )

    # Очищаем состояние для конкретного пользователя
    await state.clear()

    await callback.answer()'''

new_promo_back = '''@dp.callback_query(F.data == "promo_back")
async def promo_back(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    user_id = callback.from_user.id
    now = int(time.time())
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute("SELECT is_active, no_sponsors_flag FROM users WHERE user_id=?", (user_id,))
        row = await cur.fetchone()
    is_active, no_sponsors = row if row else (0, 0)
    if is_active:
        await show_miner_menu(user_id, callback.message)
    elif no_sponsors:
        data = await get_user_miner_data(user_id, now)
        if data:
            balance, base_speed, end_ts, x2_until, active_refs = data
            current_speed = base_speed + active_refs * 0.1
            if now < x2_until: current_speed *= 2
            remaining = max(0, end_ts - now)
            await callback.message.edit_text(
                f"<b>{EMOJI['krest']} Нет доступных спонсоров\\n\\n"
                f"┌ {EMOJI['balans']} Баланс — {balance:.4f} {EMOJI['stars']}\\n"
                f"├ {EMOJI['speed']} Скорость — {current_speed:.1f} {EMOJI['stars']}/час\\n"
                f"├ {EMOJI['time']} Осталось — <code>{format_duration(remaining)}</code>\\n"
                f"└ {EMOJI['referals2']} Активных рефералов — {active_refs}\\n\\n"
                f"{EMOJI['referals2']} Пригласите рефералов, чтобы запустить майнер\\n\\n"
                f"{EMOJI['link']} Ваша реферальная ссылка:\\n"
                f"<code>https://t.me/{BOT_USERNAME}?start={user_id}</code></b>",
                parse_mode="HTML",
                reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                    [InlineKeyboardButton(text="Продлить майнер", callback_data="start_miner", icon_custom_emoji_id="5344026935087346880", style="success")],
                    [InlineKeyboardButton(text="Бонус", callback_data="bonus", icon_custom_emoji_id="5278467510604160626"), InlineKeyboardButton(text="Промокод", callback_data="promo", icon_custom_emoji_id="5204136981218495781")],
                    [InlineKeyboardButton(text="Вывести", callback_data="withdraw", icon_custom_emoji_id="5303257091174068625")],
                    [InlineKeyboardButton(text="Пригласить друга", url=f"https://t.me/share/url?url=https://t.me/{BOT_USERNAME}?start={user_id}", icon_custom_emoji_id="5274008024585871702")]
                ])
            )
    else:
        await show_miner_menu(user_id, callback.message)
    await callback.answer()'''

content = content.replace(old_promo_back, new_promo_back)

# ============================================================
# 11. Добавить DB колонки в init_db
# ============================================================
# Add activity_bonus_claimed and no_sponsors_flag after existing ALTER TABLE block
old_alter = '''        for col_def in (
            "sponsor_subscribed_at TEXT DEFAULT '{}'",
            "sponsor_penalty_notified INTEGER DEFAULT 0",
        ):
            try:
                await db.execute(f"ALTER TABLE users ADD COLUMN {col_def}")
            except Exception:
                pass
        await db.commit()'''

new_alter = '''        for col_def in (
            "sponsor_subscribed_at TEXT DEFAULT '{}'",
            "sponsor_penalty_notified INTEGER DEFAULT 0",
            "activity_bonus_claimed INTEGER DEFAULT 0",
            "no_sponsors_flag INTEGER DEFAULT 0",
        ):
            try:
                await db.execute(f"ALTER TABLE users ADD COLUMN {col_def}")
            except Exception:
                pass
        await db.commit()'''

content = content.replace(old_alter, new_alter)

with open("C:/python/MilkGram/miner.py", "w", encoding="utf-8") as f:
    f.write(content)

print("miner.py activity bonus refactoring done!")
print(f"Size: {len(content)} chars, ~{content.count(chr(10))} lines")
