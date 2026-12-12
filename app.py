from flask import Flask, jsonify, request
import asyncio
import aiosqlite

DB_PATH = 'betting_bot.db'

app = Flask(__name__)


@app.route('/api/user/<int:user_id>', methods=['GET'])
async def get_user_data(user_id):
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute('''SELECT balance, league, games, bets 
                                FROM users WHERE user_id=?''', (user_id,)) as cursor:
            user = await cursor.fetchone()

            if user:
                response = {
                    'balance': user[0],
                    'league': user[1],
                    'games': user[2],
                    'bets': user[3]
                }
                return jsonify(response), 200
            else:
                return jsonify({'message': 'User not found'}), 404


if __name__ == '__main__':
    app.run(debug=True)