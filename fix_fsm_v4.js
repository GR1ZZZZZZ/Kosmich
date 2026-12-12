const fs = require('fs');

const content = fs.readFileSync('C:\\python\\MilkGram\\bots\\krug.py', 'utf8');

// Find the position after get_feed_label function and before get_user_prefs
const marker = 'async function get_user_prefs(user_id: int):';
const index = content.indexOf(marker);

if (index === -1) {
    console.log('Marker not found');
    process.exit(1);
}

// Find the end of get_feed_label function (before async def get_user_prefs)
const beforeMarker = content.substring(0, index);
const lastFunctionEnd = beforeMarker.lastIndexOf('\n\n');

const newClass = `\n\nclass AuthorProfileStates(StatesGroup):
    waiting_photo = State()
    waiting_description = State()
    waiting_gender = State()
    waiting_circle_price = State()
    waiting_dm_price = State()
    waiting_confirmation = State()
    editing_photo = State()
    editing_description = State()
    editing_circle_price = State()
    editing_dm_price = State()


`;

const newContent = content.substring(0, lastFunctionEnd) + newClass + content.substring(lastFunctionEnd);

fs.writeFileSync('C:\\python\\MilkGram\\bots\\krug.py', newContent, 'utf8');
console.log('Done');