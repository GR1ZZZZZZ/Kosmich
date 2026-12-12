#!/usr/bin/env python
# Apply fixes to krug.py - will use binary mode to avoid Unicode shell issues

with open('bots/krug.py', 'rb') as f:
    content = f.read()

# Fix 1: Add "Цена кружков обновлена" text to set_circle_price_callback
# Find the function and add the answer message after updating price
# The function is at byte 71811

# We need to add after the db.commit() line the answer and show_profile
# Let's find the exact location

# Look for the pattern: await db.commit() followed by await state.clear()
old_pattern = b'await db.commit()\r\n    await state.clear()\r\n    await callback_query.answer(f"\xd0\xa6\xd0\xb5\xd0\xbd\xd0\xb0 \xd1\x83\xd0\xb6\xd0\xb5 \xd1\x83\xd1\x81\xd1\x82\xd0\xb0\xd0\xbd\xd0\xbe\xd0\xb2\xd0\xbb\xd0\xb5\xd0\xbd\xd0\xb0: {price} \xe2\x9c\xa6", show_alert=True)\r\n    return\r\n\r\nasync def edit_author_dm_price'

new_pattern = b'await db.commit()\r\n    await callback_query.answer(f"Цена кружков обновлена: {price} ✦", show_alert=True)\r\n    await show_author_profile_screen(callback_query, state)\r\n\r\nasync def edit_author_dm_price'

if old_pattern in content:
    content = content.replace(old_pattern, new_pattern)
    print('Fix 1 applied: set_circle_price_callback updated')
else:
    print('Fix 1: old_pattern not found')
    # Try alternative - just find set_circle_price_callback and add after it
    idx = content.find(b'set_circle_price_callback')
    print(f'set_circle_price_callback at byte: {idx}')
    
# Fix 2: fix back_to_author_profile_callback
# Should delete message and show profile
old_back = b'    await state.clear()\r\n    # Don'\''t show notification, just go back to profile screen\r\n    await show_author_profile_screen(callback_query, state)'

new_back = b'    # Delete current message and show profile with ideal format\r\n    await callback_query.message.delete()\r\n    await show_author_profile_screen(callback_query, state)'

if old_back in content:
    content = content.replace(old_back, new_back)
    print('Fix 2 applied: back_to_author_profile_callback updated')
else:
    print('Fix 2: old_back pattern not found')
    # Try alternative
    idx = content.find(b'async def back_to_author_profile_callback')
    print(f'back function at byte: {idx}')

# Save
with open('bots/krug.py', 'wb') as f:
    f.write(content)

print('File saved with fixes applied')
PYEOF