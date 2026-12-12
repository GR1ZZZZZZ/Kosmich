with open('bots/krug.py', 'r', encoding='utf-8', errors='replace') as f:
    lines = f.readlines()

# Find set_circle_price_30 and set_circle_price_50
for i, line in enumerate(lines):
    if 'set_circle_price_30' in line or 'set_circle_price_50' in line:
        print(f"Line {i+1}: {lines[i]}", end='')
        # Print context
        for j in range(max(0,i-2), min(len(lines), i+5)):
            print(f"  {j+1}: {lines[j]}", end='')
        print(" CONTEXT END")