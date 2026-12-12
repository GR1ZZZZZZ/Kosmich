const fs = require('fs');

const content = fs.readFileSync('C:\\python\\MilkGram\\bots\\krug.py', 'utf8');

// Find the position before main() function
const mainIndex = content.indexOf('async function main()');

if (mainIndex === -1) {
    console.log('main() not found');
    process.exit(1);
}

// Find the line before main()
const beforeMain = content.substring(0, mainIndex);
const lastNewline = beforeMain.lastIndexOf('\n\n');

const handlersCode = `\n\n# ============================================================
# FSM HANDLERS FOR AUTHOR PROFILE CREATION
# ============================================================

@dp.callback_query(F.data == "btn_agree")
async def author_setup_start(callback_query: CallbackQuery, state: FSMContext):
    """Начало настройки профиля автора - запрос фото"""
    await state.clear()
    await state.set_state(AuthorProfileStates.waiting_photo)
    
    prefs = await get_user_prefs(callback_query.from_user.id)
    lang = prefs['language']
    
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text=TEXTS[lang]["btn_back"], callback_data="back_to_main"))
    
    text = (
        f"<b>{TEXTS[lang]['profile_photo_prompt']}</b>\\n\\n"
        f"<b>{TEXTS[lang]['photo_instruction']}</b>"
    )
    
    await callback_query.message.edit_text(text, reply_markup=kb.as_markup(), parse_mode='HTML')
    await callback_query.answer()


@dp.message(AuthorProfileStates.waiting_photo, F.photo)
async def author_setup_photo(message: Message, state: FSMContext):
    """Получение фото для анкеты"""
    photo_file_id = message.photo[-1].file_id
    await state.update_data(profile_photo=message.photo[-1].file_id)
    await state.set_state(AuthorProfileStates.waiting_description)
    
    prefs = await get_user_prefs(message.from_user.id)
    lang = prefs['language']
    
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text=TEXTS[lang]["btn_back"], callback_data="back_to_main"))
    
    text = TEXTS[lang]["profile_desc_prompt"]
    await message.answer(text, reply_markup=kb.as_markup(), parse_mode='HTML')


@dp.message(AuthorProfileStates.waiting_description, F.text)
async def author_setup_description(message: Message, state: FSMContext):
    """Получение описания анкеты"""
    desc = message.text.strip()
    if desc == "-":
        desc = ""
    await state.update_data(profile_desc=desc)
    await state.set_state(AuthorProfileStates.waiting_gender)
    
    prefs = await get_user_prefs(message.from_user.id)
    lang = prefs['language']
    
    kb = InlineKeyboardBuilder()
    kb.row(
        InlineKeyboardButton(text=f"{EMOJI['girl']} {TEXTS[lang]['btn_girl']}", callback_data="gender_girl"),
        InlineKeyboardButton(text=f"{EMOJI['boy']} {TEXTS[lang]['btn_boy']}", callback_data="gender_boy"),
    )
    kb.row(InlineKeyboardButton(text=TEXTS[lang]["btn_any"], callback_data="gender_any"))
    kb.row(InlineKeyboardButton(text=TEXTS[lang]["btn_back"], callback_data="back_to_main"))
    
    text = TEXTS[lang]["gender_prompt"]
    await message.answer(text, reply_markup=kb.as_markup(), parse_mode='HTML')


@dp.callback_query(F.data.in_(["gender_girl", "gender_boy", "gender_any"]), AuthorProfileStates.waiting_gender)
async def author_setup_gender(callback_query: CallbackQuery, state: FSMContext):
    """Выбор пола"""
    gender_map = {"gender_girl": "girl", "gender_boy": "boy", "gender_any": "any"}
    gender = gender_map[callback_query.data]
    await state.update_data(profile_gender=gender)
    await state.set_state(AuthorProfileStates.waiting_circle_price)
    
    prefs = await get_user_prefs(callback_query.from_user.id)
    lang = prefs['language']
    
    kb = InlineKeyboardBuilder()
    kb.row(
        InlineKeyboardButton(text="30 ©", callback_data="price_30"),
        InlineKeyboardButton(text="50 ©", callback_data="price_50"),
        InlineKeyboardButton(text="100 ©", callback_data="price_100"),
    )
    kb.row(
        InlineKeyboardButton(text="250 ©", callback_data="price_250"),
        InlineKeyboardButton(text="500 ©", callback_data="price_500"),
        InlineKeyboardButton(text="1000 ©", callback_data="price_1000"),
    )
    kb.row(InlineKeyboardButton(text=TEXTS[lang]["btn_back"], callback_data="back_to_main"))
    
    text = TEXTS[lang]["circle_price_prompt"]
    await callback_query.message.edit_text(text, reply_markup=kb.as_markup(), parse_mode='HTML')
    await callback_query.answer()


@dp.callback_query(F.data.in_(["price_30", "price_50", "price_100", "price_250", "price_500", "price_1000"]), AuthorProfileStates.waiting_circle_price)
async def author_setup_circle_price(callback_query: CallbackQuery, state: FSMContext):
    """Выбор цены кружков"""
    price_map = {"price_30": 30, "price_50": 50, "price_100": 100, "price_250": 250, "price_500": 500, "price_1000": 1000}
    price = price_map[callback_query.data]
    
    if price < 20 or price > 10000:
        await callback_query.answer(TEXTS[prefs['language']]["price_invalid"], show_alert=True)
        return
    
    await state.update_data(circle_price=price)
    await state.set_state(AuthorProfileStates.waiting_dm_price)
    
    prefs = await get_user_prefs(callback_query.from_user.id)
    lang = prefs['language']
    
    kb = InlineKeyboardBuilder()
    kb.row(
        InlineKeyboardButton(text=TEXTS[lang]["btn_sell_dm_yes"], callback_data="dm_yes"),
        InlineKeyboardButton(text=TEXTS[lang]["btn_no_dm"], callback_data="dm_no"),
    )
    kb.row(InlineKeyboardButton(text=TEXTS[lang]["btn_back"], callback_data="back_to_main"))
    
    text = TEXTS[lang]["dm_prompt"]
    await callback_query.message.edit_text(text, reply_markup=kb.as_markup(), parse_mode='HTML')
    await callback_query.answer()


@dp.callback_query(F.data == "dm_yes", AuthorProfileStates.waiting_dm_price)
async def author_setup_dm_yes(callback_query: CallbackQuery, state: FSMContext):
    """Выбор продажи лички - запрос цены"""
    await state.set_state(AuthorProfileStates.waiting_dm_price)
    
    prefs = await get_user_prefs(callback_query.from_user.id)
    lang = prefs['language']
    
    kb = InlineKeyboardBuilder()
    kb.row(
        InlineKeyboardButton(text="30 ©", callback_data="dm_price_30"),
        InlineKeyboardButton(text="50 ©", callback_data="dm_price_50"),
        InlineKeyboardButton(text="100 ©", callback_data="dm_price_100"),
    )
    kb.row(
        InlineKeyboardButton(text="250 ©", callback_data="dm_price_250"),
        InlineKeyboardButton(text="500 ©", callback_data="dm_price_500"),
        InlineKeyboardButton(text="1000 ©", callback_data="dm_price_1000"),
    )
    kb.row(InlineKeyboardButton(text=TEXTS[lang]["btn_back"], callback_data="back_to_main"))
    
    text = TEXTS[lang]["dm_price_prompt"]
    await callback_query.message.edit_text(text, reply_markup=kb.as_markup(), parse_mode='HTML')
    await callback_query.answer()


@dp.callback_query(F.data == "dm_no", AuthorProfileStates.waiting_dm_price)
async def author_setup_dm_no(callback_query: CallbackQuery, state: FSMContext):
    """Выбор 'не продавать личку'"""
    await state.update_data(dm_price=0)
    await state.set_state(AuthorProfileStates.waiting_confirmation)
    await show_confirmation_screen(callback_query, state)


@dp.callback_query(F.data.in_(["dm_price_30", "dm_price_50", "dm_price_100", "dm_price_250", "dm_price_500", "dm_price_1000"]), AuthorProfileStates.waiting_dm_price)
async def author_setup_dm_price(callback_query: CallbackQuery, state: FSMContext):
    """Выбор цены лички"""
    price_map = {"dm_price_30": 30, "dm_price_50": 50, "dm_price_100": 100, "dm_price_250": 250, "dm_price_500": 500, "dm_price_1000": 1000}
    price = price_map[callback_query.data]
    
    if price < 30 or price > 1000:
        await callback_query.answer("Некорректная цена", show_alert=True)
        return
    
    await state.update_data(dm_price=price)
    await state.set_state(AuthorProfileStates.waiting_confirmation)
    await show_confirmation_screen(callback_query, state)


async def show_confirmation_screen(callback_query: CallbackQuery, state: FSMContext):
    """Показ экрана подтверждения перед отправкой на модерацию"""
    data = await state.get_data()
    prefs = await get_user_prefs(callback_query.from_user.id)
    lang = prefs['language']
    
    gender_labels = {"girl": "Девушка", "boy": "Парень", "any": "Любой"}
    gender_text = gender_labels.get(data.get('profile_gender', 'any'), "Любой")
    
    dm_price = data.get('dm_price', 0)
    dm_text = "Не продавать" if dm_price == 0 else f"{dm_price} {EMOJI['coin']}"
    
    text = (
        f"<b>Проверьте данные анкеты:</b>\\n\\n"
        f"<b>Фото:</b> {'Есть' if data.get('profile_photo') else 'Нет'}\\n"
        f"<b>Описание:</b> {data.get('profile_desc', 'Нет') or 'Нет'}\\n"
        f"<b>Пол:</b> {gender_text}\\n"
        f"<b>Цена кружков:</b> {data.get('circle_price', 0)} {EMOJI['coin']}\\n"
        f"<b>Цена лички:</b> {dm_text}\\n\\n"
        f"<b>Всё верно? Отправляем на модерацию.</b>"
    )
    
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text="✅ Отправить на модерацию", callback_data="submit_application"))
    kb.row(InlineKeyboardButton(text="⬅️ Назад", callback_data="edit_dm_price"))
    kb.row(InlineKeyboardButton(text="❌ Отменить", callback_data="back_to_main"))
    
    await callback_query.message.edit_text(text, reply_markup=kb.as_markup(), parse_mode='HTML')


@dp.callback_query(F.data == "submit_application", AuthorProfileStates.waiting_confirmation)
async def submit_application(callback_query: CallbackQuery, state: FSMContext):
    """Отправка анкеты на модерацию"""
    data = await state.get_data()
    user_id = callback_query.from_user.id
    
    async with aiosqlite.connect('data/krug_users.db') as db:
        await db.execute(
            """INSERT INTO author_applications 
               (user_id, photo_file_id, description, gender, circle_price, dm_price, status)
               VALUES (?, ?, ?, ?, ?, ?, 2)""",
            (user_id, data.get('profile_photo'), data.get('profile_desc', ''),
             data.get('profile_gender'), data.get('circle_price'), data.get('dm_price', 0)))
        await db.commit()
    
    # Notify admin
    await notify_admin_new_application(callback_query.from_user.id)
    
    await state.clear()
    
    prefs = await get_user_prefs(callback_query.from_user.id)
    lang = prefs['language']
    
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text=TEXTS[lang]["btn_back"], callback_data="back_to_main"))
    
    text = f"<b>{TEXTS[callback_query.from_user.id]['application_submitted']}</b>"
    await callback_query.message.edit_text(text, reply_markup=kb.as_markup(), parse_mode='HTML')
    await callback_query.answer(TEXTS[lang]["application_sent"], show_alert=True)


async def notify_admin_new_application(user_id: int):
    """Уведомление админа о новой заявке"""
    async with aiosqlite.connect('data/krug_users.db') as db:
        cursor = await db.execute(
            "SELECT id, user_id, photo_file_id, description, gender, circle_price, dm_price FROM author_applications WHERE user_id = ? ORDER BY id DESC LIMIT 1",
            (user_id,))
        app = await cursor.fetchone()
    
    if not app:
        return
    
    app_id, uid, photo_id, desc, gender, c_price, dm_price = app
    
    async with aiosqlite.connect('data/krug_users.db') as db:
        cursor = await db.execute("SELECT first_name, username, balance FROM users WHERE user_id = ?", (user_id,))
        user = await cursor.fetchone()
    
    name = user[0] if user else str(user_id)
    username = f"@{user[1]}" if user and user[1] else "нет"
    
    gender_map = {"girl": "👩 Девушка", "boy": "👨 Парень", "any": "👤 Любой"}
    
    text = (
        f"<b>📝 Новая заявка на анкету автора #{app_id}</b>\\n\\n"
        f"<b>Пользователь:</b> {name} ({username})\\n"
        f"<b>ID:</b> {uid}\\\\n"
        f"<b>Баланс:</b> {balance} {EMOJI['coin']}\\\\n\\n"
        f"<b>Пол:</b> {gender_map.get(gender, '?')}\\\\n"
        f"<b>Цена кружков:</b> {c_price} {EMOJI['coin']}\\\\n"
        f"<b>Цена лички:</b> {'Не продавать' if dm_price == 0 else str(dm_price) + ' ' + EMOJI['coin']}\\\\n\\n"
        f"<b>Описание:</b> {desc or 'Нет'}"
    )
    
    kb = InlineKeyboardBuilder()
    kb.row(
        InlineKeyboardButton(text="✅ Одобрить", callback_data=f"approve_app_{app_id}"),
        InlineKeyboardButton(text="❌ Отклонить", callback_data=f"reject_app_{app_id}"),
    )
    kb.row(InlineKeyboardButton(text="✏️ Требует правки", callback_data=f"revise_app_{app_id}"))
    
    if photo_id:
        await bot.send_photo(ADMIN_ID, photo_id, caption=text, reply_markup=kb.as_markup(), parse_mode='HTML')
    else:
        await bot.send_message(ADMIN_ID, text, reply_markup=kb.as_markup(), parse_mode='HTML')


@dp.callback_query(F.data.startswith("approve_app_"))
async def approve_application(callback_query: CallbackQuery):
    """Одобрение анкеты админом"""
    if callback_query.from_user.id != ADMIN_ID:
        await callback_query.answer("Нет прав", show_alert=True)
        return
    
    app_id = int(callback_query.data.split("_")[-1])
    
    async with aiosqlite.connect('data/krug_users.db') as db:
        cursor = await db.execute("SELECT user_id, photo_file_id, description, gender, circle_price, dm_price FROM author_applications WHERE id = ?", (app_id,))
        app = await cursor.fetchone()
        if not app:
            await callback_query.answer("Заявка не найдена", show_alert=True)
            return
        
        user_id, photo_id, desc, gender, c_price, dm_price = app
        
        # Update application status
        await db.execute("UPDATE author_applications SET status = 0, admin_id = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?", (ADMIN_ID, app_id))
        
        # Update user as approved author
        await db.execute("""UPDATE users SET is_author_approved = 1, profile_photo = ?, profile_desc = ?, profile_gender = ?, circle_price = ?, dm_price = ? WHERE user_id = ?""",
                        (photo_id, desc, gender, c_price, dm_price, user_id))
        await db.commit()
    
    # Notify user
    try:
        await bot.send_message(
            user_id,
            f"<b>✅ Ваша анкета одобрена!</b>\\n\\nЗапишите свои первые кружки и ждите покупок",
            parse_mode='HTML'
        )
    except:
        pass
    
    await callback_query.message.edit_text(
        f"<b>✅ Заявка #{app_id} одобрена</b>\\n\\nПользователь уведомлен.",
        parse_mode='HTML'
    )
    await callback_query.answer("Одобрено")


@dp.callback_query(F.data.startswith("reject_app_"))
async def reject_application(callback_query: CallbackQuery):
    """Отклонение анкеты"""
    if callback_query.from_user.id != ADMIN_ID:
        await callback_query.answer("Нет прав", show_alert=True)
        return
    
    app_id = int(callback_query.data.split("_")[-1])
    
    async with aiosqlite.connect('data/krug_users.db') as db:
        cursor = await db.execute("SELECT user_id FROM author_applications WHERE id = ?", (app_id,))
        app = await cursor.fetchone()
        if not app:
            await callback_query.answer("Заявка не найдена", show_alert=True)
            return
        user_id = app[0]
        await db.execute("UPDATE author_applications SET status = 1, admin_id = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?", (ADMIN_ID, app_id))
        await db.commit()
    
    try:
        await bot.send_message(user_id, "<b>❌ Ваша анкета отклонена</b>\\n\\nВы можете подать новую заявку.", parse_mode='HTML')
    except:
        pass
    
    await callback_query.message.edit_text(f"<b>❌ Заявка #{app_id} отклонена</b>", parse_mode='HTML')
    await callback_query.answer("Отклонено")


@dp.callback_query(F.data.startswith("revise_app_"))
async def revise_application(callback_query: CallbackQuery):
    """Запрос правок анкеты"""
    if callback_query.from_user.id != ADMIN_ID:
        await callback_query.answer("Нет прав", show_alert=True)
        return
    
    app_id = int(callback_query.data.split("_")[-1])
    
    # Show modal for admin to enter comment
    await callback_query.answer("Напишите причину отклонения в ответном сообщении", show_alert=True)
    # TODO: Implement modal input for admin comment


# Admin circle approval
@dp.callback_query(F.data.startswith("approve_circle_"))
async def approve_circle(callback_query: CallbackQuery):
    if callback_query.from_user.id != ADMIN_ID:
        await callback_query.answer("Нет прав", show_alert=True)
        return
    
    circle_id = int(callback_query.data.split("_")[-1])
    
    async with aiosqlite.connect('data/krug_users.db') as db:
        cursor = await db.execute("SELECT author_id, file_id FROM author_circles WHERE id = ?", (circle_id,))
        circle = await cursor.fetchone()
        if not circle:
            await callback_query.answer("Кружок не найден", show_alert=True)
            return
        author_id, file_id = circle
        
        await db.execute("UPDATE author_circles SET status = 1, approved_at = CURRENT_TIMESTAMP, approved_by = ? WHERE id = ?", (ADMIN_ID, circle_id))
        await db.execute("UPDATE users SET total_circles = total_circles + 1 WHERE user_id = ?", (circle[0],))
        await db.commit()
    
    try:
        await bot.send_message(circle[0], f"<b>✅ Ваш кружок одобрен и добавлен в пул!</b>", parse_mode='HTML')
    except:
        pass
    
    await callback_query.message.edit_text(f"<b>✅ Кружок #{circle_id} одобрен</b>", parse_mode='HTML')
    await callback_query.answer("Одобрено")


@dp.callback_query(F.data.startswith("reject_circle_"))
async def reject_circle(callback_query: CallbackQuery):
    if callback_query.from_user.id != ADMIN_ID:
        await callback_query.answer("Нет прав", show_alert=True)
        return
    
    circle_id = int(callback_query.data.split("_")[-1])
    
    async with aiosqlite.connect('data/krug_users.db') as db:
        await db.execute("UPDATE author_circles SET status = 0 WHERE id = ?", (circle_id,))
        await db.commit()
    
    await callback_query.message.edit_text(f"<b>❌ Кружок #{circle_id} отклонен</b>", parse_mode='HTML')
    await callback_query.answer("Отклонено")


@dp.callback_query(F.data.startswith("like_circle_"))
async def like_circle(callback_query: CallbackQuery):
    circle_id = int(callback_query.data.split("_")[-1])
    user_id = callback_query.from_user.id
    
    async with aiosqlite.connect('data/krug_users.db') as db:
        cursor = await db.execute("SELECT type FROM circle_likes WHERE circle_id = ? AND user_id = ?", (circle_id, callback_query.from_user.id))
        existing = await cursor.fetchone()
        
        if existing:
            if existing[0] == 1:
                await callback_query.answer("Уже лайкнули", show_alert=True)
                return
            await db.execute("UPDATE circle_likes SET type = 1 WHERE circle_id = ? AND user_id = ?", (circle_id, callback_query.from_user.id))
        else:
            await db.execute("INSERT INTO circle_likes (circle_id, user_id, type) VALUES (?, ?, 1)", (circle_id, callback_query.from_user.id))
        await db.commit()
    
    await callback_query.answer("Лайк поставлен!")


@dp.callback_query(F.data.startswith("dislike_circle_"))
async def dislike_circle(callback_query: CallbackQuery):
    circle_id = int(callback_query.data.split("_")[-1])
    user_id = callback_query.from_user.id
    
    async with aiosqlite.connect('data/krug_users.db') as db:
        cursor = await db.execute("SELECT type FROM circle_likes WHERE circle_id = ? AND user_id = ?", (circle_id, callback_query.from_user.id))
        existing = await cursor.fetchone()
        
        if existing:
            if existing[0] == -1:
                await callback_query.answer("Уже дизлайкнули", show_alert=True)
                return
            await db.execute("UPDATE circle_likes SET type = -1 WHERE circle_id = ? AND user_id = ?", (circle_id, callback_query.from_user.id))
        else:
            await db.execute("INSERT INTO circle_likes (circle_id, user_id, type) VALUES (?, ?, -1)", (circle_id, callback_query.from_user.id))
        await db.commit()
    
    await callback_query.answer("Дизлайк поставлен!")


# Profile editing after approval
@dp.callback_query(F.data == "edit_profile_photo", F.data == "edit_profile_desc", F.data == "edit_circle_price", F.data == "edit_dm_price")
async def edit_profile_field(callback_query: CallbackQuery, state: FSMContext):
    # ... implementation for editing profile fields
    pass


async def main():
    await bot.delete_webhook(drop_pending_updates=True)
    await bot.set_my_commands([BotCommand(command="start", description="Start")])
    await init_db()
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
`;

// Find the position before main() function
const mainIndex = content.indexOf('async function main()');

if (mainIndex === -1) {
    console.log('main() not found');
    process.exit(1);
}

// Find the line before main()
const beforeMain = content.substring(0, mainIndex);
const lastNewline = beforeMain.lastIndexOf('\n\n');

const newContent = content.substring(0, lastNewline) + handlersCode + content.substring(mainIndex);

fs.writeFileSync('C:\\python\\MilkGram\\bots\\krug.py', newContent, 'utf8');
console.log('Done');