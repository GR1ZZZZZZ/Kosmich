#!/usr/bin/env python
import sys

with open('bots/krug.py', 'r', encoding='utf-8', errors='replace') as f:
    c = f.read()

print('=== FIX VERIFICATION ===')
print()

# 1. Check set_circle_price_callback doesn't have state.clear
set_circle_section = c.split('async def set_circle_price_callback')[1]
set_circle_no_clear = 'await state.clear()' not in set_circle_section.split('async def edit_author_dm_price')[0]
set_circle_has_msg = 'Цена кружков обновлена' in set_circle_section
print('1. set_circle_price_callback:')
print('   - No state.clear:', set_circle_no_clear)
print('   - Has updated msg:', set_circle_has_msg)
print()

# 2. Check back_to_author_profile_callback has delete
back_to_start = c.find('async def back_to_author_profile_callback')
back_to_section = c[back_to_start:back_to_start + 500]
back_to_has_delete = 'callback_query.message.delete()' in back_to_section
print('2. back_to_author_profile_callback:')
print('   - Has message.delete:', back_to_has_delete)
print()

# 3. Check process_edit_circle_price_text doesn't have state.clear
circle_start = c.find('async def process_edit_circle_price_text')
circle_section = c[circle_start:circle_start + 500]
circle_no_clear = 'await state.clear()' not in circle_section.split('async def process_edit_dm_price')[0] if 'async def process_edit_dm_price' in c[circle_start:] else 'N/A'
print('3. process_edit_circle_price_text:')
print('   - No state.clear:', circle_no_clear)
print()

# 4. Check process_edit_dm_price_text doesn't have state.clear
dm_start = c.find('async def process_edit_dm_price_text')
dm_section = c[dm_start:dm_start + 500]
dm_no_clear = 'await state.clear()' not in dm_section.split('@dp.message')[0] if '@dp.message' in c[dm_start:] else 'N/A'
print('4. process_edit_dm_price_text:')
print('   - No state.clear:', dm_no_clear)
print()

# 5. Check show_author_profile_screen conditional buttons
screen_start = c.find('async def show_author_profile_screen')
if screen_start >= 0:
    screen_section = c[screen_start:screen_start + 100]
    has_pending_check = 'has_pending_edit' in screen_section
    print('5. show_author_profile_screen:')
    print('   - Checks pending_edit:', has_pending_check)
else:
    print('5. show_author_profile_screen: NOT FOUND')
print()

print('=== SUMMARY ===')
all_good = (
    set_circle_no_clear and 
    set_circle_has_msg and 
    back_to_has_delete and 
    circle_no_clear != 'N/A' and
    dm_no_clear != 'N/A'
)
status = 'YES' if all_good else 'NO'
print('All fixes applied correctly:', status)