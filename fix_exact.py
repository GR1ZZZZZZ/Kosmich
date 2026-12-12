with open('C:\\python\\MilkGram\\bots\\krug.py', 'r', encoding='utf-8') as f:
    lines = f.readlines()

# Find the exact lines (2066-2068)
for i in range(len(lines)):
    if '2066:' in lines[i] or '2067:' in lines[i] or '2068:' in lines[i]:
        print(f"Line {i+1}: {lines[i].rstrip()}")
        
print("--- Looking for exact match ---")
for i in range(len(lines)):
    if '2066:' in lines[i] and 'Сохранить' in lines[i]:
        print(f"Found at line {i+1}: {lines[i].rstrip()}")
        for j in range(i, min(i+5, len(lines))):
            print(f"  {j+1}: {lines[j].rstrip()}")
        break