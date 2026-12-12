const fs = require('fs');

const content = fs.readFileSync('C:\\python\\MilkGram\\bots\\krug.py', 'utf8');

// Replace the whole process_referral_if_ready function and the start_command beginning
const oldText = `return f"<a href='tg://user?id={user_id}'><b>{first_name}</b></a>"

async def process_referral_if_ready(user_id: int):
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


@dp.message(Command('start'))
async def start_command(message: Message):
    user_id = message.from_user.id
    prefs = await get_user_prefs(user_id)

    # 1. Handle referral link - store temporarily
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
        await process_referral_if_ready(user_id)`;

const newText = `return f"<a href='tg://user?id={user_id}'><b>{first_name}</b></a>"


async def process_referral(user_id: int):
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
        await db.commit()


@dp.message(Command('start'))
async def start_command(message: Message):
    user_id = message.from_user.id
    prefs = await get_user_prefs(user_id)

    # 1. Handle referral link - store temporarily
    args = message.text.split()
    if len(args) > 1 and args[1].isdigit():
        referrer_id = int(args[1])
        if referrer_id != user_id:
            # Store referrer temporarily (only if not already set)
            async with aiosqlite.connect('data/krug_users.db') as db:
                await db.execute(
                    "UPDATE users SET pending_referrer = ? WHERE user_id = ? AND (pending_referrer = 0 OR pending_referrer IS NULL)",
                    (int(args[1]), user_id))
                await db.commit()`;

const newContent = content.replace(oldText, newText);

fs.writeFileSync('C:\\python\\MilkGram\\bots\\krug.py', newContent, 'utf8');
console.log('Done');