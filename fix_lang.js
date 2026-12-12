const fs = require('fs');

const content = fs.readFileSync('C:\\python\\MilkGram\\bots\\krug.py', 'utf8');

const oldCode = `@dp.callback_query(F.data.in_(["lang_ru", "lang_en"]))
async def language_select_callback(callback_query: CallbackQuery):
    new_lang = 'ru' if callback_query.data == "lang_ru" else 'en'
    await set_user_pref(callback_query.from_user.id, "language", new_lang)
    await set_user_pref(callback_query.from_user.id, "is_new", 0)
    await callback_query.answer(TEXTS[new_lang]["lang_ru"] if new_lang == 'ru' else TEXTS[new_lang]["lang_en"])
    
    prefs = await get_user_prefs(callback_query.from_user.id)
    feed_emoji, feed_label = get_feed_label(prefs['feed_type'], new_lang)
    
    keyboard = InlineKeyboardBuilder()
    keyboard.add(InlineKeyboardButton(text=TEXTS[new_lang]["btn_watch"], callback_data="view_circles", icon_custom_emoji_id="5850346984501680054"))
    keyboard.row(
        InlineKeyboardButton(text=TEXTS[new_lang]["btn_profiles"], callback_data="view_profiles", icon_custom_emoji_id="5942826671290715541"),
        InlineKeyboardButton(text=TEXTS[new_lang]["btn_pro"], callback_data="pro_circles", icon_custom_emoji_id="6030506650522096180")
    )
    keyboard.row(
        InlineKeyboardButton(text=TEXTS[new_lang]["btn_shop"], callback_data="shop", icon_custom_emoji_id="5258165702707125574"),
        InlineKeyboardButton(text=TEXTS[new_lang]["btn_profile"], callback_data="profile", icon_custom_emoji_id="6032693626394382504")
    )
    keyboard.row(InlineKeyboardButton(text=TEXTS[new_lang]["btn_more"], callback_data="more", icon_custom_emoji_id="5258096772776991776"))

    text = f"<b>{TEXTS[new_lang]['main_title']}</b>\n\n{EMOJI['balance']} <b>{TEXTS[new_lang]['balance']}: {await get_user_balance(callback_query.from_user.id)} {EMOJI['coin']}</b>\n{EMOJI['setting']} <b>{TEXTS[new_lang]['feed_label']}: {feed_emoji} {feed_label}</b>\n\n<b>{TEXTS[new_lang]['buttons_bottom']}</b>"
    
    await callback_query.message.edit_text(text, reply_markup=keyboard.as_markup(), parse_mode='HTML')`;

const newCode = `@dp.callback_query(F.data.in_(["lang_ru", "lang_en"]))
async def language_select_callback(callback_query: CallbackQuery):
    new_lang = 'ru' if callback_query.data == "lang_ru" else 'en'
    user_id = callback_query.from_user.id
    
    # Move pending_referrer to referred_by if exists
    async with aiosqlite.connect('data/krug_users.db') as db:
        cursor = await db.execute("SELECT pending_referrer FROM users WHERE user_id = ?", (user_id,))
        result = await cursor.fetchone()
        if result and result[0] and result[0] != 0:
            await db.execute(
                "UPDATE users SET referred_by = ?, pending_referrer = 0 WHERE user_id = ?",
                (result[0], user_id))
            await db.commit()
    
    await set_user_pref(user_id, "language", new_lang)
    await set_user_pref(user_id, "is_new", 0)
    await callback_query.answer(TEXTS[new_lang]["lang_ru"] if new_lang == 'ru' else TEXTS[new_lang]["lang_en"])
    
    # Check subscription after language selection
    try:
        member = await bot.get_chat_member(REQUIRED_CHANNEL_ID, user_id)
        if member.status in ['left', 'kicked']:
            await show_subscribe_prompt(callback_query.message, new_lang)
            return
    except Exception:
        pass
    
    prefs = await get_user_prefs(user_id)
    feed_emoji, feed_label = get_feed_label(prefs['feed_type'], new_lang)
    
    keyboard = InlineKeyboardBuilder()
    keyboard.add(InlineKeyboardButton(text=TEXTS[new_lang]["btn_watch"], callback_data="view_circles", icon_custom_emoji_id="5850346984501680054"))
    keyboard.row(
        InlineKeyboardButton(text=TEXTS[new_lang]["btn_profiles"], callback_data="view_profiles", icon_custom_emoji_id="5942826671290715541"),
        InlineKeyboardButton(text=TEXTS[new_lang]["btn_pro"], callback_data="pro_circles", icon_custom_emoji_id="6030506650522096180")
    )
    keyboard.row(
        InlineKeyboardButton(text=TEXTS[new_lang]["btn_shop"], callback_data="shop", icon_custom_emoji_id="5258165702707125574"),
        InlineKeyboardButton(text=TEXTS[new_lang]["btn_profile"], callback_data="profile", icon_custom_emoji_id="6032693626394382504")
    )
    keyboard.row(InlineKeyboardButton(text=TEXTS[new_lang]["btn_more"], callback_data="more", icon_custom_emoji_id="5258096772776991776"))

    text = f"<b>{TEXTS[new_lang]['main_title']}</b>\n\n{EMOJI['balance']} <b>{TEXTS[new_lang]['balance']}: {await get_user_balance(user_id)} {EMOJI['coin']}</b>\n{EMOJI['setting']} <b>{TEXTS[new_lang]['feed_label']}: {feed_emoji} {feed_label}</b>\n\n<b>{TEXTS[new_lang]['buttons_bottom']}</b>"
    
    await callback_query.message.edit_text(text, reply_markup=keyboard.as_markup(), parse_mode='HTML')`;

const newContent = content.replace(oldCode, newCode);

fs.writeFileSync('C:\\python\\MilkGram\\bots\\krug.py', newContent, 'utf8');
console.log('Done');