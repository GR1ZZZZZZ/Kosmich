with open('C:\\python\\MilkGram\\bots\\krug.py', 'r', encoding='utf-8') as f:
    lines = f.readlines()

# Replace lines 2066, 2067, 2068 with conditional display
# Find the exact lines to replace (2066, 2067, 2068)
for i in range(len(lines)):
    if '2066:' in lines[i] or '2067:' in lines[i] or '2068:' in lines[i]:
        # Replace these 3 lines with the conditional version
        lines[i] = '    # Ideal buttons for profile screen with save/cancel - only show when editing\n'
        lines.insert(i+1, '    if has_pending_edit:')
        lines.insert(i+2, '        kb.row(')
        lines.insert(i+2, '            InlineKeyboardButton(text="Сохранить", callback_data="save_profile_edit", style="success", icon_custom_emoji_id=\\'5774022692642492953\\'),')
        lines.insert(i+3, '            InlineKeyboardButton(text="Отменить", callback_data="cancel_profile_edit", style="danger", icon_custom_emoji_id=\\'5774077015388852135\\'),')
        lines.insert(i+4, '        )')
        # Remove the old lines (2066, 2067, 2068) - they are now at positions after insertion
        del lines[i+4:i+7]  # Remove lines 2066, 2067, 2068 (now at positions after insertion)
        break

# Write back
with open('C:\\python\\MilkGram\\bots\\krug.py', 'w', encoding='utf-8') as f:
    f.writelines(lines)

print("Final precise edit applied successfully")