const fs = require('fs');

const content = fs.readFileSync('C:\\python\\MilkGram\\bots\\krug.py', 'utf8');

const oldText = `@dp.callback_query(F.data.in_(["set_dm_price_30", "set_dm_price_50"]))
async def process_set_dm_price(callback_query: CallbackQuery, state: FSMContext):
    """Process DM price selection"""
    user_id = callback_query.from_user.id
    price = 30 if callback_query.data == "set_dm_price_30" else 50
    
    async with aiosqlite.connect('data/krug_users.db') as db:
        await db.execute("UPDATE users SET dm_price = ? WHERE user_id = ?", (price, user_id))
        await db.commit()
    
    await state.clear()
    await callback_query.answer(f"Цена лички изменена на {price} {EMOJI['coin']}", show_alert=True)
    await author_profile_callback(callback_query)`;

const newText = `@dp.callback_query(F.data.in_(["set_dm_price_50", "set_dm_price_100"]))
async def process_set_dm_price(callback_query: CallbackQuery, state: FSMContext):
    """Process DM price selection"""
    user_id = callback_query.from_user.id
    price = 50 if callback_query.data == "set_dm_price_50" else 100
    
    async with aiosqlite.connect('data/krug_users.db') as db:
        await db.execute("UPDATE users SET dm_price = ? WHERE user_id = ?", (price, user_id))
        await db.commit()
    
    await state.clear()
    await callback_query.answer(f"Цена лички изменена на {price} {EMOJI['coin']}", show_alert=True)
    await author_profile_callback(callback_query)`;

const newContent = content.replace(oldText, newText);

fs.writeFileSync('C:\\python\\MilkGram\\bots\\krug.py', newContent, 'utf8');
console.log('Done');