with open('bots/krug.py', 'r', encoding='utf-8') as f:
    content = f.read()

import re

# Find the TEXTS dict
start = content.find('TEXTS = {')
print(f"TEXTS starts at: {start}")

# Find the end
brace_count = 0
i = start
while i < len(content):
    if content[i] == '{':
        brace_count += 1
    elif content[i] == '}':
        brace_count -= 1
        if brace_count == 0:
            break
    i += 1
end = i + 1
print(f"TEXTS ends at: {end}")

texts_section = content[start:end]
print(f"TEXTS section length: {len(texts_section)}")

# Extract keys from Russian section
ru_start = texts_section.find('"ru": {')
print(f"ru starts at: {ru_start}")
# Find the matching closing brace for ru
brace_count = 0
i = ru_start
while i < len(texts_section):
    if texts_section[i] == '{':
        brace_count += 1
    elif texts_section[i] == '}':
        brace_count -= 1
        if brace_count == 0:
            break
    i += 1
ru_end = i + 1
print(f"ru ends at: {ru_end}")

ru_section = texts_section[ru_start:ru_end]
print(f"ru section length: {len(ru_section)}")

# Extract keys from English section
en_start = texts_section.find('"en": {')
print(f"en starts at: {en_start}")
# Find the matching closing brace for en
brace_count = 0
i = en_start
while i < len(texts_section):
    if texts_section[i] == '{':
        brace_count += 1
    elif texts_section[i] == '}':
        brace_count -= 1
        if brace_count == 0:
            break
    i += 1
en_end = i + 1
print(f"en ends at: {en_end}")

en_section = texts_section[en_start:en_end]
print(f"en section length: {len(en_section)}")

# Find all keys in ru section
ru_keys = re.findall(r'"([^"]+)":', ru_section)
# Find all keys in en section
en_keys = re.findall(r'"([^"]+)":', en_section)

print(f"Russian keys: {len(ru_keys)}")
print(f"English keys: {len(en_keys)}")

# Find missing keys
missing = set(ru_keys) - set(en_keys)
print(f"\nMissing in English ({len(missing)}):")
for k in sorted(missing):
    print(f"  {k}")

# Find extra keys in English
extra = set(en_keys) - set(ru_keys)
print(f"\nExtra in English ({len(extra)}):")
for k in sorted(extra):
    print(f"  {k}")