with open(r'C:\python\MilkGram\bots\krug.py', 'r', encoding='utf-8') as f:
    content = f.read()

old_text = '''    clickable_name = get_clickable_name(callback_query.from_user.id, callback_query.from_user.first_name, callback_query.from_user.username)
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
    gender = profile.get('profile_gender', '')
    gender_emoji = EMOJI["girl"] if gender == "girl" else EMOJI["boy"] if gender == "boy" else ""
    gender_text = "Девушка" if gender == "girl" else "Парень" if gender == "boy" else "Не указано"
    dm_text = f"{dm_price} ✦" if dm_price else "Не продается"

    # Check for pending profile edits
    has_pending_edit = profile.get('profile_edit_status') == 1
    pending_photo = profile.get('pending_profile_photo', '') if has_pending_edit else ''
    pending_desc = profile.get('pending_profile_desc', '') if has_pending_edit else ''

    # Profile approved - show full author profile
    kb = InlineKeyboardBuilder()

    if has_pending_edit:
        # Edit mode with save/cancel buttons
        kb.row(
            InlineKeyboardButton(text="💾 Сохранить", callback_data="save_profile_edit", style="success"),
            InlineKeyboardButton(text="❌ Отменить", callback_data="cancel_profile_edit", style="danger"),
        )
        kb.row(InlineKeyboardButton(text="Изменить фото", callback_data="edit_author_photo", icon_custom_emoji_id="5850309953293653168"))
        kb.row(InlineKeyboardButton(text="Изменить описание", callback_data="edit_author_desc", icon_custom_emoji_id="5850309953293653168"))
    
    kb.row(
        InlineKeyboardButton(text=f"Профиль: {circle_price} ✦", callback_data="edit_author_circles_price", icon_custom_emoji_id="6032693626394382504"),
        InlineKeyboardButton(text=f"Личка: {dm_price} ✦" if dm_price else "Личка: Не продается", callback_data="edit_author_dm_price", icon_custom_emoji_id="5927118708873892465"),
    )
    kb.row(InlineKeyboardButton(text="Вывод", callback_data="author_withdraw", icon_custom_emoji_id="6032644646587338669"))
    kb.row(InlineKeyboardButton(text=TEXTS[lang]["btn_back"], callback_data="back_to_main", icon_custom_emoji_id="5258236805890710909"))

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
    gender = profile.get('profile_gender', '')
    gender_emoji = EMOJI["girl"] if gender == "girl" else EMOJI["boy"] if gender == "boy" else ""
    gender_text = "Девушка" if gender == "girl" else "Парень" if gender == "boy" else "Не указано"
    dm_text = f"{dm_price} ✦" if dm_price else "Не продается"

    # Check for pending profile edits
    has_pending_edit = profile.get('profile_edit_status') == 1
    pending_photo = profile.get('pending_profile_photo', '') if has_pending_edit else ''
    pending_desc = profile.get('pending_profile_desc', '') if has_pending_edit else ''

    # Profile approved - show full author profile
    kb = InlineKeyboardBuilder()

    if has_pending_edit:
        # Edit mode with save/cancel buttons
        kb.row(
            InlineKeyboardButton(text="💾 Сохранить", callback_data="save_profile_edit", style="success"),
            InlineKeyboardButton(text="❌ Отменить", callback_data="cancel_profile_edit", style="danger"),
        )
        kb.row(InlineKeyboardButton(text="Изменить фото", callback_data="edit_author_photo", icon_custom_emoji_id="5850309953293653168"))
        kb.row(InlineKeyboardButton(text="Изменить описание", callback_data="edit_author_desc", icon_custom_emoji_id="5850309953293653168"))
    
    kb.row(
        InlineKeyboardButton(text=f"Профиль: {circle_price} ✦", callback_data="edit_author_circles_price", icon_custom_emoji_id="6032693626394382504"),
        InlineKeyboardButton(text=f"Личка: {dm_price} ✦" if dm_price else "Личка: Не продается", callback_data="edit_author_dm_price", icon_custom_emoji_id="5927118708873892465"),
    )
    kb.row(InlineKeyboardButton(text="Вывод", callback_data="author_withdraw", icon_custom_emoji_id="6032644646587338669"))
    kb.row(InlineKeyboardButton(text=TEXTS[lang]["btn_back"], callback_data="back_to_main", icon_custom_emoji_id="5258236805890710909"))

    text = (
        f"<b>📊 Твой профиль</b>\n\n"
        f"<b>👤 {clickable_name}</b>\n"
        f"<b>━━━━━━━━━━━━━━━━━━</b>\n"
        f"<b>🎞 Загружено всего: {total_circles}</b>\n"
        f"<b>👍 Лайков: {total_likes}  ·  👎 Дизлайков: {total_dislikes}</b>\n\n"
        f"<b>📷 Фото: {photo_status}</b>\n"
        f"<b>ℹ️ Описание: {desc_status}</b>\n"
        f"<b>💰 Цена кружков: {circle_price} {EMOJI['coin']}</b>\n"
        f"<b>💰 Цена лички: {dm_price} {EMOJI['coin']}</b>\n\n"
        f"<b>👀 Купили профиль: {profile_purchases} раз</b>\n"
        f"<b>👀 Купили личку: {dm_purchases} раз</b>\n\n"
        f"<b>Заработано: {total_earned} {EMOJI['coin']}</b>\n\n"
        f"<b>👛 Ваш баланс: {balance} ₽</b>\n\n"
        f"<b>👤 Чтобы попадать в «Анкеты», запиши хотя-бы 1 кружок и установи цены</b>"
    )'''

