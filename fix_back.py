with open('bots/krug.py', 'r', encoding='utf-8', errors='replace') as f:
    content = f.read()

# Find and replace back_to_author_profile_callback
old = """@dp.callback_query(F.data == "back_to_author_profile")
async def back_to_author_profile_callback(callback_query: CallbackQuery, state: FSMContext):
    """Return to author profile"""
    await state.clear()
    # Don't show notification, just go back to profile screen
    await show_author_profile_screen(callback_query, state)"""

new = """@dp.callback_query(F.data == "back_to_author_profile")
async def back_to_author_profile_callback(callback_query: CallbackQuery, state: FSMContext):
    """Return to author profile"""
    await state.clear()
    # Delete current message and show profile with ideal format
    await callback_query.message.delete()
    await show_author_profile_screen(callback_query, state)"""

if old in content:
    content = content.replace(old, new)
    with open('bots/krug.py', 'w', encoding='utf-8', newline='') as f:
        f.write(content)
    print('Replacement successful')
else:
    print('Old string not found')
    print('Looking for back_to_author_profile...')
    if 'back_to_author_profile' in content:
        print('Function exists in file')
    else:
        print('Function not found')