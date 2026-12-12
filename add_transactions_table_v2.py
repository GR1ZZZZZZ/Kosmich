with open('C:\\python\\MilkGram\\bots\\krug.py', 'r', encoding='utf-8') as f:
    content = f.read()

# Add transactions table to init_db
old_tables = '''        await db.execute('''
            CREATE TABLE IF NOT EXISTS circle_likes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                circle_id INTEGER NOT NULL,
                user_id INTEGER NOT NULL,
                type INTEGER NOT NULL,  -- 1=like, -1=dislike
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')

        await db.commit()'''

new_tables = '''        await db.execute('''
            CREATE TABLE IF NOT EXISTS circle_likes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                circle_id INTEGER NOT NULL,
                user_id INTEGER NOT NULL,
                type INTEGER NOT NULL,  -- 1=like, -1=dislike
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')

        await db.execute('''
            CREATE TABLE IF NOT EXISTS transactions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                type TEXT NOT NULL,  -- balance_topup, premium_purchase, circle_purchase, dm_purchase, ref_earning, ref_bonus
                amount INTEGER NOT NULL,  -- amount in coins
                amount_rub INTEGER DEFAULT 0,  -- amount in rubles (for premium/balance)
                bonus_amount INTEGER DEFAULT 0,  -- bonus coins (for topup bonuses)
                discount_percent INTEGER DEFAULT 0,  -- discount percent (for premium)
                description TEXT,  -- description of transaction
                related_id INTEGER,  -- related entity ID (premium tier, circle id, etc.)
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')

        # Indexes for faster queries
        await db.execute('''
            CREATE INDEX IF NOT EXISTS idx_transactions_user_id ON transactions(user_id)
        ''')
        await db.execute('''
            CREATE INDEX IF NOT EXISTS idx_transactions_type ON transactions(type)
        ''')
        await db.execute('''
            CREATE INDEX IF NOT EXISTS idx_transactions_created_at ON transactions(created_at)
        ''')

        await db.commit()'''

content = content.replace(old_tables, new_tables)

with open('C:\\python\\MilkGram\\bots\\krug.py', 'w', encoding='utf-8') as f:
    f.write(content)

print('Done')