const fs = require('fs');

const content = fs.readFileSync('C:\\python\\MilkGram\\bots\\krug.py', 'utf8');

// 1. Replace the old function definition with new simple one
const oldFunc = `async def process_referral_if_ready(user_id: int):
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

const newFunc = `async def process_referral(user_id: int):
    """Process referral after language selection - count invited_count"""
    async with aiosqlite.connect('data/krug_users.db') as db:
        cursor = await db.execute(
            "SELECT pending_referrer FROM users WHERE user_id = ?", 
            (user_id,))
        result = await cursor.fetchone()
        if not result or not result[0] or result[0] == 0:
            return  # No pending referrer
        
        ref_id = result[0]
        await db.execute(
            "UPDATE users SET referred_by = ?, pending_referrer = 0 WHERE user_id = ?",
            (ref_id, user_id))
        await db.execute("UPDATE users SET invited_count = invited_count + 1 WHERE user_id = ?", (ref_id,))
        await db.commit();


`;

let newContent = content.replace(oldFunc, newFunc);

// 2. Remove the call in start_command (line 706)
newContent = newContent.replace(
    '    # Process referral for existing users who are already subscribed\n    if not prefs.get(\'is_new\'):\n        await process_referral_if_ready(user_id)\n',
    ''
);

// 3. Replace in check_subscription_callback - remove the call
newContent = newContent.replace(
    '    # Process referral\n    await process_referral_if_ready(callback_query.from_user.id)\n',
    ''
);

// 4. Replace in language_select_callback - change to new function
newContent = newContent.replace(
    '    # Process referral\n    await process_referral_if_ready(callback_query.from_user.id)\n',
    '    # Process referral after language selection\n    await process_referral(callback_query.from_user.id)\n'
);

fs.writeFileSync('C:\\python\\MilkGram\\bots\\krug.py', newContent, 'utf8');
console.log('Done');