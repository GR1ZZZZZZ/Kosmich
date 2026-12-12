const fs = require('fs');

const content = fs.readFileSync('C:\\python\\MilkGram\\bots\\krug.py', 'utf8');

const oldCode = `@dp.callback_query(F.data == "check_subscription")
async def check_subscription_callback(callback_query: CallbackQuery):
    prefs = await get_user_prefs(callback_query.from_user.id)
    lang = prefs['language']
    
    try:
        member = await bot.get_chat_member(REQUIRED_CHANNEL_ID, callback_query.from_user.id)
        if member.status in ['left', 'kicked']:
            await callback_query.answer(TEXTS[lang]["sub_not_done"], show_alert=True)
            return
    except Exception:
        await callback_query.answer("Ошибка проверки подписки", show_alert=True)
        return
    
    await callback_query.answer("Подписка подтверждена!", show_alert=True)
    
    prefs = await get_user_prefs(callback_query.from_user.id)
    feed_emoji, feed_label = get_feed_label(prefs['feed_type'], lang)
    
    keyboard = InlineKeyboardBuilder()
    keyboard.add(InlineKeyboardButton(text=TEXTS[lang]["btn_watch"], callback_data="view_circles", icon_custom_emoji_id="5850346984501680054"))
    keyboard.row(
        InlineKeyboardButton(text=TEXTS[lang]["btn_profiles"], callback_data="view_profiles", icon_custom_emoji_id="5942826671290715541"),
        InlineKeyboardButton(text=TEXTS[lang]["btn_pro"], callback_data="pro_circles", icon_custom_emoji_id="6030506650522096180")
    )
    keyboard.row(
        InlineKeyboardButton(text=TEXTS[lang]["btn_shop"], callback_data="shop", icon_custom_emoji_id="5258165702707125574"),
        InlineKeyboardButton(text=TEXTS[lang]["btn_profile"], callback_data="profile", icon_custom_emoji_id="6032693626394382504")
    )
    keyboard.row(InlineKeyboardButton(text=TEXTS[lang]["btn_more"], callback_data="more", icon_custom_emoji_id="5258096772776991776"))

    text = f"<b>{TEXTS[lang]['main_title']}</b>\n\n{EMOJI['balance']} <b>{TEXTS[lang]['balance']}: {await get_user_balance(callback_query.from_user.id)} {EMOJI['coin']}</b>\n{EMOJI['setting']} <b>{TEXTS[lang]['feed_label']}: {feed_emoji} {feed_label}</b>\n\n<b>{TEXTS[lang]['buttons_bottom']}</b>"
    
    await callback_query.message.edit_text(text, reply_markup=keyboard.as_markup(), parse_mode='HTML')`;

const newCode = `@dp.callback_query(F.data == "check_subscription")
async def check_subscription_callback(callback_query: CallbackQuery):
    user_id = callback_query.from_user.id
    prefs = await get_user_prefs(user_id)
    lang = prefs['language']
    
    try:
        member = await bot.get_chat_member(REQUIRED_CHANNEL_ID, user_id)
        if member.status in ['left', 'kicked']:
            await callback_query.answer(TEXTS[lang]["sub_not_done"], show_alert=True)
            return
    except Exception:
        await callback_query.answer("Ошибка проверки подписки", show_alert=True)
        return
    
    # Move pending_referrer to referred_by if exists
    async with aiosqlite.connect('data/krug_users.db') as db:
        cursor = await db.execute("SELECT pending_referrer FROM users WHERE user_id = ?", (user_id,))
        result = await cursor.fetchone()
        if result and result[0] and result[0] != 0:
            await db.execute(
                "UPDATE users SET referred_by = ?, pending_referrer = 0 WHERE user_id = ?",
                (result[0], user_id))
            await db.commit()
            # Increment invited_count for referrer
            await db.execute("UPDATE users SET invited_count = invited_count + 1 WHERE user_id = ?", (result[0],))
            await db.commit()
    
    await callback_query.answer("Подписка подтверждена!", show_alert=True)
    
    prefs = await get_user_prefs(user_id)
    feed_emoji, feed_label = get_feed_label(prefs['feed_type'], lang)
    
    keyboard = InlineKeyboardBuilder()
    keyboard.add(InlineKeyboardButton(text=TEXTS[lang]["btn_watch"], callback_data="view_circles", icon_custom_emoji_id="5850346984501680054"))
    keyboard.row(
        InlineKeyboardButton(text=TEXTS[lang]["btn_profiles"], callback_data="view_profiles", icon_custom_emoji_id="5942826671290715541"),
        InlineKeyboardButton(text=TEXTS[lang]["btn_pro"], callback_data="pro_circles", icon_custom_emoji_id="6030506650522096180")
    )
    keyboard.row(
        InlineKeyboardButton(text=TEXTS[lang]["btn_shop"], callback_data="shop", icon_custom_emoji_id="5258165702707125574"),
        InlineKeyboardButton(text=TEXTS[lang]["btn_profile"], callback_data="profile", icon_custom_emoji_id="6032693626394382504")
    )
    keyboard.row(InlineKeyboardButton(text=TEXTS[lang]["btn_more"], callback_data="more", icon_custom_emoji_id="5258096772776991776"))

    text = f"<b>{TEXTS[lang]['main_title']}</b>\n\n{EMOJI['balance']} <b>{TEXTS[lang]['balance']}: {await get_user_balance(user_id)} {EMOJI['coin']}</b>\n{EMOJI['setting']} <b>{TEXTS[lang]['feed_label']}: {feed_emoji} {feed_label}</b>\n\n<b>{TEXTS[lang]['buttons_bottom']}</b>"
    
    await callback_query.message.edit_text(text, reply_markup=keyboard.as_markup(), parse_mode='HTML')`;

const newContent = content.replace(oldCode, newCode);

fs.writeFileSync('C:\\python\\MilkGram\\bots\\krug.py', newContent, 'utf8');
console.log('Done');