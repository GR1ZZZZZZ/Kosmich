with open('bots/krug.py', 'r', encoding='utf-8', errors='ignore') as f:
    lines = f.readlines()
# Print specific lines
for i in [1258, 1259, 1260, 1261, 1262, 1263, 1264, 1265, 1266, 1267, 1268, 1269, 1270]:
    if i < len(lines):
        print(f'Line {i+1}: {lines[i]}', end='')