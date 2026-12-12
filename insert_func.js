const fs = require('fs');

const content = fs.readFileSync('C:\\python\\MilkGram\\bots\\krug.py', 'utf8');

// Find the position right before @dp.message(Command('start'))
const marker = "@dp.message(Command('start'))";
const index = content.indexOf(marker);

if (index === -1) {
    console.log('Marker not found');
    process.exit(1);
}

// Find the line before the marker
const beforeMarker = content.substring(0, index);
const lastNewline = beforeMarker.lastIndexOf('\n\n');

const newFunction = `\n\nasync def process_referral_if_ready(user_id: int):
    """Process referral if user has completed language selection and channel subscription"""
    async with aiosqlite.connect('data/krug_users.db') as db:
        # Check if user has pending referrer and has completed requirements
        cursor = await db.execute(
            "SELECT pending_referrer, language, is_new FROM users WHERE user_id = ?", 
            (user_id,))
        result = await cursor.fetchone()
        if not result or not result[0] or result[0] == 0:
            return  # No pending referrer
        
        pending_referrer, language, is_new = result
        
        # Check if user has selected language (not default or is_new=0)
        # For new users, is_new becomes 0 after language selection
        # For old users, is_new is already 0
        has_language = is_new == 0
        
        if not has_language:
            return  # Language not selected yet
        
        # Check subscription
        try:
            member = await bot.get_chat_member(REQUIRED_CHANNEL_ID, user_id)
            if member.status in ['left', 'kicked']:
                return  # Not subscribed yet
        except Exception:
            return  # Can't check subscription
        
        # All conditions met - process referral
        ref_id = pending_referrer
        await db.execute(
            "UPDATE users SET referred_by = ?, pending_referrer = 0 WHERE user_id = ?",
            (ref_id, user_id))
        await db.execute("UPDATE users SET invited_count = invited_count + 1 WHERE user_id = ?", (ref_id,))
        await db.commit();


`;

const newContent = content.substring(0, lastNewline) + newFunction + content.substring(lastNewline);

fs.writeFileSync('C:\\python\\MilkGram\\bots\\krug.py', newContent, 'utf8');
console.log('Done');