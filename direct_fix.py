with open('C:\\python\\MilkGram\\bots\\krug.py', 'r', encoding='utf-8') as f:
    lines = f.readlines()

# Find the exact lines to replace (2066-2068)
lines_to_replace = []
for i in range(len(lines)):
    if 2065 < i < 2069:  # Lines 2066, 2067, 2068 (0-indexed)
        lines_to_replace.append(i)
        if len(lines_to_replace) == 3:  # We need 3 lines (2066, 2067, 2068)
            break

if len(lines_to_replace) == 3:
    # Replace with conditional
    lines[lines_to_replace[0]] = '    # Ideal buttons for profile screen with save/cancel - only show when editing\n'
    lines[lines_to_replace[1]] = '    if has_pending_edit:\n'
    lines[lines_to_replace[2]] = '        kb.row(\n'
    lines.insert(lines_to_replace[0] + 3, '            InlineKeyboardButton(text="Сохранить", callback_data="save_profile_edit", style="success", icon_custom_emoji_id=\\'5774022692642492953\\'),')
    lines.insert(lines_to_replace[0] + 4, '            InlineKeyboardButton(text="Отменить", callback_data="cancel_profile_edit", style="danger", icon_custom_emoji_id=\\'5774077015388852135\\'),')
    lines.insert(lines_to_replace[0] + 5, '        )\n')
    
    # Remove the old lines (2066-2068)
    del lines[lines_to_replace[0]:lines_to_replace[2]+1]
    
    # Write back
    with open('C:\\python\\MilkGram\\bots\\krug.py', 'w', encoding='utf-8') as f:
        f.writelines(lines)
        
    print("Direct fix applied successfully")