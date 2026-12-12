const fs = require('fs');

const content = fs.readFileSync('C:\\python\\MilkGram\\bots\\krug.py', 'utf8');

const oldCode = `@dp.callback_query(F.data == "invite_where")
async def invite_where_callback(callback_query: CallbackQuery):
    prefs = await get_user_prefs(callback_query.from_user.id)
    lang = prefs['language']
    
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text=TEXTS[lang]["invite_btn_story"], style="primary", copy_text=CopyTextButton(text=TEXTS[lang]["invite_story_text"].format(user_id=callback_query.from_user.id)), icon_custom_emoji_id="5841719945687208823"))
    kb.row(InlineKeyboardButton(text=TEXTS[lang]["invite_btn_friend"], copy_text=CopyTextButton(text=TEXTS[lang]["invite_friend_text"].format(user_id=callback_query.from_user.id)), icon_custom_emoji_id="5841719945687208823"))
    kb.row(InlineKeyboardButton(text=TEXTS[lang]["btn_back"], callback_data="invite_friend", icon_custom_emoji_id="5258236805890710909"))
    
    text = f"<b>{TEXTS[lang]['invite_where_title']}</b>\n\n<b>{TEXTS[lang]['invite_where_text']}</b>"
    await callback_query.message.edit_text(text, reply_markup=kb.as_markup(), parse_mode='HTML')`;

const newCode = `@dp.callback_query(F.data == "invite_where")
async def invite_where_callback(callback_query: CallbackQuery):
    prefs = await get_user_prefs(callback_query.from_user.id)
    lang = prefs['language']
    
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text=TEXTS[lang]["invite_btn_story"], style="primary", copy_text=CopyTextButton(text=TEXTS[lang]["invite_story_text"].format(user_id=callback_query.from_user.id))))
    kb.row(InlineKeyboardButton(text=TEXTS[lang]["invite_btn_friend"], copy_text=CopyTextButton(text=TEXTS[lang]["invite_friend_text"].format(user_id=callback_query.from_user.id))))
    kb.row(InlineKeyboardButton(text=TEXTS[lang]["btn_back"], callback_data="invite_friend", icon_custom_emoji_id="5258236805890710909"))
    
    text = f"<b>{TEXTS[lang]['invite_where_title']}</b>\n\n<b>{TEXTS[lang]['invite_where_text']}</b>"
    await callback_query.message.edit_text(text, reply_markup=kb.as_markup(), parse_mode='HTML')`;

const newContent = content.replace(oldCode, newCode);

fs.writeFileSync('C:\\python\\MilkGram\\bots\\krug.py', newContent, 'utf8');
console.log('Done');