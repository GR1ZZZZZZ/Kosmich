const fs = require('fs');

const content = fs.readFileSync('C:\\python\\MilkGram\\bots\\krug.py', 'utf8');

// Fix DM price validation in text handler (second occurrence - for DM price)
const oldDmValidation = `@dp.message(AuthorProfileStates.editing_dm_price, F.text)
async def process_edit_dm_price_text(message: Message, state: FSMContext):
    """Process manual DM price input"""
    user_id = message.from_user.id
    prefs = await get_user_prefs(user_id)
    lang = prefs['language']
    
    # Delete user's message
    try:
        await message.delete()
    except:
        pass
    
    data = await state.get_data()
    editing_msg_id = data.get('editing_message_id')
    
    try:
        price = int(message.text.strip())
        if price < 30 or price > 1000:
            raise ValueError
    except ValueError:`;

const newDmValidation = `@dp.message(AuthorProfileStates.editing_dm_price, F.text)
async def process_edit_dm_price_text(message: Message, state: FSMContext):
    """Process manual DM price input"""
    user_id = message.from_user.id
    prefs = await get_user_prefs(user_id)
    lang = prefs['language']
    
    # Delete user's message
    try:
        await message.delete()
    except:
        pass
    
    data = await state.get_data()
    editing_msg_id = data.get('editing_message_id')
    
    try:
        price = int(message.text.strip())
        if price < 50 or price > 1000:
            raise ValueError
    except ValueError:`;

const newContent = content.replace(oldDmValidation, newDmValidation);

fs.writeFileSync('C:\\python\\MilkGram\\bots\\krug.py', newContent, 'utf8');
console.log('Done');