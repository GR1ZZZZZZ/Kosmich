with open(r'C:\python\MilkGram\bots\krug.py', 'r', encoding='utf-8') as f:
    content = f.read()

old = '''    "referral_link": '<tg-emoji emoji-id="5260730055880876557">⭐️</tg-emoji>',
    "referral_count": '<tg-emoji emoji-id="5258513401784573443">⭐️</tg-emoji>',
}'''

new = '''    "referral_link": '<tg-emoji emoji-id="5260730055880876557">⭐️</tg-emoji>',
    "referral_count": '<tg-emoji emoji-id="5258513401784573443">⭐️</tg-emoji>',
    "earn_promo": '<tg-emoji emoji-id="5255981634527704754">⭐️</tg-emoji>',
    "earn_arrow": '<tg-emoji emoji-id="5231102735817918643">⭐️</tg-emoji>',
}'''

content = content.replace(old, new)

with open(r'C:\python\MilkGram\bots\krug.py', 'w', encoding='utf-8') as f:
    f.write(content)

print('Done')