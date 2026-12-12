const fs = require('fs');
let content = fs.readFileSync('bots/krug.py', 'utf8');

// Find the stats_command function
const start = content.indexOf('async def stats_command(message: Message):');
const end = content.indexOf('async def check_user_command(message: Message):');

if (start >= 0 && end >= 0) {
    const before = content.substring(0, start);
    const func = content.substring(start, end);
    const after = content.substring(end);
    
    // The exact strings with \n (the file uses \n now)
    const oldKb = '    kb = InlineKeyboardBuilder()\n    kb.row(\n        InlineKeyboardButton(text="Обзор", callback_data="admin_overview"),\n        InlineKeyboardButton(text="Пользователи", callback_data="admin_users")\n    )\n    kb.row(\n        InlineKeyboardButton(text="Контент", callback_data="admin_content"),\n        InlineKeyboardButton(text="Финансы", callback_data="admin_finance")\n    )\n    kb.row(\n        InlineKeyboardButton(text="Рефералка", callback_data="admin_refs"),\n        InlineKeyboardButton(text="Спонсоры", callback_data="admin_sponsors")\n    )\n    kb.row(\n        InlineKeyboardButton(text="Топы", callback_data="admin_tops"),\n        InlineKeyboardButton(text="Модерация", callback_data="admin_moderation")\n    )\n    kb.row(InlineKeyboardButton(text="Закрыть", callback_data="close_message"))';

    const newKb = '    kb = InlineKeyboardBuilder()\n    kb.row(\n        InlineKeyboardButton(text="Обзор", callback_data="admin_overview"),\n        InlineKeyboardButton(text="Пользователи", callback_data="admin_users")\n    )\n    kb.row(\n        InlineKeyboardButton(text="Контент", callback_data="admin_content"),\n        InlineKeyboardButton(text="Рефералка", callback_data="admin_refs")\n    )\n    kb.row(\n        InlineKeyboardButton(text="Задания", callback_data="admin_tasks"),\n        InlineKeyboardButton(text="Спонсоры", callback_data="admin_sponsors")\n    )\n    kb.row(\n        InlineKeyboardButton(text="Финансы", callback_data="admin_finance"),\n        InlineKeyboardButton(text="Топы", callback_data="admin_tops")\n    )\n    kb.row(\n        InlineKeyboardButton(text="Модерация", callback_data="admin_moderation")\n    )\n    kb.row(InlineKeyboardButton(text="Закрыть", callback_data="close_message"))';

    const newFunc = func.replace(oldKb, newKb);
    const newContent = before + newFunc + after;
    
    if (newFunc !== func) {
        fs.writeFileSync('bots/krug.py', newContent, 'utf8');
        console.log('SUCCESS: Replaced keyboard in stats_command');
    } else {
        console.log('FAIL: Pattern not found in function');
    }
}
