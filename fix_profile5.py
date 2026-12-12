with open(r'C:\python\MilkGram\bots\krug.py', 'r', encoding='utf-8', newline='') as f:
    content = f.read()

# Replace the show_author_profile_screen text block
old_text = """    # Profile approved - show full author profile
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
        InlineKeyboardButton(text=f"Профиль: {circle_price} {EMOJI['coin']}", callback_data="edit_author_circles_price", icon_custom_emoji_id="6032693626394382504"),
        InlineKeyboardButton(text=f"Личка: {dm_price} {EMOJI['coin']}" if dm_price else "Личка: Не продается", callback_data="edit_author_dm_price", icon_custom_emoji_id="5927118708873892465"),
    )
    kb.row(InlineKeyboardButton(text="Вывод", callback_data="author_withdraw", icon_custom_emoji_id="6032644646587338669"))
    kb.row(InlineKeyboardButton(text=TEXTS[lang]["btn_back"], callback_data="back_to_main", icon_custom_emoji_id="5258236805890710909"))

    gender = profile.get('profile_gender', '')
    gender_emoji = EMOJI["girl"] if gender == "girl" else EMOJI["boy"] if gender == "boy" else ""
    gender_text = "Девушка" if gender == "girl" else "Парень" if gender == "boy" else "Не указано"
    dm_text = f"{dm_price} {EMOJI['coin']}" if dm_price else "Не продается"

    # Use pending data if editing
    display_desc = pending_desc if has_pending_edit else profile.get('profile_desc', '')
    display_desc = display_desc or "нет описания"
    display_photo = pending_photo if has_pending_edit else profile.get('profile_photo', '')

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

    if display_photo:"""

new_text = """    # Profile approved - show full author profile
    kb = InlineKeyboardBuilder()

    if has_pending_edit:
        # Edit mode with save/cancel buttons
        kb.row(
            InlineKeyboardButton(text="💾 Сохранить", callback_data="save_profile_edit", style="success", icon_custom_emoji_id='5774022692642492953'),
            InlineKeyboardButton(text="❌ Отменить", callback_data="cancel_profile_edit", style="danger", icon_custom_emoji_id='5774077015388852135'),
        )
        kb.row(InlineKeyboardButton(text="Изменить фото", callback_data="edit_author_photo", icon_custom_emoji_id="5850309953293653168"))
        kb.row(InlineKeyboardButton(text="Изменить описание", callback_data="edit_author_desc", icon_custom_emoji_id="5850309953293653168"))
    else:
        kb.row(
            InlineKeyboardButton(text="Сохранить", callback_data="save_profile_edit", style="success", icon_custom_emoji_id='5774022692642492953'),
            InlineKeyboardButton(text="Отменить", callback_data="cancel_profile_edit", style="danger", icon_custom_emoji_id='5774077015388852135'),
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
    dm_text = f"{dm_price} {EMOJI['coin']}" if dm_price else "Не продается"

    # Use pending data if editing
    display_desc = pending_desc if has_pending_edit else profile.get('profile_desc', '')
    display_desc = display_desc or "нет описания"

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

    if display_photo:"""

print("Old text length:", len(old_text))
print("New text length:", len(new_text))

if old_text in content:
    content = content.replace(old_text, new_text)
    with open(r'C:\python\MilkGram\bots\krug.py', 'w', encoding='utf-8', newline='') as f:
        f.write(content)
    print("Replacement successful")
else:
    print("Old text NOT found - trying alternative approach")
    # Debug: find where the text actually is
    idx = content.find('# Profile approved - show full author profile')
    print("Found at index:", idx)
    if idx >= 0:
        print("Context:", repr(content[idx:idx+300]))