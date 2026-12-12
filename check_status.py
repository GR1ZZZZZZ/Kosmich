with open('bots/krug.py', 'r', encoding='utf-8', errors='replace') as f:
    content = f.read()

checks = {
    'set_circle_price_callback': 'set_circle_price_callback' in content,
    'back_to_author_profile_callback': 'back_to_author_profile_callback' in content,
    'delete message in back': 'callback_query.message.delete()' in content,
    'save icon emoji': "icon_custom_emoji_id='5774022692642492953'" in content,
    'cancel icon emoji': "icon_custom_emoji_id='5774077015388852135'" in content,
}

print('=== STATUS CHECK ===')
for name, result in checks.items():
    print(f"{'✅' if result else '❌'} {name}")

# Also check syntax
import py_compile
try:
    py_compile.compile('bots/krug.py', doraise=True)
    print('✅ SYNTAX OK')
except:
    print('❌ SYNTAX ERROR')