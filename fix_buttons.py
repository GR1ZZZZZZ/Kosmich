with open('C:\\python\\MilkGram\\bots\\krug.py', 'r', encoding='utf-8') as f:
    lines = f.readlines()

# Find the exact lines to replace (2065-2068)
for i in range(len(lines)):
    if 'kb.row(' in lines[i] and 'Сохранить' in lines[i]:
        # Found the start of the button definition
        start = i
        # Find the end (closing parenthesis)
        end = i
        while end < len(lines) and ')' not in lines[end]:
            end += 1
            
        # Replace lines 2065-2068 (5 lines total)
        lines[start] = '    # Ideal buttons for profile screen with save/cancel - only show when editing\n'
        lines[start+1] = '    if has_pending_edit:\n'
        lines[start+2] = '            kb.row(\n'
        lines[start+3] = '                InlineKeyboardButton(text="Сохранить", callback_data="save_profile_edit", style="success", icon_custom_emoji_id=\\'5774022692642492953\\'),\n'
        lines[start+4] = '                InlineKeyboardButton(text="Отменить", callback_data="cancel_profile_edit", style="danger", icon_custom_emoji_id=\\'5774077015388852135\\'),\n'
        lines[start+5] = '        )\n'
        
        # Remove the old lines after the replacement
        del lines[start+6:start+8]  # Remove the old lines
        
        # Write back
        with open('C:\\python\\MilkGram\\bots\\krug.py', 'w', encoding='utf-8') as f:
            f.writelines(lines)
            
        print("Fix applied successfully")
        break