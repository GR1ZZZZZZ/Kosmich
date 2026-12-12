with open(r'C:\python\MilkGram\bots\krug.py', 'r', encoding='utf-8') as f:
    content = f.read()

# Fix 1: Add callback_query.answer() after view_circles handling
old1 = '''        await callback_query.message.edit_text(text, reply_markup=kb.as_markup(), parse_mode='HTML')
        return
    elif data == "view_profiles":'''

new1 = '''        await callback_query.message.edit_text(text, reply_markup=kb.as_markup(), parse_mode='HTML')
        await callback_query.answer()
        return
    elif data == "view_profiles":'''

content = content.replace(old1, new1)

# Fix 2: view_profiles - add callback_query.answer() after edit_text
old2 = '''            await callback_query.message.edit_text(text, reply_markup=kb.as_markup(), parse_mode='HTML')
            return
        elif data == "pro_circles":'''

new2 = '''            await callback_query.message.edit_text(text, reply_markup=kb.as_markup(), parse_mode='HTML')
            await callback_query.answer()
            return
        elif data == "pro_circles":'''

content = content.replace(old2, new2)

# Fix 3: invite_friend
old3 = '''        await callback_query.message.edit_text(text, reply_markup=kb.as_markup(), parse_mode='HTML', disable_web_page_preview=True)
        return
    elif data == "my_circles":'''

new3 = '''        await callback_query.message.edit_text(text, reply_markup=kb.as_markup(), parse_mode='HTML', disable_web_page_preview=True)
        await callback_query.answer()
        return
    elif data == "my_circles":'''

content = content.replace(old3, new3)

# Fix 4: my_circles (both branches)
old4 = '''        await callback_query.message.edit_text(f"<b>{text}</b>", reply_markup=kb.as_markup(), parse_mode='HTML')
        return
    elif data == "my_purchases":'''

new4 = '''        await callback_query.message.edit_text(f"<b>{text}</b>", reply_markup=kb.as_markup(), parse_mode='HTML')
        await callback_query.answer()
        return
    elif data == "my_purchases":'''

content = content.replace(old4, new4)

# Fix 5: my_purchases
old5 = '''        await callback_query.message.edit_text(f"<b>{TEXTS[lang]['my_purchases_text']}</b>", reply_markup=kb.as_markup(), parse_mode='HTML')
        return
    elif data == "author_profile":'''

new5 = '''        await callback_query.message.edit_text(f"<b>{TEXTS[lang]['my_purchases_text']}</b>", reply_markup=kb.as_markup(), parse_mode='HTML')
        await callback_query.answer()
        return
    elif data == "author_profile":'''

content = content.replace(old5, new5)

# Fix 6: author_profile (approved case) - add answer before return
old6 = '''        if photo_id:
            try:
                await callback_query.message.delete()
                await callback_query.bot.send_photo(callback_query.from_user.id, photo_id, caption=text, reply_markup=kb.as_markup(), parse_mode='HTML')
            except:
                await callback_query.message.edit_text(text, reply_markup=kb.as_markup(), parse_mode='HTML', disable_web_page_preview=True)
        else:
            await callback_query.message.edit_text(text, reply_markup=kb.as_markup(), parse_mode='HTML', disable_web_page_preview=True)
        return
    elif data == "more":'''

new6 = '''        if photo_id:
            try:
                await callback_query.message.delete()
                await callback_query.bot.send_photo(callback_query.from_user.id, photo_id, caption=text, reply_markup=kb.as_markup(), parse_mode='HTML')
            except:
                await callback_query.message.edit_text(text, reply_markup=kb.as_markup(), parse_mode='HTML', disable_web_page_preview=True)
        else:
            await callback_query.message.edit_text(text, reply_markup=kb.as_markup(), parse_mode='HTML', disable_web_page_preview=True)
        await callback_query.answer()
        return
    elif data == "more":'''

content = content.replace(old6, new6)

# Fix 7: more
old7 = '''    elif data == "more":
        await show_more_menu(callback_query)
        return
    elif data == "edit_author_circles_price":'''

new7 = '''    elif data == "more":
        await show_more_menu(callback_query)
        await callback_query.answer()
        return
    elif data == "edit_author_circles_price":'''

content = content.replace(old7, new7)

# Fix 8: other edit handlers - they call functions that should handle answer themselves
old8 = '''    elif data == "edit_author_circles_price":
        await edit_author_circles_price(callback_query, state)
        return
    elif data == "edit_author_dm_price":
        await edit_author_dm_price(callback_query, state)
        return
    elif data == "edit_author_photo":
        await edit_author_photo(callback_query, state)
        return
    elif data == "edit_author_desc":
        await edit_author_desc(callback_query, state)
        return
    elif data == "save_profile_edit":
        await save_profile_edit(callback_query)
        return
    else:
        kb = InlineKeyboardBuilder()
        kb.row(InlineKeyboardButton(text=TEXTS[lang]["btn_back"], callback_data="back_to_main", icon_custom_emoji_id="5258236805890710909"))
        await callback_query.message.edit_text(f"<b>Function in development</b>", reply_markup=kb.as_markup(), parse_mode='HTML')
        return'''

new7 = '''    elif data == "edit_author_circles_price":
        await edit_author_circles_price(callback_query, state)
        await callback_query.answer()
        return
    elif data == "edit_author_dm_price":
        await edit_author_dm_price(callback_query, state)
        await callback_query.answer()
        return
    elif data == "edit_author_photo":
        await edit_author_photo(callback_query, state)
        await callback_query.answer()
        return
    elif data == "edit_author_desc":
        await edit_author_desc(callback_query, state)
        await callback_query.answer()
        return
    elif data == "save_profile_edit":
        await save_profile_edit(callback_query)
        await callback_query.answer()
        return
    else:
        kb = InlineKeyboardBuilder()
        kb.row(InlineKeyboardButton(text=TEXTS[lang]["btn_back"], callback_data="back_to_main", icon_custom_emoji_id="5258236805890710909"))
        await callback_query.message.edit_text(f"<b>Function in development</b>", reply_markup=kb.as_markup(), parse_mode='HTML')
        await callback_query.answer()
        return'''

content = content.replace(old8, new7)

with open(r'C:\python\MilkGram\bots\krug.py', 'w', encoding='utf-8') as f:
    f.write(content)

print('Done')