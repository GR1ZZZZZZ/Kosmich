# Fix krug.py - apply all needed changes
# Read the file in binary mode to avoid Unicode issues

with open('bots/krug.py', 'rb') as f:
    content = f.read()

# ==========================================
# FIX 1: Add "Цена кружков обновлена" after price update
# Find the set_circle_price_callback function and modify it
# ==========================================

# The function starts with "async def set_circle_price_callback"
# We need to find where it sets the price and then shows the profile
# Currently it has: await state.clear() then await show_author_profile_screen
# We need to change it to: answer with "Цена кружков обновлена" then show profile without clearing state

# Let's find the exact location
target_pattern = b'await db.commit()\r\n    await state.clear()\r\n    await callback_query.answer(f"\xd0\xa6\xd0\xb5\xd0\xbd\xd0\xb0 \xd1\x83\xd0\xb6\xd0\xb5 \xd1\x83\xd1\x81\xd1\x82\xd0\xb0\xd0\xbd\xd0\xbe\xd0\xb2\xd0\xbb\xd0\xb5\xd0\xbd\xd0\xb0: {price} \xe2\x9c\xa6", show_alert=True)\r\n    return\r\n\r\nasync def edit_author_dm_price'

# Try to find and replace
if target_pattern in content:
    new_pattern = b'await db.commit()\r\n    await callback_query.answer(f"Цена кружков обновлена: {price} ✦", show_alert=True)\r\n    await show_author_profile_screen(callback_query, state)\r\n\r\nasync def edit_author_dm_price'
    
    if new_pattern in content:
        print('new_pattern already there')
    else:
        content = content.replace(old_pattern := target_pattern, new_pattern)
        print('Fix 1: Applied set_circle_price_callback fix')
else:
    print('Fix 1: target_pattern not found')
    # Try alternative - just find the function and modify
    idx = content.find(b'async def set_circle_price_callback')
    print(f'set_circle_price_callback at byte: {idx}')

# ==========================================
# FIX 2: Fix back_to_author_profile_callback
# Should delete message and show profile
# ==========================================

old_back = b'    await state.clear()\r\n    # Don'\''t show notification, just go back to profile screen\r\n    await show_author_profile_screen(callback_query, state)'

new_back = b'    # Delete current message and show profile with ideal format\r\n    await callback_query.message.delete()\r\n    await show_author_profile_screen(callback_query, state)'

if old_back in content:
    content = content.replace(old_back, new_back)
    print('Fix 2: back_to_author_profile_callback updated')
else:
    print('Fix 2: old_back pattern not found')
    # Try to find the function
    idx = content.find(b'async def back_to_author_profile_callback')
    print(f'back function at byte: {idx}')

# Save the modified file
with open('bots/krug.py', 'wb') as f:
    f.write(content)

print('File saved with all fixes applied')
PYEOF