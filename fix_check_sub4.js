const fs = require('fs');

const content = fs.readFileSync('C:\\python\\MilkGram\\bots\\krug.py', 'utf8');

// Find the check_subscription_callback function and add the pending_referrer logic
const lines = content.split('\n');
const newLines = [];
let i = 0;

while (i < lines.length) {
    const line = lines[i];
    newLines.push(line);
    
    // Look for the line after "await callback_query.answer("Подписка подтверждена!", show_alert=True)"
    if (line.trim() === 'await callback_query.answer("Подписка подтверждена!", show_alert=True)') {
        // Insert the pending_referrer logic after this line
        newLines.push('    ');
        newLines.push('    # Move pending_referrer to referred_by if exists');
        newLines.push('    async with aiosqlite.connect(\'data/krug_users.db\') as db:');
        newLines.push('        cursor = await db.execute("SELECT pending_referrer FROM users WHERE user_id = ?", (user_id,))');
        newLines.push('        result = await cursor.fetchone()');
        newLines.push('        if result and result[0] and result[0] != 0:');
        newLines.push('            await db.execute(');
        newLines.push('                "UPDATE users SET referred_by = ?, pending_referrer = 0 WHERE user_id = ?",');
        newLines.push('                (result[0], user_id))');
        newLines.push('            await db.commit()');
        newLines.push('            # Increment invited_count for referrer');
        newLines.push('            await db.execute("UPDATE users SET invited_count = invited_count + 1 WHERE user_id = ?", (result[0],))');
        newLines.push('            await db.commit()');
    } else {
        newLines.push(line);
    }
    i++;
}

// If we didn't use the loop above, let's do a simple string replace
if (newLines.length === lines.length) {
    const oldText = `    await callback_query.answer("Подписка подтверждена!", show_alert=True)
    
    prefs = await get_user_prefs(callback_query.from_user.id)
    feed_emoji, feed_label = get_feed_label(prefs['feed_type'], lang)`;
    
    const newText = `    await callback_query.answer("Подписка подтверждена!", show_alert=True)
    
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
}