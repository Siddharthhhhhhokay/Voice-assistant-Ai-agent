const Groq = require("groq-sdk");
const fs = require('fs');
const path = require('path');
require('dotenv').config({ path: path.resolve(__dirname, '../.env') });

const loadedKey = process.env.GROQ_API_KEY;
const hardcodedKey = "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";

console.log("--- Loaded Key ---");
console.log(`Value: '${loadedKey}'`);
console.log(`Length: ${loadedKey ? loadedKey.length : 0}`);
if (loadedKey) {
    process.stdout.write("Codes: ");
    for (let i = 0; i < loadedKey.length; i++) {
        process.stdout.write(`${loadedKey.charCodeAt(i)} `);
    }
    console.log("\n");
}

console.log("--- Hardcoded Key ---");
console.log(`Value: '${hardcodedKey}'`);
console.log(`Length: ${hardcodedKey.length}`);
process.stdout.write("Codes: ");
for (let i = 0; i < hardcodedKey.length; i++) {
    process.stdout.write(`${hardcodedKey.charCodeAt(i)} `);
}
console.log("\n");

console.log(`Match? ${loadedKey === hardcodedKey}`);

const groq = new Groq({ apiKey: hardcodedKey });

async function test() {
    console.log("Testing connection with HARDCODED key...");
    try {
        await groq.chat.completions.create({
            messages: [{ role: "user", content: "Hi" }],
            model: "llama-3.3-70b-versatile",
        });
        console.log("Success: Connection established.");
    } catch (e) {
        console.error("Error:", e.error?.code || e.message);
    }
}
test();
