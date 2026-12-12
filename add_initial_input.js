const fs = require('fs');

const content = fs.readFileSync('C:\\python\\MilkGram\\bots\\krug.py', 'utf8');

// Add message handlers for initial setup FSM states (waiting_circle_price and waiting_dm_price)
const insertionPoint = `@dp.callback_query(F.data.in_(["dm_price_50", "dm_price_100"]), AuthorProfileStates.waiting_dm_price)
async def process_author_dm_price(callback_query: CallbackQuery, state: FSMContext):
    """Step 5: Receive DM price, submit application"""
    price = 50 if callback_query.data == "dm_price_50" else 100
    await state.update_data(dm_price=price)
    await submit_author_application(callback_query, state)`;

const newHandlers = `@dp.callback_query(F.data.in_(["dm_price_50", "dm_price_100"]), AuthorProfileStates.waiting_dm_price)
async def process_author_dm_price(callback_query: CallbackQuery, state: FSMContext):
    """Step 5: Receive DM price, submit application"""
    price = 50 if callback_query.data == "dm_price_50" else 100
    await state.update_data(dm_price=price)
    await submit_author_application(callback_query, state)


@dp.message(AuthorProfileStates.waiting_circle_price, F.text)
async def process_author_circle_price_text(message: Message, state: FSMContext):
    """Manual circle price input during initial setup"""
    user_id = message.from_user.id
    prefs = await get_user_prefs(user_id)
    lang = prefs['language']
    
    # Delete user's message
    try:
        await message.delete()
    except:
        pass
    
    try:
        price = int(message.text.strip())
        if price < 30 or price > 1000:
            raise ValueError
    except ValueError:
        # Invalid input - send error message
        await message.answer(
            f"<b>Неверный ввод</b>\n\n<b>Цена должна быть от 30 до 1000</b>\n\n<b>Попробуйте еще раз</b>",
            parse_mode='HTML'
        )
        return
    
    # Valid price - continue
    await state.update_data(circle_price=price)
    await state.set_state(AuthorProfileStates.waiting_dm_price)
    
    prefs = await get_user_prefs(user_id)
    lang = prefs['language']
    
    kb = InlineKeyboardBuilder()
    kb.row(
        InlineKeyboardButton(text=TEXTS[lang]["price_50"], callback_data="dm_price_50"),
        InlineKeyboardButton(text=TEXTS[lang]["price_100"], callback_data="dm_price_100"),
    )
    kb.row(InlineKeyboardButton(text=TEXTS[lang]["btn_close"], callback_data="cancel_author_setup"))
    
    text = TEXTS[lang]["author_dm_prompt"]
    await message.answer(f"<b>{text}</b>", reply_markup=kb.as_markup(), parse_mode='HTML')


@dp.message(AuthorProfileStates.waiting_dm_price, F.text)
async def process_author_dm_price_text(message: Message, state: FSMContext):
    """Manual DM price input during initial setup"""
    user_id = message.from_user.id
    prefs = await get_user_prefs(user_id)
    lang = prefs['language']
    
    # Delete user's message
    try:
        await message.delete()
    except:
        pass
    
    try:
        price = int(message.text.strip())
        if price < 50 or price > 1000:
            raise ValueError
    except ValueError:
        # Invalid input - send error message
        await message.answer(
            f"<b>Неверный ввод</b>\n\n<b>Цена должна быть от 50 до 1000</b>\n\n<b>Попробуйте еще раз</b>",
            parse_mode='HTML'
        )
        return
    
    # Valid price - submit application
    await state.update_data(dm_price=price)
    await submit_author_application(message, state)`;

const newContent = content.replace(insertionPoint, newHandlers);

fs.writeFileSync('C:\\python\\MilkGram\\bots\\krug.py', newContent, 'utf8');
console.log('Done');