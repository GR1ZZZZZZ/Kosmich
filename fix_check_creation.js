const fs = require('fs');
let content = fs.readFileSync('bots/krug.py', 'utf8');

// Fix process_check_amount - delete user message, edit admin message
const oldProcessAmount = `@dp.message(CheckStates.waiting_for_amount)
async def process_check_amount(message: Message, state: FSMContext):
    """Process check amount input"""
    if message.from_user.id != ADMIN_ID:
        return
    
    try:
        amount = int(message.text.strip())
        if amount < 10 or amount > 10000:
            raise ValueError
    except ValueError:
        await message.answer(
            f"<b>{TEXTS['ru']['check_amount_invalid']}</b>",
            parse_mode='HTML'
        )
        return
    
    await state.update_data(check_amount=amount)
    await state.set_state(CheckStates.waiting_for_max_uses)
    
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text="Отмена", callback_data="close_message", icon_custom_emoji_id="5774077015388852135"))
    
    await message.answer(
        f"<b>{TEXTS['ru']['check_create_max_uses_prompt']}</b>",
        reply_markup=kb.as_markup(),
        parse_mode='HTML'
    )`;

const newProcessAmount = `@dp.message(CheckStates.waiting_for_amount)
async def process_check_amount(message: Message, state: FSMContext):
    """Process check amount input"""
    if message.from_user.id != ADMIN_ID:
        return
    
    try:
        amount = int(message.text.strip())
        if amount < 10 or amount > 10000:
            raise ValueError
    except ValueError:
        await message.answer(
            f"<b>{TEXTS['ru']['check_amount_invalid']}</b>",
            parse_mode='HTML'
        )
        return
    
    await state.update_data(check_amount=amount)
    await state.set_state(CheckStates.waiting_for_max_uses)
    
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text="Отмена", callback_data="close_message"))
    
    data = await state.get_data()
    admin_msg_id = data.get('admin_msg_id')
    if admin_msg_id:
        try:
            await message.bot.edit_message_text(
                chat_id=ADMIN_ID,
                message_id=admin_msg_id,
                text=f"<b>{TEXTS['ru']['check_create_title']}</b>\n\n"
                     f"<b>Введите кол-во активаций (1–100):</b>",
                reply_markup=kb.as_markup(),
                parse_mode='HTML'
            )
        except:
            pass
    
    # Delete user's input message
    try:
        await message.delete()
    except:
        pass`;

content = content.replace(oldProcessAmount, newProcessAmount);

// Fix process_check_max_uses - delete user message, edit admin message
const oldProcessMaxUses = `@dp.message(CheckStates.waiting_for_max_uses)
async def process_check_max_uses(message: Message, state: FSMContext):
    """Process check max uses input and create the check"""
    if message.from_user.id != ADMIN_ID:
        return
    
    try:
        max_uses = int(message.text.strip())
        if max_uses < 1 or max_uses > 100:
            raise ValueError
    except ValueError:
        await message.answer(
            f"<b>{TEXTS['ru']['check_max_uses_invalid']}</b>",
            parse_mode='HTML'
        )
        return
    
    data = await state.get_data()
    amount = data.get('check_amount')
    check_type = data.get('check_type', 'coins')
    admin_message_id = data.get('admin_message_id')
    await state.clear()
    
    if admin_message_id:
        try:
            await message.bot.delete_message(ADMIN_ID, admin_message_id)
        except:
            pass
    
    # Generate unique code
    code = secrets.token_urlsafe(8)[:12]
    
    # 24 hours expiry
    expires_at = (datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(hours=24)).isoformat()
    
    async with aiosqlite.connect(get_db_path()) as db:
        await db.execute(
            """INSERT INTO checks (code, type, amount, max_uses, used_count, expires_at, created_at, created_by)
               VALUES (?, ?, ?, ?, 0, ?, datetime('now'), ?)""",
            (code, check_type, amount, max_uses, expires_at, message.from_user.id)
        )
        await db.commit()
    
    check_link = f"https://t.me/{BOT_USERNAME}?start=check_{code}"
    
    reward_emoji = EMOJI['coin'] if check_type == 'coins' else EMOJI['circle']
    reward_text = f"{amount} {reward_emoji}"
    
    await message.answer(
        f"<b>✅ Чек создан!</b>\n\n"
        f"<b>Тип:</b> {'Монетки' if check_type == 'coins' else 'Просмотры'}\n"
        f"<b>Сумма:</b> {reward_text}\n"
        f"<b>Активаций:</b> {max_uses}\n"
        f"<b>Ссылка:</b> <code>{check_link}</code>\n\n"
        f"Чек действует 24 часа.",
        parse_mode='HTML',
        disable_web_page_preview=True
    )`;

