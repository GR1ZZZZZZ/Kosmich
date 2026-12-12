with open('C:\\python\\MilkGram\\bots\\miner.py', 'r', encoding='utf-8') as f:
    lines = f.readlines()

# Find the line number for "await state.set_state(PaymentStates.waiting_for_amount)" after the edit_text
for i in range(len(lines)):
    if '5944:' in lines[i] or 'await state.set_state' in lines[i]:
        # Insert the new line before the set_state line
        lines.insert(i, '    await state.update_data(withdraw_message_id=callback_query.message.message_id)\n')
        break

# Write back
with open('C:\\python\\MilkGram\\bots\\miner.py', 'w', encoding='utf-8') as f:
    f.writelines(lines)

print("Added withdraw_message_id to state")