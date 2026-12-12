with open('C:\\python\\MilkGram\\bots\\krug.py', 'r', encoding='utf-8') as f:
    lines = f.readlines()

# Find lines 2066, 2067, 2068 (the button definition)
lines_to_replace = []
for i in range(len(lines)):
    if '2066:' in lines[i] or '2067:' in lines[i] or '2068:' in lines[i]:
        lines_to_replace.append(i)
        if len(lines_to_replace) >= 3:
            break

if len(lines_to_replace) >= 3:
    # Replace the 3 lines with conditional logic
    lines[lines_to_replace[0]] = '    # Ideal buttons for profile screen with save/cancel - only show when editing\n'
    lines.insert(lines_to_replace[0] + 1, '    if has_pending_edit:')
    lines.insert(lines_to_replace[0] + 2, '        kb.row(')
    lines.insert(lines_to_replace[0] + 2, '                InlineKeyboardButton(text="Сохранить", callback_data="save_profile_edit", style="success", icon_custom_emoji_id=\\'5774022692642492953\\'),')
    lines.insert(lines_to_replace[0] + 4, '                InlineKeyboardButton(text="Отменить", callback_data="cancel_profile_edit", style="danger", icon_custom_emoji_id=\\'5774077015388852135\\'),')
    lines.insert(lines_to_replace[0] + 5, '            )')
    
    # Remove the old lines (2066, 2067, 2068)
    del lines[lines_to_replace[0]:lines_to_replace[2]+1]
    
    # Write back
    with open('C:\\python\\MilkGram\\bots\\krug.py', 'w', encoding='utf-8') as f:
        f.writelines(lines)
        
    print("Precise edit applied: Conditional save/cancel buttons")