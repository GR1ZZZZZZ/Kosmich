#!/usr/bin/env python
# Fix krug.py - modify set_circle_price_callback and back_to_author_profile_callback

with open('bots/krug.py', 'r', encoding='utf-8', errors='ignore') as f:
    content = f.read()

# Fix 1: Modify set_circle_price_callback
# Find the part that says "await state.clear()" and "await callback_query.answer" and rework it
# Look for the pattern and replace

# We need to find where it says "await callback_query.answer" after updating the price
# And change it to show "Цена кружков обновлена" instead of clearing state

# Let's search for specific patterns
if 'await state.clear()' in content:
    # Replace the problematic pattern
    old = 'await state.clear()\\r\\n    await callback_query.answer(f"Цена {price} \\xE2\\x9C\\xA6", show_alert=True)\\r\\n    return\\r\\n\\nasync def edit_author_dm_price'
    new = 'await callback_query.answer(f"Цена кружков обновлена: {price} ✦", show_alert=True)\\r\\n    await show_author_profile_screen(callback_query, state)\\r\\n\\nasync def edit_author_dm_price'
    
    if old in content:
        content = content.replace(old, new)
        print('Fix 1 applied')
    else:
        print('Fix 1: old pattern not found')
        
# Fix 2: back_to_author_profile_callback
old_back = '    await state.clear()\\r\\n    # Don'\''t show notification, just go back to profile screen\\r\\n    await show_author_profile_screen(callback_query, state)'
new_back = '    # Delete current message and show profile with ideal format\\r\\n    await callback_query.message.delete()\\r\\n    await show_author_profile_screen(callback_query, state)'

if old_back in content:
    content = content.replace(old_back, new_back)
    print('Fix 2: back_to_author_profile_callback updated')
else:
    print('Fix 2: old_back pattern not found')

# Save
with open('bots/krug.py', 'w', encoding='utf-8', newline='') as f:
    f.write(content)
    
print('File saved')