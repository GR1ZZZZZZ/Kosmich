const fs = require('fs');

const content = fs.readFileSync('C:\\python\\MilkGram\\bots\\krug.py', 'utf8');

const oldText = `@dp.message(Command('start'))
async def start_command(message: Message):
    user_id = message.from_user.id

    # 1. Handle referral link - store temporarily (ensure user exists first)
    args = message.text.split()
    if len(args) > 1 and args[1].isdigit():
        referrer_id = int(args[1])
        if referrer_id != user_id:
            # Ensure user exists, then store referrer temporarily
            async with aiosqlite.connect('data/krug_users.db') as db:
                await db.execute("INSERT OR IGNORE INTO users (user_id) VALUES (?)", (user_id,))
                await db.execute(
                    "UPDATE users SET pending_referrer = ? WHERE user_id = ? AND (pending_referrer = 0 OR pending_referrer IS NULL)",
                    (int(args[1]), user_id))
                await db.commit()

    prefs = await get_user_prefs(user_id)

    # 1. Если новый пользователь - выбор языка
    if prefs.get('is_new'):`;

const newText = `@dp.message(Command('start'))
async def start_command(message: Message):
    user_id = message.from_user.id

    # 1. Handle referral link - store temporarily (ensure user exists first)
    args = message.text.split()
    if len(args) > 1 and args[1].isdigit():
        referrer_id = int(args[1])
        if referrer_id != user_id:
            # Ensure user exists, then store referrer temporarily
            async with aiosqlite.connect('data/krug_users.db') as db:
                await db.execute("INSERT OR IGNORE INTO users (user_id) VALUES (?)", (user_id,))
                await db.execute(
                    "UPDATE users SET pending_referrer = ? WHERE user_id = ? AND (pending_referrer = 0 OR pending_referrer IS NULL)",
                    (int(args[1]), user_id))
                await db.commit()

    # Update first_name and username on every start
    async with aiosqlite.connect('data/krug_users.db') as db:
        await db.execute(
            "UPDATE users SET first_name = ?, username = ? WHERE user_id = ?",
            (message.from_user.first_name or '', message.from_user.username or '', user_id)
        )
        await db.commit()

    prefs = await get_user_prefs(user_id)

    # 1. Если новый пользователь - выбор языка
    if prefs.get('is_new'):`;

const newContent = content.replace(oldText, newText);

fs.writeFileSync('C:\\python\\MilkGram\\bots\\krug.py', newContent, 'utf8');
console.log('Done');