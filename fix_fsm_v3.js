const fs = require('fs');

const content = fs.readFileSync('C:\\python\\MilkGram\\bots\\krug.py', 'utf8');

const oldText = `def get_feed_label(feed_type: str, lang: str) -> tuple[str, str]:
    labels = TEXTS[lang]["feed_labels"]
    if feed_type == 'girl':
        return EMOJI['girl'], labels['girl']
    elif feed_type == 'boy':
        return EMOJI['boy_emoji'], labels['boy']
    elif feed_type == 'any':
        return EMOJI['any'], labels['any']
    return EMOJI['girl'], labels['girl']


async def get_user_prefs(user_id: int):`;

const newText = `def get_feed_label(feed_type: str, lang: str) -> tuple[str, str]:
    labels = TEXTS[lang]["feed_labels"]
    if feed_type == 'girl':
        return EMOJI['girl'], labels['girl']
    elif feed_type == 'boy':
        return EMOJI['boy_emoji'], labels['boy']
    elif feed_type == 'any':
        return EMOJI['any'], labels['any']
    return EMOJI['girl'], labels['girl']


class AuthorProfileStates(StatesGroup):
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


async def get_user_prefs(user_id: int):`;

const newContent = content.replace(oldText, newText);

fs.writeFileSync('C:\\python\\MilkGram\\bots\\krug.py', newContent, 'utf8');
console.log('Done');