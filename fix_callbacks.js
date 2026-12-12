const fs = require('fs');

const content = fs.readFileSync('C:\\python\\MilkGram\\bots\\krug.py', 'utf8');

// Fix language_select_callback - add process_referral_if_ready call
const oldLang = `    await set_user_pref(callback_query.from_user.id, "is_new", 0)
    await callback_query.answer(TEXTS[new_lang]["lang_ru"] if new_lang == 'ru' else TEXTS[new_lang]["lang_en"])

    prefs = await get_user_prefs(callback_query.from_user.id)`;

const newLang = `    await set_user_pref(callback_query.from_user.id, "is_new", 0)
    await callback_query.answer(TEXTS[new_lang]["lang_ru"] if new_lang == 'ru' else TEXTS[new_lang]["lang_en"])

    # Process referral if user is already subscribed
    await process_referral_if_ready(callback_query.from_user.id)

    prefs = await get_user_prefs(callback_query.from_user.id)`;

// Fix check_subscription_callback - replace the referral processing with process_referral_if_ready
const oldSub = `    await callback_query.answer("Подписка подтверждена!", show_alert=True)

    # Move pending_referrer to referred_by if exists
    current_user_id = callback_query.from_user.id
    async with aiosqlite.connect('data/krug_users.db') as db:
        cursor = await db.execute("SELECT pending_referrer FROM users WHERE user_id = ?", (current_user_id,))
        result = await cursor.fetchone()
        if result and result[0] and result[0] != 0:
            await db.execute(
                "UPDATE users SET referred_by = ?, pending_referrer = 0 WHERE user_id = ?",
                (result[0], current_user_id))
            await db.commit()
            # Increment invited_count for referrer
            await db.execute("UPDATE users SET invited_count = invited_count + 1 WHERE user_id = ?", (result[0],))
            await db.commit()

    prefs = await get_user_prefs(current_user_id)`;

const newSub = `    await callback_query.answer("Подписка подтверждена!", show_alert=True)

    # Process referral
    await process_referral_if_ready(callback_query.from_user.id)

    prefs = await get_user_prefs(callback_query.from_user.id)`;

// Fix start_command - add process_referral_if_ready for existing users who are already subscribed
const oldStart = `    # 1. Handle referral link - store temporarily
    args = message.text.split()
    if len(args) > 1 and args[1].isdigit():
        referrer_id = int(args[1])
        if referrer_id != user_id:
            # Store referrer temporarily (only if not already set)
            async with aiosqlite.connect('data/krug_users.db') as db:
                await db.execute(
                    "UPDATE users SET pending_referrer = ? WHERE user_id = ? AND (pending_referrer = 0 OR pending_referrer IS NULL)",
                    (int(args[1]), user_id))
                await db.commit()

    # 1. Если новый пользователь - выбор языка
    if prefs.get('is_new'):`;

const newStart = `    # 1. Handle referral link - store temporarily
    args = message.text.split()
    if len(args) > 1 and args[1].isdigit():
        referrer_id = int(args[1])
        if referrer_id != user_id:
            # Store referrer temporarily (only if not already set)
            async with aiosqlite.connect('data/krug_users.db') as db:
                await db.execute(
                    "UPDATE users SET pending_referrer = ? WHERE user_id = ? AND (pending_referrer = 0 OR pending_referrer IS NULL)",
                    (int(args[1]), user_id))
                await db.commit()

    # Process referral for existing users who are already subscribed
    if not prefs.get('is_new'):
        await process_referral_if_ready(user_id)

    # 1. Если новый пользователь - выбор языка
    if prefs.get('is_new'):`;

const newContent = content
    .replace(oldLang, newLang)
    .replace(oldSub, newSub)
    .replace(oldStart, newStart);

fs.writeFileSync('C:\\python\\MilkGram\\bots\\krug.py', newContent, 'utf8');
console.log('Done');