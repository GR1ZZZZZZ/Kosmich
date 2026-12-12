const fs = require('fs');

const content = fs.readFileSync('C:\\python\\MilkGram\\bots\\krug.py', 'utf8');

const oldBlock = `    await callback_query.answer("Подписка подтверждена!", show_alert=True)
    
    prefs = await get_user_prefs(callback_query.from_user.id)
    feed_emoji, feed_label = get_feed_label(prefs['feed_type'], lang)`;

const newText = `await callback_query.answer("Подписка подтверждена!", show_alert=True)

    # Move pending_referrer to referred_by if exists
    async with aiosqlite.connect('data/krug_users.db') as db:
        cursor = await db.execute("SELECT pending_referrer FROM users WHERE user_id = ?", (user_id,))
        result = await cursor.fetchone()
        if result and result[0] and result[0] != 0:
            await db.execute(
                "UPDATE users SET referred_by = ?, pending_referrer = 0 WHERE user_id = ?",
                (result[0], user_id))
            await db.commit()
            # Increment invited_count for referrer
            await db.execute("UPDATE users SET invited_count = invited_count + 1 WHERE user_id = ?", (result[0],))
            await db.commit()

    prefs = await get_user_prefs(user_id)
    feed_emoji, feed_label = get_feed_label(prefs['feed_type'], lang)`;

const newContent = content.replace(oldText, newText);

fs.writeFileSync('C:\\python\\MilkGram\\bots\\krug.py', newContent, 'utf8');
console.log('Done');