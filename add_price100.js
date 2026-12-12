const fs = require('fs');

const content = fs.readFileSync('C:\\python\\MilkGram\\bots\\krug.py', 'utf8');

// Update ru section
const oldRu = `"price_30": "30 ©",
        "price_50": "50 ©",
        "btn_profile_photo": "Добавить фото",`;

const newRu = `"price_30": "30 ©",
        "price_50": "50 ©",
        "price_100": "100 ©",
        "btn_profile_photo": "Добавить фото",`;

// Update en section
const oldEn = `"price_30": "30 ©",
        "price_50": "50 ©",
    },
    "en": {`;

const newEn = `"price_30": "30 ©",
        "price_50": "50 ©",
        "price_100": "100 ©",
    },
    "en": {`;

let newContent = content.replace(oldRu, newRu);
newContent = newContent.replace(oldEn, newEn);

fs.writeFileSync('C:\\python\\MilkGram\\bots\\krug.py', newContent, 'utf8');
console.log('Done');