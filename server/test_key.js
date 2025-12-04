const Groq = require("groq-sdk");
require('dotenv').config({ path: '../.env' });

console.log("Key:", process.env.GROQ_API_KEY);

const groq = new Groq({ apiKey: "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" });

async function test() {
    try {
        await groq.chat.completions.create({
            messages: [{ role: "user", content: "Hi" }],
            model: "llama-3.3-70b-versatile",
        });
        console.log("Success");
    } catch (e) {
        console.error("Error:", e.error?.code || e.message);
    }
}
test();
