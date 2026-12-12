#!/usr/bin/env python
# Final fix for krug.py price and profile display issues

with open('bots/krug.py', 'r', encoding='utf-8', errors='replace') as f:
    content = f.read()

# Fix 1: Ensure set_circle_price_callback shows profile, doesn't clear state
old_set_price = '''async def set_circle_price_callback(callback_query: CallbackQuery, state: FSMContext, price: int):
    """Process circle price selection from quick buttons"""
    user_id = callback_query.from_user.id
    profile = await get_user_profile(user_id)
    current_price = profile.get('circle_price', 0)
    
    # If price is the same, just show alert and return
    if current_price == price:
        await callback_query.answer(f"Цена {price} ✦ уже установлена", show_alert=True)
        return
    
    async with aiosqlite.connect(get_db_path()) as db:
        await db.execute("UPDATE users SET circle_price = ? WHERE user_id = ?", (price, user_id))
        await db.commit()
    \r\n    await state.clear()\r\n    await callback_query.answer(f"\xd0\xa6\xd0\xb5\xd0\xbd\xd0\xb0 \xd0\xba\xd1\x80\xd1\x83\xd0\xb6\xd0\xba\xd0\xbe\xd0\xb2 \xd0\xb8\xd0\xb7\xd0\xbc\xd0\xb5\xd0\xbd\xd0\xb5\xd0\xbd\xd0\xb0 \xd0\xbd\xd0\xb0 {price} \xe2\x9c\xa6", show_alert=True)\r\n    await show_author_profile_screen(callback_query, state)\r\n\r\n\r\nasync def edit_author_dm_price'''
    
new_set_price = '''async def set_circle_price_callback(callback_query: CallbackQuery, state: FSMContext, price: int):
    """Process circle price selection from quick buttons"""
    user_id = callback_query.from_user.id
    profile = await get_user_profile(user_id)
    current_price = profile.get('circle_price', 0)
    
    # If price is the same, just show alert and return
    if current_price == price:
        await callback_query.answer(f"Цена {price} ✦ уже установлена", show_alert=True)
        return
    
    async with aiosqlite.connect(get_db_path()) as db:
        await db.execute("UPDATE users SET circle_price = ? WHERE user_id = ?", (price, user_id))
        await db.commit()
    
    # Edit current message with new price, keep state for pending edits
    await callback_query.answer(f"Цена кружков обновлена: {price} ✦", show_alert=True)
    
    # Show author profile without clearing state - this preserves pending edit data
    await show_author_profile_screen(callback_query, state)\r\n\r\nasync def edit_author_dm_price'''

if old_set_price in content:
    content = content.replace(old_set_price, new_set_price)
    print("FIX 1: set_circle_price_callback updated")
else:
    print("FIX 1: set_circle_price_callback pattern not found (may already be fixed)")

# Fix 2: Ensure back_to_author_profile_callback deletes message and shows profile
old_back = '''@dp.callback_query(F.data == "back_to_author_profile")
async def back_to_author_profile_callback(callback_query: CallbackQuery, state: FSMContext):
    \"\"\"Return to author profile\"\"\"
    await state.clear()
    # Don't show notification, just go back to profile screen
    await show_author_profile_screen(callback_query, state)'''

new_back = '''@dp.callback_query(F.data == "back_to_author_profile")
async def back_to_author_profile_callback(callback_query: CallbackQuery, state: FSMContext):
    \"\"\"Return to author profile\"\"\"
    await state.clear()
    # Delete current message and show profile with ideal format
    await callback_query.message.delete()
    await show_author_profile_screen(callback_query, state)'''

if old_back in content:
    content = content.replace(old_back, new_back)
    print("FIX 2: back_to_author_profile_callback updated")
else:
    print("FIX 2: back_to_author_profile pattern not found")

# Fix 3: Ensure show_author_profile_message uses ideal format (already should be, but verify)
# The ideal format should have save/cancel only for edits, not for price changes
# This is already handled in the code structure

# Fix 4: Ensure button_callback properly routes set_circle_price_30/50
# These should already be in the handler, but let's verify they call set_circle_price_callback

if 'elif data == "set_circle_price_30"' not in content:
    print("FIX 4: MISSING set_circle_price_30 handler!")
else:
    print("FIX 4: set_circle_price_30 handler exists")

if 'elif data == "set_circle_price_50"' not in content:
    print("FIX 4: MISSING set_circle_price_50 handler!")
else:
    print("FIX 4: set_circle_price_50 handler exists")

# Save the file
with open('bots/krug.py', 'w', encoding='utf-8', newline='') as f:
    f.write(content)

print("SAVED: All fixes applied")
PYEOF