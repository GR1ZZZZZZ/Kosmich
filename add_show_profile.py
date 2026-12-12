with open('C:\\python\\MilkGram\\bots\\krug.py', 'r', encoding='utf-8') as f:
    content = f.read()

old = '''@dp.callback_query(F.data == "cancel_author_setup")
async def cancel_author_setup(callback_query: CallbackQuery, state: FSMContext):
    """Cancel author profile setup"""
    await state.clear()
    await show_author_profile_screen(callback_query)


@dp.message(AuthorProfileStates.waiting_photo, F.photo)'''

new = '''async def show_author_profile_screen(callback_query: CallbackQuery):
    """Show author profile screen (setup or approved)"""
    prefs = await get_user_prefs(callback_query.from_user.id)
    lang = prefs['language']
    profile = await get_user_profile(callback_query.from_user.id)
    is_approved = profile.get('is_author_approved', 0)
    
    if is_approved == 2:
        await callback_query.answer("Ваша заявка на рассмотрении", show_alert=True)
        return
    
    if is_approved != 1:
        # No profile or rejected - show setup screen
        kb = InlineKeyboardBuilder()
        kb.row(InlineKeyboardButton(text=TEXTS[lang]["btn_agree"], callback_data="start_author_setup", icon_custom_emoji_id="6032693626394382504", style="primary"))
        kb.row(InlineKeyboardButton(text=TEXTS[lang]["btn_back"], callback_data="profile", icon_custom_emoji_id="5258236805890710909"))
        
        text = TEXTS[lang]["author_profile_text"].format(
            emoji_profile=EMOJI["profile"],
            emoji_18=EMOJI["emoji_18"],
            emoji_question=EMOJI["emoji_question"],
            emoji_money=EMOJI["emoji_money"],
            emoji_star=EMOJI["emoji_star"],
            emoji_card=EMOJI["emoji_card"],
            emoji_crypto=EMOJI["emoji_crypto"],
            coin=EMOJI["coin"]
        )
        await callback_query.message.edit_text(text, reply_markup=kb.as_markup(), parse_mode='HTML')
        return
    
    # Profile approved - show full author profile
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text="Изменить фото", callback_data="edit_author_photo"))
    kb.row(InlineKeyboardButton(text="Изменить описание", callback_data="edit_author_desc"))
    kb.row(InlineKeyboardButton(text="Цена кружков", callback_data="edit_author_circles_price"))
    kb.row(InlineKeyboardButton(text="Цена лички", callback_data="edit_author_dm_price"))
    kb.row(InlineKeyboardButton(text=TEXTS[lang]["btn_withdraw"], callback_data="author_withdraw"))
    kb.row(InlineKeyboardButton(text=TEXTS[lang]["btn_back"], callback_data="profile", icon_custom_emoji_id="5258236805890710909"))
    
    clickable_name = get_clickable_name(callback_query.from_user.id, callback_query.from_user.first_name, callback_query.from_user.username)
    total_circles = profile.get('total_circles', 0)
    total_likes = profile.get('total_likes', 0)
    total_dislikes = profile.get('total_dislikes', 0)
    profile_purchases = profile.get('profile_purchases', 0)
    dm_purchases = profile.get('dm_purchases', 0)
    total_earned = profile.get('total_earned', 0)
    balance = profile.get('balance', 0)
    circle_price = profile.get('circle_price', 0)
    dm_price = profile.get('dm_price', 0)
    photo_status = "Есть" if profile.get('profile_photo') else "Нет"
    desc_status = "Есть" if profile.get('profile_desc') else "Нет"
    
    text = (
        f"<b>📊 Твой профиль</b>\\n\\n"
        f"<b>👤 {clickable_name}</b>\\n"
        f"<b>━━━━━━━━━━━━━━━━━━</b>\\n"
        f"<b>🎞 Загружено всего: {total_circles}</b>\\n"
        f"<b>👍 Лайков: {total_likes}  ·  👎 Дизлайков: {total_dislikes}</b>\\n\\n"
        f"<b>📷 Фото: {photo_status}</b>\\n"
        f"<b>ℹ️ Описание: {desc_status}</b>\\n"
        f"<b>💰 Цена кружков: {circle_price} {EMOJI['coin']}</b>\\n"
        f"<b>💰 Цена лички: {dm_price} {EMOJI['coin']}</b>\\n\\n"
        f"<b>👀 Купили профиль: {profile_purchases} раз</b>\\n"
        f"<b>👀 Купили личку: {dm_purchases} раз</b>\\n"
        f"<b>Заработано: {total_earned} {EMOJI['coin']}</b>\\n\\n"
        f"<b>👛 Ваш баланс: {balance} ₽</b>\\n\\n"
        f"<b>👤 Чтобы попадать в «Анкеты», запиши хотя-бы 1 кружок и установи цены</b>"
    )
    
    if profile.get('profile_photo'):
        try:
            await callback_query.message.delete()
            await callback_query.bot.send_photo(callback_query.from_user.id, profile['profile_photo'], caption=text, reply_markup=kb.as_markup(), parse_mode='HTML')
        except:
            await callback_query.message.edit_text(text, reply_markup=kb.as_markup(), parse_mode='HTML', disable_web_page_preview=True)
    else:
        await callback_query.message.edit_text(text, reply_markup=kb.as_markup(), parse_mode='HTML', disable_web_page_preview=True)


@dp.callback_query(F.data == "cancel_author_setup")
async def cancel_author_setup(callback_query: CallbackQuery, state: FSMContext):
    """Cancel author profile setup"""
    await state.clear()
    await show_author_profile_screen(callback_query)


@dp.message(AuthorProfileStates.waiting_photo, F.photo)'''

content = content.replace(old, new)

with open('C:\\python\\MilkGram\\bots\\krug.py', 'w', encoding='utf-8') as f:
    f.write(content)

print('Done')