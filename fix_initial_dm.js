const fs = require('fs');

const content = fs.readFileSync('C:\\python\\MilkGram\\bots\\krug.py', 'utf8');

// Fix initial DM price buttons in FSM flow
const oldDmButtons = `@dp.callback_query(F.data == "sell_dm_yes", AuthorProfileStates.waiting_dm_price)
async def process_author_yes_dm(callback_query: CallbackQuery, state: FSMContext):
    """User chose to sell DM - ask for DM price"""
    prefs = await get_user_prefs(callback_query.from_user.id)
    lang = prefs['language']
    
    kb = InlineKeyboardBuilder()
    kb.row(
        InlineKeyboardButton(text=TEXTS[lang]["price_30"], callback_data="dm_price_30"),
        InlineKeyboardButton(text=TEXTS[lang]["price_50"], callback_data="dm_price_50"),
    )
    kb.row(InlineKeyboardButton(text=TEXTS[lang]["btn_close"], callback_data="cancel_author_setup"))
    
    text = TEXTS[lang]["author_dm_price_prompt"]
    await callback_query.message.edit_text(f"<b>{text}</b>", reply_markup=kb.as_markup(), parse_mode='HTML')
    await callback_query.answer()`;

const newDmButtons = `@dp.callback_query(F.data == "sell_dm_yes", AuthorProfileStates.waiting_dm_price)
async def process_author_yes_dm(callback_query: CallbackQuery, state: FSMContext):
    """User chose to sell DM - ask for DM price"""
    prefs = await get_user_prefs(callback_query.from_user.id)
    lang = prefs['language']
    
    kb = InlineKeyboardBuilder()
    kb.row(
        InlineKeyboardButton(text=TEXTS[lang]["price_50"], callback_data="dm_price_50"),
        InlineKeyboardButton(text=TEXTS[lang]["price_100"], callback_data="dm_price_100"),
    )
    kb.row(InlineKeyboardButton(text=TEXTS[lang]["btn_close"], callback_data="cancel_author_setup"))
    
    text = TEXTS[lang]["author_dm_price_prompt"]
    await callback_query.message.edit_text(f"<b>{text}</b>", reply_markup=kb.as_markup(), parse_mode='HTML')
    await callback_query.answer()`;

let newContent = content.replace(oldDmButtons, newDmButtons);

// Fix the handler for initial DM price
const oldHandler = `@dp.callback_query(F.data.in_(["dm_price_30", "dm_price_50"]), AuthorProfileStates.waiting_dm_price)
async def process_author_dm_price(callback_query: CallbackQuery, state: FSMContext):
    """Step 5: Receive DM price, submit application"""
    price = 30 if callback_query.data == "dm_price_30" else 50
    await state.update_data(dm_price=price)
    await submit_author_application(callback_query, state)`;

const newHandler = `@dp.callback_query(F.data.in_(["dm_price_50", "dm_price_100"]), AuthorProfileStates.waiting_dm_price)
async def process_author_dm_price(callback_query: CallbackQuery, state: FSMContext):
    """Step 5: Receive DM price, submit application"""
    price = 50 if callback_query.data == "dm_price_50" else 100
    await state.update_data(dm_price=price)
    await submit_author_application(callback_query, state)`;

newContent = newContent.replace(oldHandler, newHandler);

fs.writeFileSync('C:\\python\\MilkGram\\bots\\krug.py', newContent, 'utf8');
console.log('Done');