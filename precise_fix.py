with open('C:\\python\\MilkGram\\bots\\krug.py', 'r', encoding='utf-8') as f:
    lines = f.readlines()

# Find the exact lines to replace (2066, 2067, 2068)
lines_to_replace = []
for i in range(len(lines)):
    if '2066:' in lines[i] or '2067:' in lines[i] or '2068:' in lines[i]:
        lines_to_replace.append(i)

if len(lines_to_replace) >= 3:
    # Get the exact content of lines 2066-2068
    line_2066 = lines[lines_to_replace[0]].strip()
    line_2067 = lines[lines_to_replace[1]].strip()
    line_2068 = lines[lines_to_replace[2]].strip()
    
    print("Lines to replace:")
    print(f"2066: {line_2066}")
    print(f"2067: {line_2067}")
    print(f"2068: {line_2068}")
    
    # Create replacement content
    new_lines = []
    new_lines.append('    # Ideal buttons for profile screen with save/cancel - only show when editing\n')
    new_lines.append('    if has_pending_edit:\n')
    new_lines.append('        kb.row(')
    new_lines.append('            InlineKeyboardButton(text="Сохранить", callback_data="save_profile_edit", style="success", icon_custom_emoji_id=\\'5774022692642492953\\'),')
    new_lines.append('            InlineKeyboardButton(text="Отменить", callback_data="cancel_profile_edit", style="danger", icon_custom_emoji_id=\\'5774077015388852135\\'),')
    new_lines.append('        )')
    
    # Replace the lines
    for i in reversed(lines_to_replace):  # Reverse order to avoid index issues
        lines.pop(i)
    
    # Insert the new lines at the right position
    for i, new_line in enumerate(new_lines):
        lines.insert(lines_to_replace[0] + i, new_line)
    
    # Write back
    with open('C:\\python\\MilkGram\\bots\\krug.py', 'w', encoding='utf-8') as f:
        f.writelines(lines)
        
    print("Precise fix applied successfully")