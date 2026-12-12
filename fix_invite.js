const fs = require('fs');

const content = fs.readFileSync('C:\\python\\MilkGram\\bots\\krug.py', 'utf8');

const oldText = `"invite_text": "Пригласить друга\n\nПолучай +5 {coin} за каждого приглашенного друга, который выполнит условие!\n\nУсловие:\n<blockquote><b><i>Посмотреть 5 любых кружков</i></b></blockquote>\n\nТвоя ссылка:\n<blockquote><code>https://t.me/testshrxbot?start={user_id}</code></blockquote>\n\n{referals} Приглашено друзей: {invited_count}\n├ Выполнили условие: {completed_count}\n└ Заработано: {ref_earned} {coin}",`;

const newText = `"invite_text": "<b>Пригласить друга</b>\n\n<b>Получай +5 {coin} за каждого приглашенного друга, который выполнит условие!</b>\n\n<b>Условие:</b>\n<blockquote><b><i>Посмотреть 5 любых кружков</i></b></blockquote>\n\n<b>Твоя ссылка:</b>\n<blockquote><code>https://t.me/testshrxbot?start={user_id}</code></blockquote>\n\n<b>{referals} Приглашено друзей: {invited_count}</b>\n<b>├ Выполнили условие: {completed_count}</b>\n<b>└ Заработано: {ref_earned} {coin}</b>",`;

const newContent = content.replace(oldText, newText);

fs.writeFileSync('C:\\python\\MilkGram\\bots\\krug.py', newContent, 'utf8');
console.log('Done');