const newProcessMaxUses = `@dp.message(CheckStates.waiting_for_max_uses)
async def process_check_max_uses(message: Message, state: FSMContext):
    """Process check max uses input and create the check"""
    if message.from_user.id != ADMIN_ID:
        return
    
    try:
        max_uses = int(message.text.strip())
        if max_uses < 1 or max_uses > 100:
            raise ValueError
    except ValueError:
        await message.answer(
            f"<b>{TEXTS['ru']['check_max_uses_invalid']}</b>",
            parse_mode='HTML'
        )
        return
    
    data = await state.get_data()
    amount = data.get('check_amount')
    check_type = data.get('check_type', 'coins')
    admin_msg_id = data.get('admin_msg_id')
    await state.clear()
    
    # Generate unique code
    code = secrets.token_urlsafe(8)[:12]
    
    # 24 hours expiry
    expires_at = (datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(hours=24)).isoformat()
    
    async with aiosqlite.connect(get_db_path()) as db:
        await db.execute(
            """INSERT INTO checks (code, type, amount, max_uses, used_count, expires_at, created_at, created_by)
               VALUES (?, ?, ?, ?, 0, ?, datetime('now'), ?)""",
            (code, check_type, amount, max_uses, expires_at, message.from_user.id)
        )
        await db.commit()
    
    check_link = f"https://t.me/{BOT_USERNAME}?start=check_{code}"
    
    reward_emoji = EMOJI['coin'] if check_type == 'coins' else EMOJI['circle']
    reward_text = f"{amount} {reward_emoji}"
    
    # Edit admin message with result
    if admin_msg_id:
        try:
            await message.bot.edit_message_text(
                chat_id=ADMIN_ID,
                message_id=admin_msg_id,
                text=f"<b>✅ Чек создан!</b>\n\n"
                     f"<b>Тип:</b> {'Монетки' if check_type == 'coins' else 'Просмотры'}\n"
                     f"<b>Сумма:</b> {reward_text}\n"
                     f"<b>Активаций:</b> {max_uses}\n"
                     f"<b>Ссылка:</b> <code>{check_link}</code>\n\n"
                     f"Чек действует 24 часа.",
                parse_mode='HTML',
                disable_web_page_preview=True
            )
        except:
            pass
    
    # Delete user's input message
    try:
        await message.delete()
    except:
        pass`;

content = content.replace(oldProcessMaxUses, newProcessMaxUses);

// Also fix the check_type buttons to remove icon_custom_emoji_id
const oldCheckTypeButtons = `kb = InlineKeyboardBuilder()
    kb.row(
        InlineKeyboardButton(text="Монетки", callback_data="check_type_coins", icon_custom_emoji_id="5199552030615558774"),
        InlineKeyboardButton(text="Просмотры", callback_data="check_type_views", icon_custom_emoji_id="5258508428212445001")
    )`;

const newCheckTypeButtons = `kb = InlineKeyboardBuilder()
    kb.row(
        InlineKeyboardButton(text="Монетки", callback_data="check_type_coins"),
        InlineKeyboardButton(text="Просмотры", callback_data="check_type_views")
    )`;

content = content.replace(oldCheckTypeButtons, newCheckTypeButtons);

fs.writeFileSync('bots/krug.py', content, 'utf8')
