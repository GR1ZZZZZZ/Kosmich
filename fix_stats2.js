const fs = require('fs');
let content = fs.readFileSync('bots/krug.py', 'utf8');

// Find the stats_command function
const start = content.indexOf('async def stats_command(message: Message):');
const end = content.indexOf('async def check_user_command(message: Message):');

if (start >= 0 && end >= 0) {
    const before = content.substring(0, start);
    const func = content.substring(start, end);
    const after = content.substring(end);
    
    // The exact strings with \r\n
    const oldKb = '    kb = InlineKeyboardBuilder()\r\n    kb.row(\r\n        InlineKeyboardButton(text="Обзор", callback_data="admin_overview"),\r\n        InlineKeyboardButton(text="Пользователи", callback_data="admin_users")\r\n    )\r\n    kb.row(\r\n        InlineKeyboardButton(text="Контент", callback_data="admin_content"),\r\n        InlineKeyboardButton(text="Финансы", callback_data="admin_finance")\r\n    )\r\n    kb.row(\r\n        InlineKeyboardButton(text="Рефералка", callback_data="admin_refs"),\r\n        InlineKeyboardButton(text="Спонсоры", callback_data="admin_sponsors")\r\n    )\r\n    kb.row(\r\n        InlineKeyboardButton(text="Топы", callback_data="admin_tops"),\r\n        InlineKeyboardButton(text="Модерация", callback_data="admin_moderation")\r\n    )\r\n    kb.row(InlineKeyboardButton(text="Закрыть", callback_data="close_message"))';

    const newKb = '    kb = InlineKeyboardBuilder()\r\n    kb.row(\r\n        InlineKeyboardButton(text="Обзор", callback_data="admin_overview"),\r\n        InlineKeyboardButton(text="Пользователи", callback_data="admin_users")\r\n    )\r\n    kb.row(\r\n        InlineKeyboardButton(text="Контент", callback_data="admin_content"),\r\n        InlineKeyboardButton(text="Рефералка", callback_data="admin_refs")\r\n    )\r\n    kb.row(\r\n        InlineKeyboardButton(text="Задания", callback_data="admin_tasks"),\r\n        InlineKeyboardButton(text="Спонсоры", callback_data="admin_sponsors")\r\n    )\r\n    kb.row(\r\n        InlineKeyboardButton(text="Финансы", callback_data="admin_finance"),\r\n        InlineKeyboardButton(text="Топы", callback_data="admin_tops")\r\n    )\r\n    kb.row(\r\n        InlineKeyboardButton(text="Модерация", callback_data="admin_moderation")\r\n    )\r\n    kb.row(InlineKeyboardButton(text="Закрыть", callback_data="close_message"))';

    const newFunc = func.replace(oldKb, newKb);
    const newContent = before + newFunc + after;
    
    if (newFunc !== func) {
        fs.writeFileSync('bots/krug.py', newContent, 'utf8');
        console.log('SUCCESS: Replaced keyboard in stats_command');
    } else {
        console.log('FAIL: Pattern not found in function');
        // Debug
        const idx = func.indexOf('kb = InlineKeyboardBuilder()');
        if (idx >= 0) {
            console.log('Keyboard at:', idx);
            console.log('Actual text:', JSON.stringify(func.substring(idx, idx + 400)));
        }
    }
}
