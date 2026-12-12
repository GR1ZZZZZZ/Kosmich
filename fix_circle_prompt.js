const fs = require('fs');

const content = fs.readFileSync('C:\\python\\MilkGram\\bots\\krug.py', 'utf8');

// Fix RU text
const oldRu = `"author_circle_price_prompt": "💰 Цена доступа ко всем твоим кружочкам в монетках.\nОт 20 до 10000.\n\nТебе достаётся 50% с каждой покупки.\n\n💡 Лучше всего продаются анкеты за 30–50 {coin}.\n\n✍️ Напиши цену числом или выбери кнопкой ниже",`;

const newRu = `"author_circle_price_prompt": "💰 Цена доступа ко всем твоим кружочкам в монетках.\nОт 30 до 1000.\n\nТебе достаётся 50% с каждой покупки.\n\n💡 Лучше всего продаются анкеты за 30–50 {coin}.\n\n✍️ Напиши цену числом или выбери кнопкой ниже",`;

// Fix EN text
const oldEn = `"author_circle_price_prompt": "💰 Price for access to all your circles in coins.\nFrom 20 to 10000.\n\nYou get 50% from each purchase.\n\n💡 Best selling profiles are priced at 30–50 {coin}.\n\n✍️ Write the price or choose a button below",`;

const newEn = `"author_circle_price_prompt": "💰 Price for access to all your circles in coins.\nFrom 30 to 1000.\n\nYou get 50% from each purchase.\n\n💡 Best selling profiles are priced at 30–50 {coin}.\n\n✍️ Write the price or choose a button below",`;

let newContent = content.replace(oldRu, newRu);
newContent = newContent.replace(oldEn, newEn);

fs.writeFileSync('C:\\python\\MilkGram\\bots\\krug.py', newContent, 'utf8');
console.log('Done');