# Read file
with open('C:\\python\\MilkGram\\bots\\krug.py', 'r', encoding='utf-8') as f:
    lines = f.readlines()

# Find and replace lines 2066-2068
for i in range(len(lines)):
    if 2065 < i < 2069:  # Lines 2066, 2067, 2068 (0-indexed)
        # Replace these 3 lines with the conditional version
        lines[i] = '    # Ideal buttons for profile screen with save/cancel - only show when editing\n'
        
# Insert the conditional block after line 2065
lines.insert(2066, '    if has_pending_edit:')
lines.insert(2067, '        kb.row(')
lines.insert(2068, '            InlineKeyboardButton(text="Сохранить", callback_data="save_profile_edit", style="success", icon_custom_emoji_id=\\'5774022692642492953\\'),')
lines.insert(2069, '            InlineKeyboardButton(text="Отменить", callback_data="cancel_profile_edit", style="danger", icon_custom_emoji_id=\\'5774077015388852135\\'),')
lines.insert(2070, '        )')

# Write back
with open('C:\\python\\MilkGram\\bots\\krug.py', 'w', encoding='utf-8') as f:
    f.writelines(lines)

print("Simple direct edit applied successfully")