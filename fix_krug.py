#!/usr/bin/env python
# Proper fix for krug.py - will write using binary to avoid Unicode shell issues

with open('bots/krug.py', 'rb') as f:
    content = f.read()

# The set_circle_price_callback function needs to be updated
# Find it and replace the part that clears state and shows profile
# Based on earlier check, it's at byte 71811

# Let's locate the exact function and replace the relevant part
target = b'set_circle_price_callback(callback_query, state, 30)\r\n        return\r\n    elif data == "set_circle_price_50":\r\n        await set_circle_price_callback(callback_query, state, 50)\r\n        return\r\n    elif data == "edit_author_photo":'

# What we want to replace it with
new_func = b'set_circle_price_callback(callback_query, state, 30)\r\n        return\r\n    elif data == "set_circle_price_50":\r\n        await set_circle_price_callback(callback_query, state, 50)\r\n        return\r\n    elif data == "edit_author_photo":\r\n        await edit_author_photo(callback_query, state)\r\n        await callback_query.answer()\r\n        return\r\n    elif data == "edit_author_desc":\r\n        await edit_author_desc(callback_query, state)\r\n        await callback_query.answer()\r\n        return\r\n    elif data == "save_profile_edit":\r\n        await save_profile_edit(callback_query, state)\r\n        await callback_query.answer()\r\n        return\r\n    else:'

# Check if target exists
if target in content:
    content = content.replace(target, new_func)
    print('Replaced set_circle_price handlers')
else:
    print('Target not found - checking alternative')
    # Try to find the function
    idx = content.find(b'async def set_circle_price_callback')
    print(f'Function at byte: {idx}')
    
# Now also fix back_to_author_profile_callback
# Should delete message and show profile
old_back = b'    await state.clear()\r\n    # Don'\''t show notification, just go back to profile screen\r\n    await show_author_profile_screen(callback_query, state)'
new_back = b'    # Delete current message and show profile with ideal format\r\n    await callback_query.message.delete()\r\n    await show_author_profile_screen(callback_query, state)'

# Try to find and replace
idx = content.find(old_back)
if idx >= 0:
    content = content.replace(old_back, new_back)
    print('Replaced back_to_author_profile')
else:
    print('back_to pattern not found, trying alternative')
    # Search for the function
    idx2 = content.find(b'async def back_to_author_profile_callback')
    print(f'back function at byte: {idx2}')
    
# Save the file
with open('bots/krug.py', 'wb') as f:
    f.write(content)
    
print('File saved')
PYEOF