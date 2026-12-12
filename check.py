with open('bots/krug.py', 'r', encoding='utf-8', errors='replace') as f:
    c = f.read()
s = 'Цена кружков обновлена'
idx = c.find(s)
if idx >= 0:
    print(f'FOUND at position {idx}')
    # Print surrounding context
    start = max(0, idx - 50)
    end = min(len(c), idx + 100)
    print(c[start:end])
else:
    print('NOT FOUND')
    
# Also check for the set_circle_price_callback function definition
s2 = 'async def set_circle_price_callback'
idx2 = c.find(s2)
if idx2 >= 0:
    print(f'set_circle_price_callback IS in file at byte {idx2}')
else:
    print('set_circle_price_callback NOT in file')
    
# Check for back_to_author_profile_callback
s3 = 'back_to_author_profile_callback'
idx3 = c.find(s3)
if idx3 >= 0:
    print(f'back_to_author_profile_callback IS in file at byte {idx3}')
else:
    print('back_to_author_profile_callback NOT in file')
    
# Check for delete message
s4 = 'callback_query.message.delete()'
idx4 = c.find(s4)
if idx4 >= 0:
    print(f'callback_query.message.delete() IS in file')
else:
    print('callback_query.message.delete() NOT in file')
    
print('DONE')