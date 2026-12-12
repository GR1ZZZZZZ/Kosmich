with open('C:\\python\\MilkGram\\bots\\krug.py', 'r', encoding='utf-8') as f:
    lines = f.readlines()

# Replace lines 2066, 2067, 2068 with conditional display
# Line 2066:         InlineKeyboardButton(text="Сохранить", callback_data="save_profile_edit", style="success", icon_custom_emoji_id='5774022692642492953'),
# Line 2067:         InlineKeyboardButton(text="Отменить", callback_data="cancel_profile_edit", style="danger", icon_custom_emoji_id='5774077015388852135'),
# Line 2068:     )

# Replace with:
# Line 2066:     # Ideal buttons for profile screen with save/cancel - only show when editing
# Line 2067:     if has_pending_edit:
# Line 2067:         kb.row(
# Line 2068:                    InlineKeyboardButton(text="Сохранить", callback_data="save_profile_edit", style="success", icon_custom_emoji_id=\\'5774022692642492953\\'),)
# Line 2069:                    InlineKeyboardButton(text="Отменить", callback_data="cancel_profile_edit", style="danger", icon_custom_emoji_id=\\'5774077015388852135\\'),
# Line 2070:                )
# Line 2071:     kb.row(InlineKeyboardButton(text="Изменить фото", callback_data="edit_author_photo", icon_custom_emoji_id="5850309953293653168"))

# Actually, let's just replace the 3 lines (2066-2068) with the conditional version
lines[2065] = '    # Ideal buttons for profile screen with save/cancel - only show when editing\n'
lines.insert(2066, '    if has_pending_edit:')
lines.insert(2067, '        kb.row(')
lines.insert(2068, '            InlineKeyboardButton(text="Сохранить", callback_data="save_profile_edit", style="success", icon_custom_emoji_id=\\'5774022692642492953\\'),')
lines.insert(2069, '            InlineKeyboardButton(text="Отменить", callback_data="cancel_profile_edit", style="danger", icon_custom_emoji_id=\\'5774077015388852135\\'),')
lines.insert(2070, '        )')
# Remove the old lines (2066, 2067, 2068) - they are now at positions 2069, 2070, 2070 after insertion
del lines[2069:2071]

# Write back
with open('C:\\python\\MilkGram\\bots\\krug.py', 'w', encoding='utf-8') as f:
    f.writelines(lines)

print("Direct line edit applied successfully")