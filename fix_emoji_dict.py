with open(r'C:\python\MilkGram\bots\krug.py', 'r', encoding='utf-8') as f:
    content = f.read()

old = '''    "purchases": '<tg-emoji emoji-id="5890925363067886150">⭐️</tg-emoji>',
}'''

new = '''    "purchases": '<tg-emoji emoji-id="5890925363067886150">⭐️</tg-emoji>',
    "referral_title": '<tg-emoji emoji-id="5298988357538328017">⭐️</tg-emoji>',
    "referral_link": '<tg-emoji emoji-id="5260730055880876557">⭐️</tg-emoji>',
}'''

content = content.replace(old, new)

with open(r'C:\python\MilkGram\bots\krug.py', 'w', encoding='utf-8') as f:
    f.write(content)

print('Done')