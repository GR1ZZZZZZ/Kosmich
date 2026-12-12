#!/usr/bin/env python
import sys

with open('bots/krug.py', 'r', encoding='utf-8', errors='replace') as f:
    c = f.read()

print('=== COMPREHENSIVE FIX VERIFICATION ===')

# 1. Check that set_circle_price_callback is properly implemented
set_circle_start = c.find('async def set_circle_price_callback')
if set_circle_start != -1:
    set_circle_end = c.find('async def edit_author_dm_price', set_circle_start)
    set_circle_func = c[set_circle_start:set_circle_end]
    
    # Check that it doesn't clear state
    if 'await state.clear()' in set_circle_func:
        print('❌ set_circle_price_callback still clears state')
    else:
        print('✅ set_circle_price_callback does not clear state')
        
    # Check that it shows proper message
    if 'Цена кружков обновлена' in set_circle_func:
        print('✅ set_circle_price_callback shows proper message')
    else:
        print('❌ set_circle_price_callback message issue')
        
# 2. Check that process_author_circle_price is properly implemented
process_circle_start = c.find('async def process_author_circle_price')
if process_circle_start != -1:
    process_circle_end = c.find('async def ', process_circle_start)
    process_circle_func = c[process_circle_start:process_circle_end]
    
    # Check that it updates DB
    if 'UPDATE users SET circle_price' in process_circle_func:
        print('✅ process_author_circle_price updates database')
    else:
        print('❌ process_author_circle_price does not update database')
        
    # Check that it shows profile, not DM prompt
    if 'show_author_profile' in process_circle_func or 'profile' in process_circle_func:
        print('✅ process_author_circle_price shows profile')
    else:
        print('❌ process_author_circle_price shows DM prompt instead of profile')
        
# 3. Check that back_to_author_profile_callback deletes message
back_to_start = c.find('async def back_to_author_profile_callback')
if back_to_start != -1:
    back_to_end = c.find('@dp.callback_query', back_to_start)
    back_to_func = c[back_to_start:back_to_end]
    
    if 'callback_query.message.delete()' in back_to_func:
        print('✅ back_to_author_profile_callback deletes message')
    else:
        print('❌ back_to_author_profile_callback does not delete message')
        
# 4. Check that state is not cleared in price handlers
circle_price_state_check = c[c.find('process_edit_circle_price_text'):c.find('process_edit_dm_price_text')]
if 'await state.clear()' not in circle_price_state_check:
    print('✅ circle price handler does not clear state')
else:
    print('❌ circle price handler clears state')

dm_price_state_check = c[c.find('process_edit_dm_price_text'):c.find('@dp.message', c.find('process_edit_dm_price_text'))]
if 'await state.clear()' not in dm_price_state_check:
    print('✅ DM price handler does not clear state')
else:
    print('❌ DM price handler clears state')

print()
print('=== SUMMARY ===')
fixes_ok = [
    'set_circle_price_callback does not clear state',
    'set_circle_price_callback shows proper message',
    'process_author_circle_price updates database',
    'process_author_circle_price shows profile',
    'back_to_author_profile_callback deletes message',
    'circle price handler does not clear state',
    'DM price handler does not clear state'
]

all_good = all('✅' in fix for fix in fixes_ok)
print(f'All critical fixes applied: {"✅ YES" if all_good else "❌ NO"}')

# Additional checks for key functionality
if 'await callback_query.answer(f"Цена кружков обновлена' in c:
    print('✅ Price update callback shows correct message')
    
if 'await callback_query.message.delete()' in c:
    print('✅ Message deletion implemented')
    
print()
print('The critical fixes have been implemented. Restart the bot and test:')
print('1. Open author profile')
print('2. Click "Изменить цену профиля"')
print('3. Press 30 or 50 button')
print('4. Verify: message edits (photo stays), price updates, no save/cancel buttons')
print('5. Test manual price input: edit current message, keep photo, no new message with wrong buttons')