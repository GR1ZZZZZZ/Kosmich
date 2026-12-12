with open(r'C:\python\MilkGram\bots\krug.py', 'r', encoding='utf-8') as f:
    content = f.read()

# Fix 1: Update profile text format in show_author_profile_screen (approved case)
old_text = '''        text = (
        f"<b>📊 Твой профиль</b>\\n\\n"
        f"<b>👤 {clickable_name}</b>\\n"
        f"<b>━━━━━━━━━━━━━━━━━━</b>\\n"
        f"<b>🎞 Загружено всего: {total_circles}</b>\\n"
        f"<b>👍 Лайков: {total_likes}  ·  👎 Дизлайков: {total_dislikes}</b>\\n\\n"
        f"<b>📷 Фото: {photo_status}</b>\\n"
        f"<b>ℹ️ Описание: {desc_status}</b>\\n"
        f"<b>💰 Цена кружков: {circle_price} {EMOJI['coin']}</b>\\n"
        f"<b>💰 Цена лички: {dm_price} {EMOJI['coin']}</b>\\n\\n"
        f"<b>👀 Купили профиль: {profile_purchases} раз</b>\\n"
        f"<b>👀 Купили личку: {dm_purchases} раз</b>\\n\\n"
        f"<b>Заработано: {total_earned} {EMOJI['coin']}</b>\\n\\n"
        f"<b>👛 Ваш баланс: {balance} ₽</b>\\n\\n"
        f"<b>👤 Чтобы попадать в «Анкеты», запиши хотя-бы 1 кружок и установи цены</b>"
    )'''

new_text = '''    gender = profile.get('profile_gender', '')
    gender_emoji = EMOJI["girl"] if gender == "girl" else EMOJI["boy"] if gender == "boy" else ""
    gender_text = "Девушка" if gender == "girl" else "Парень" if gender == "boy" else "Не указано"
    dm_text = f"{dm_price} ✦" if dm_price else "Не продается"

    text = (
        f"<b>{gender_emoji} {gender_text}</b>\\n\\n"
        f"<b>{EMOJI['girl_emoji']} {profile.get('profile_desc', '') or 'нет описания'}</b>\\n\\n"
        f"<b>🗣 Оценка: 👍 {total_likes} · 👎 {total_dislikes}</b>\\n"
        f"<b>🪄 Кружочков у автора: {total_circles}</b>\\n\\n"
        f"<b>💰 Профиль: {circle_price} ✦</b>\\n"
        f"<b>💰 Личка: {dm_text}</b>\\n\\n"
        f"<b>👤 Купили: {profile_purchases} раз</b>"
    )'''

content = content.replace(old_text, new_text)

with open(r'C:\python\MilkGram\bots\krug.py', 'w', encoding='utf-8') as f:
    f.write(content)

print('Done: Fixed profile text format')