new_text = '''    clickable_name = get_clickable_name(callback_query.from_user.id, callback_query.from_user.first_name, callback_query.from_user.username)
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
    gender = profile.get('profile_gender', '')
    gender_emoji = EMOJI["girl"] if gender == "girl" else EMOJI["boy"] if gender == "boy" else ""
    gender_text = "Девушка" if gender == "girl" else "Парень" if gender == "boy" else "Не указано"
    dm_text = f"{dm_price} ✦" if dm_price else "Не продается"

    # Check for pending profile edits
    has_pending_edit = profile.get('profile_edit_status') == 1
    pending_photo = profile.get('pending_profile_photo', '') if has_pending_edit else ''
    pending_desc = profile.get('pending_profile_desc', '') if has_pending_edit else ''

    # Profile approved - show full author profile
    kb = InlineKeyboardBuilder()

    if has_pending_edit:
        # Edit mode with save/cancel buttons
        kb.row(
            InlineKeyboardButton(text="💾 Сохранить", callback_data="save_profile_edit", style="success"),
            InlineKeyboardButton(text="❌ Отменить", callback_data="cancel_profile_edit", style="danger"),
        )
        kb.row(InlineKeyboardButton(text="Изменить фото", callback_data="edit_author_photo", icon_custom_emoji_id="5850309953293653168"))
        kb.row(InlineKeyboardButton(text="Изменить описание", callback_data="edit_author_desc", icon_custom_emoji_id="5850309953293653168"))
    
    kb.row(
        InlineKeyboardButton(text=f"Профиль: {circle_price} ✦", callback_data="edit_author_circles_price", icon_custom_emoji_id="6032693626394382504"),
        InlineKeyboardButton(text=f"Личка: {dm_price} ✦" if dm_price else "Личка: Не продается", callback_data="edit_author_dm_price", icon_custom_emoji_id="5927118708873892465"),
    )
    kb.row(InlineKeyboardButton(text="Вывод", callback_data="author_withdraw", icon_custom_emoji_id="6032644646587338669"))
    kb.row(InlineKeyboardButton(text=TEXTS[lang]["btn_back"], callback_data="back_to_main", icon_custom_emoji_id="5258236805890710909"))

    gender = profile.get('profile_gender', '')
    gender_emoji = EMOJI["girl"] if gender == "girl" else EMOJI["boy"] if gender == "boy" else ""
    gender_text = "Девушка" if gender == "girl" else "Парень" if gender == "boy" else "Не указано"
    dm_text = f"{dm_price} ✦" if dm_price else "Не продается"

    # Use pending data if editing
    display_photo = pending_photo if has_pending_edit else profile.get('profile_photo', '')
    display_desc = pending_desc if has_pending_edit else profile.get('profile_desc', '')
    display_desc = display_desc or "нет описания"
    dm_text = f"{dm_price} ✦" if dm_price else "Не продается"

    if has_pending_edit:
        text = (
            f"<b>{gender_emoji} {gender_text}</b>\n\n"
            f"<b>{EMOJI['girl_emoji']} {display_desc}</b>\n\n"
            f"<b>{EMOJI['rating']} Оценка: {EMOJI['like']} {total_likes} · {EMOJI['dislike']} {total_dislikes}</b>\n"
            f"<b>{EMOJI['circle']} Кружочков у автора: {total_circles}</b>\n\n"
            f"<b>{EMOJI['profile']} Профиль: {circle_price} {EMOJI['coin']}</b>\n"
            f"<b>{EMOJI['dm_label']} Личка: {dm_text}</b>\n\n"
            f"<b>{EMOJI['purchases']} Купили: {profile_purchases} раз</b>\n\n"
            f"<i>После сохранения отправится заявка админу. Измени фото и описание сразу перед отправкой.</i>"
        )
    else:
        text = (
            f"<b>{gender_emoji} {gender_text}</b>\n\n"
            f"<b>{EMOJI['girl_emoji']} {profile.get('profile_desc', '') or 'нет описания'}</b>\n\n"
            f"<b>{EMOJI['rating']} Оценка: {EMOJI['like']} {total_likes} · {EMOJI['dislike']} {total_dislikes}</b>\n"
            f"<b>{EMOJI['circle']} Кружочков у автора: {total_circles}</b>\n\n"
            f"<b>{EMOJI['profile']} Профиль: {circle_price} {EMOJI['coin']}</b>\n"
            f"<b>{EMOJI['dm_label']} Личка: {dm_text}</b>\n\n"
            f"<b>{EMOJI['purchases']} Купили: {profile_purchases} раз</b>"
        )
'''

content = content.replace(old_text, new_text)

with open(r'C:\python\MilkGram\bots\krug.py', 'w', encoding='utf-8') as f:
    f.write(content)

print('Done')