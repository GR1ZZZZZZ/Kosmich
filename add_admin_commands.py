with open('C:\\python\\MilkGram\\bots\\krug.py', 'r', encoding='utf-8') as f:
    content = f.read()

# Add admin commands before main()
old_main = '''async def main():
    await bot.delete_webhook(drop_pending_updates=True)
    await bot.set_my_commands([BotCommand(command="start", description="Start")])
    await init_db()
    await dp.start_polling(bot)'''

new_commands = '''# ============================================================
# Admin Commands
# ============================================================

@dp.message(Command("check"))
async def check_user_command(message: Message):
    """Admin command: /check {user_id} - detailed user stats"""
    if message.from_user.id != ADMIN_ID:
        return
    
    args = message.text.split()
    if len(args) < 2:
        await message.answer("<b>Использование:</b> /check <user_id>", parse_mode='HTML')
        return
    
    try:
        target_id = int(args[1])
    except ValueError:
        await message.answer("<b>Неверный user_id</b>", parse_mode='HTML')
        return
    
    async with aiosqlite.connect('data/krug_users.db') as db:
        cursor = await db.execute(
            "SELECT balance, viewed_circles, viewed_authors, language, premium_tier, premium_until, "
            "ref_earned, invited_count, completed_count, is_author_approved, "
            "profile_photo, profile_desc, profile_gender, circle_price, dm_price, "
            "total_circles, total_likes, total_dislikes, profile_views, "
            "profile_purchases, dm_purchases, total_earned, pending_circles, "
            "first_name, username, referred_by, circles_watched, ref_notify, is_new "
            "FROM users WHERE user_id = ?",
            (target_id,)
        )
        user = await cursor.fetchone()
        
        if not user:
            await message.answer("<b>Пользователь не найден</b>", parse_mode='HTML')
            return
        
        # Get transaction stats
        cursor = await db.execute(
            "SELECT type, SUM(amount), SUM(amount_rub), COUNT(*) FROM transactions "
            "WHERE user_id = ? GROUP BY type",
            (target_id,)
        )
        tx_stats = await cursor.fetchall()
        
        # Get author stats if approved
        author_stats = None
        if user[10] == 1:  # is_author_approved
            cursor = await db.execute(
                "SELECT COUNT(*), SUM(likes), SUM(dislikes), SUM(views), "
                "SUM(CASE WHEN status = 1 THEN 1 ELSE 0 END) "
                "FROM author_circles WHERE author_id = ?",
                (target_id,)
            )
            author_stats = await cursor.fetchone()

    # Format user info
    (balance, viewed_circles, viewed_authors, language, premium_tier, premium_until,
     ref_earned, invited_count, completed_count, is_author_approved,
     profile_photo, profile_desc, profile_gender, circle_price, dm_price,
     total_circles, total_likes, total_dislikes, profile_views,
     profile_purchases, dm_purchases, total_earned, pending_circles,
     first_name, username, referred_by, circles_watched, ref_notify, is_new) = user
    
    clickable_name = get_clickable_name(target_id, first_name or '', username)
    username_display = f"@{username}" if username else "нет"
    
    premium_emoji, premium_text = format_premium(premium_until, 'ru', premium_tier)
    premium_line = f"{premium_emoji} {premium_text}" if premium_tier else "<b>Нет</b>"
    
    # Transaction summary
    tx_summary = []
    total_topup_rub = 0
    total_premium_rub = 0
    total_ref_rub = 0
    for tx_type, sum_amount, sum_rub, count in tx_stats:
        if tx_type == 'balance_topup':
            total_topup_rub = sum_rub or 0
            tx_summary.append(f"  💳 Пополнение: {count} оп. | {sum_rub or 0}₽ ({sum_amount or 0} {EMOJI['coin']})")
        elif tx_type == 'premium_purchase':
            total_premium_rub = sum_rub or 0
            tx_summary.append(f"  ⭐ Премиум: {count} оп. | {sum_rub or 0}₽ ({sum_amount or 0} {EMOJI['coin']})")
        elif tx_type == 'ref_earning':
            total_ref_rub = sum_rub or 0
            tx_summary.append(f"  👥 Рефералы: {count} нач. | {sum_rub or 0}₽ ({sum_amount or 0} {EMOJI['coin']})")
        elif tx_type == 'ref_bonus':
            tx_summary.append(f"  🎁 Реф. бонус: {count} нач. | {sum_rub or 0}₽ ({sum_amount or 0} {EMOJI['coin']})")
        elif tx_type == 'circle_purchase':
            tx_summary.append(f"  🎬 Покупка кружка: {count} оп. | {sum_rub or 0}₽ ({sum_amount or 0} {EMOJI['coin']})")
        elif tx_type == 'dm_purchase':
            tx_summary.append(f"  💬 Покупка лички: {count} оп. | {sum_rub or 0}₽ ({sum_amount or 0} {EMOJI['coin']})")
    
    tx_text = "\\n".join(tx_summary) if tx_summary else "  <i>Нет операций</i>"
    
    # Author stats
    author_text = ""
    if author_stats:
        circles_count, total_likes, total_dislikes, total_views, active_circles = author_stats
        author_text = (
            f"\\n<b>📊 Статистика автора:</b>\\n"
            f"  <b>Кружек:</b> {circles_count} (активных: {active_circles})\\n"
            f"  <b>Лайков:</b> {total_likes or 0} | <b>Дизлайков:</b> {total_dislikes or 0}\\n"
            f"  <b>Просмотров:</b> {total_views or 0}"
        )
    
    gender_text = "Девушка" if user[12] == "girl" else "Парень" if user[12] == "boy" else "—"
    dm_text = f"{dm_price} {EMOJI['coin']}" if dm_price else "Не продавать"
    
    text = (
        f"<b>👤 Профиль пользователя</b>\\n\\n"
        f"<b>👤 Имя:</b> {clickable_name} ({username_display})\\n"
        f"<b>🆔 ID:</b> <code>{target_id}</code>\\n"
        f"<b>🌐 Язык:</b> {language}\\n"
        f"<b>👑 Премиум:</b> {premium_line}\\n"
        f"<b>💰 Баланс:</b> {balance} {EMOJI['coin']} (<b>{balance // 2}₽</b>)\\n"
        f"<b>👁 Кружек просмотрено:</b> {viewed_circles}\\n"
        f"<b>👤 Анкет просмотрено:</b> {viewed_authors}\\n"
        f"<b>📺 Кружек загружено:</b> {total_circles or 0} (на модерации: {pending_circles or 0})\\n"
        f"<b>❤️ Лайков:</b> {total_likes or 0} | <b>👎 Дизлайков:</b> {total_dislikes or 0}\\n"
        f"<b>👀 Профиля просмотрено:</b> {profile_views or 0}\\n"
        f"<b>💰 Куплено профилей:</b> {profile_purchases or 0} | <b>Куплено личек:</b> {dm_purchases or 0}\\n"
        f"<b>💎 Заработано:</b> {total_earned or 0} {EMOJI['coin']} (<b>{(total_earned or 0) // 2}₽</b>)\\n"
        f"<b>👥 Рефералы:</b>\\n"
        f"  <b>Приглашено:</b> {invited_count or 0}\\n"
        f"  <b>Завершили:</b> {completed_count or 0}\\n"
        f"  <b>Заработано:</b> {ref_earned or 0} {EMOJI['coin']} (<b>{ref_earned // 2}₽</b>)\\n\\n"
        f"<b>💳 Пополнение баланса:</b> {total_topup_rub}₽\\n"
        f"<b>⭐ Куплено премиума:</b> {total_premium_rub}₽\\n"
        f"<b>👥 Реф. заработок:</b> {total_ref_rub}₽\\n"
        f"{author_text}\\n\\n"
        f"<b>📋 История операций:</b>\\n{tx_text}"
    )
    
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text="🔄 Обновить", callback_data=f"admin_check_{target_id}"))
    kb.row(InlineKeyboardButton(text="📋 Транзакции", callback_data=f"admin_tx_{target_id}"))
    kb.row(InlineKeyboardButton(text="❌ Закрыть", callback_data="close_message"))
    
    await message.answer(text, reply_markup=kb.as_markup(), parse_mode='HTML', disable_web_page_preview=True)


@dp.message(Command("transactions"))
async def transactions_command(message: Message):
    """Admin command: /transactions {user_id} - detailed transaction history"""
    if message.from_user.id != ADMIN_ID:
        return
    
    args = message.text.split()
    if len(args) < 2:
        await message.answer("<b>Использование:</b> /transactions <user_id>", parse_mode='HTML')
        return
    
    try:
        target_id = int(args[1])
    except ValueError:
        await message.answer("<b>Неверный user_id</b>", parse_mode='HTML')
        return
    
    async with aiosqlite.connect('data/krug_users.db') as db:
        cursor = await db.execute(
            "SELECT type, amount, amount_rub, bonus_amount, discount_percent, description, related_id, created_at "
            "FROM transactions WHERE user_id = ? ORDER BY created_at DESC LIMIT 50",
            (target_id,)
        )
        txs = await cursor.fetchall()
        
        cursor = await db.execute("SELECT first_name, username FROM users WHERE user_id = ?", (target_id,))
        user_info = await cursor.fetchone()
    
    if not txs:
        await message.answer("<b>Транзакций не найдено</b>", parse_mode='HTML')
        return
    
    name = user_info[0] if user_info else str(target_id)
    username = f"@{user_info[1]}" if user_info and user_info[1] else ""
    
    text = f"<b>📋 Транзакции пользователя {name} {username} (ID: {target_id})</b>\\n\\n"
    
    for tx_type, amount, amount_rub, bonus, discount, desc, related_id, created_at in txs:
        dt = datetime.fromisoformat(created_at).strftime('%d.%m %H:%M')
        
        type_emoji = {
            'balance_topup': '💳',
            'premium_purchase': '⭐',
            'circle_purchase': '🎬',
            'dm_purchase': '💬',
            'ref_earning': '👥',
            'ref_bonus': '🎁',
        }.get(tx_type, '📦')
        
        rub_text = f" ({amount_rub}₽)" if amount_rub else ""
        bonus_text = f" +{bonus} бонус" if bonus else ""
        discount_text = f" -{discount}%" if discount else ""
        desc_text = f" — {desc}" if desc else ""
        
        text += f"{type_emoji} <b>{tx_type}</b>: {amount} {EMOJI['coin']}{rub_text}{bonus_text}{discount_text}{desc_text} [<code>{created_at}</code>]\\n"
    
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text="❌ Закрыть", callback_data="close_message"))
    
    await message.answer(text, reply_markup=kb.as_markup(), parse_mode='HTML', disable_web_page_preview=True)


async def main():'''

content = content.replace(old_main, new_commands + '\n\n' + old_main)

with open('C:\\python\\MilkGram\\bots\\krug.py', 'w', encoding='utf-8') as f:
    f.write(content)

print('Done')