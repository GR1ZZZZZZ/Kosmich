import re

with open(r'C:\python\MilkGram\bots\krug.py', 'r', encoding='utf-8') as f:
    content = f.read()

# Find the toggle function
old_start = 'async def toggle_author_profile_details(callback_query: CallbackQuery, state: FSMContext):'
old_end = '@dp.callback_query(F.data == "author_withdraw")'

start_idx = content.index(old_start)
end_idx = content.index(old_end, start_idx)

new_func = '''async def toggle_author_profile_details(callback_query: CallbackQuery, state: FSMContext):
    """Toggle detailed view of author profile"""
    user_id = callback_query.from_user.id
    
    await callback_query.answer()
    
    async with aiosqlite.connect(get_db_path()) as db:
        cur = await db.execute("SELECT show_details FROM users WHERE user_id = ?", (user_id,))
        row = await cur.fetchone()
        current_state = row[0] if row else 0
        
        new_state = 0 if current_state == 1 else 1
        
        await db.execute(
            "UPDATE users SET show_details = ? WHERE user_id = ?",
            (new_state, user_id)
        )
        await db.commit()
    
    data = await get_author_profile_data(callback_query.from_user.id)
    kb = build_author_profile_kb(data, show_save=True, from_edit=False)
    text = build_author_profile_text(data)
    
    # Direct edit with forced fallback - bypass safe_edit_message
    try:
        if data['display_photo']:
            await callback_query.message.edit_caption(
                caption=text,
                reply_markup=kb.as_markup(),
                parse_mode='HTML'
            )
        else:
            await callback_query.message.edit_text(
                text,
                reply_markup=kb.as_markup(),
                parse_mode='HTML',
                disable_web_page_preview=True
            )
    except Exception as e:
        print(f"Edit failed: {e}")
        # Force resend if edit fails
        try:
            await callback_query.message.delete()
        except Exception:
            pass
        if data['display_photo']:
            await bot.send_photo(
                callback_query.from_user.id,
                data['display_photo'],
                caption=text,
                reply_markup=kb.as_markup(),
                parse_mode='HTML'
            )
        else:
            await bot.send_message(
                callback_query.from_user.id,
                text,
                reply_markup=kb.as_markup(),
                parse_mode='HTML',
                disable_web_page_preview=True
            )


'''

content = content[:start_idx] + new_func + '\n\n' + content[end_idx:]

with open(r'C:\python\MilkGram\bots\krug.py', 'w', encoding='utf-8') as f:
    f.write(content)
print('Done')