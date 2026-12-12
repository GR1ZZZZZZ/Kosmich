# Fix krug.py - apply changes using Python file operations
# This script will:
# 1. Find and modify set_circle_price_callback to not clear state
# 2. Fix back_to_author_profile_callback to delete message

with open('bots/krug.py', 'r', encoding='utf-8', errors='ignore') as f:
    lines = f.readlines()

# Print lines 1258-1275 for reference
print("=== Lines 1258-1275 ===")
for i in range(1257, min(1275, len(lines))):
    print(f'{i+1}: {lines[i]}', end='')

print("\n=== Looking for set_circle_price_callback ===")
for i, line in enumerate(lines):
    if 'set_circle_price_callback' in line:
        print(f'Line {i+1}: {line.rstrip()}')
        
print("\n=== Looking for back_to_author_profile_callback ===")
for i, line in enumerate(lines):
    if 'back_to_author_profile_callback' in line:
        print(f'Line {i+1}: {line.rstrip()}')
"