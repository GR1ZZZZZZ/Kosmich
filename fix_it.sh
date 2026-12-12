#!/bin/bash
# This script will fix the stats command keyboard

# Read the file
content=$(cat bots/krug.py)

# Use sed to make the changes line by line
# We need to replace lines 9032-9055 with the new layout
# Let's do it step by step

# First, let's replace the whole keyboard section
# Line numbers may have shifted, so let's use pattern matching

# The key is to replace the 4 kb.row blocks
# We'll use a more robust approach - create the new content and use python

python3 -c "
import re

with open('bots/krug.py', 'r', encoding='utf-8') as f:
    content = f.read()

# Pattern for the stats_command keyboard
old = '''    kb = InlineKeyboardBuilder()
    kb.row(
        InlineKeyboardButton(text=\"Обзор\", callback_data=\"admin_overview\"),
        InlineKeyboardButton(text=\"Пользователи\", callback_data=\"admin_users\")
    )
    kb.row(
        InlineKeyboardButton(text=\"Контент\", callback_data=\"admin_content\"),
        InlineKeyboardButton(text=\"Финансы\", callback_data=\"admin_finance\")
    )
    kb.row(
        InlineKeyboardButton(text=\"Рефералка\", callback_data=\"admin_refs\"),
        InlineKeyboardButton(text=\"Спонсоры\", callback_data=\"admin_sponsors\")
    )
    kb.row(
        InlineKeyboardButton(text=\"Топы\", callback_data=\"admin_tops\"),
        InlineKeyboardButton(text=\"Модерация\", callback_data=\"admin_moderation\")
    )
    kb.row(InlineKeyboardButton(text=\"Закрыть\", callback_data=\"close_message\"))'''

new = '''    kb = InlineKeyboardBuilder()
    kb.row(
        InlineKeyboardButton(text=\"Обзор\", callback_data=\"admin_overview\"),
        InlineKeyboardButton(text=\"Пользователи\", callback_data=\"admin_users\")
    )
    kb.row(
        InlineKeyboardButton(text=\"Контент\", callback_data=\"admin_content\"),
        InlineKeyboardButton(text=\"Рефералка\", callback_data=\"admin_refs\")
    )
    kb.row(
        InlineKeyboardButton(text=\"Задания\", callback_data=\"admin_tasks\"),
        InlineKeyboardButton(text=\"Спонсоры\", callback_data=\"admin_sponsors\")
    )
    kb.row(
        InlineKeyboardButton(text=\"Финансы\", callback_data=\"admin_finance\"),
        InlineKeyboardButton(text=\"Топы\", callback_data=\"admin_tops\")
    )
    kb.row(
        InlineKeyboardButton(text=\"Модерация\", callback_data=\"admin_moderation\")
    )
    kb.row(InlineKeyboardButton(text=\"Закрыть\", callback_data=\"close_message\"))'''

if old in content:
    content = content.replace(old, new)
    with open('bots/krug.py', 'w', encoding='utf-8') as f:
        f.write(content)
    print('SUCCESS')
else:
    print('PATTERN NOT FOUND')
    # Debug
    idx = content.find('kb = InlineKeyboardBuilder()')
    if idx >= 0:
        print('Found at:', idx)
        print(content[idx:idx+500])
"
