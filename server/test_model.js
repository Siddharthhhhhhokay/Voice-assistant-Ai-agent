const Groq = require("groq-sdk");
require('dotenv').config({ path: '../.env' });

const groq = new Groq({ apiKey: process.env.GROQ_API_KEY });

async function testModel() {
    console.log("Testing model: openai/gpt-oss-20b");
    try {
        const completion = await groq.chat.completions.create({
            messages: [{ role: "user", content: "Test" }],
            model: "openai/gpt-oss-20b",
        });
        console.log("Success:", completion.choices[0]?.message?.content);
    } catch (error) {
        console.error("Error:", error.error?.code || error.message);
    }
}

testModel();
