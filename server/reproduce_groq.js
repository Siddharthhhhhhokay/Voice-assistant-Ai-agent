const Groq = require("groq-sdk");
require('dotenv').config({ path: '../.env' });

const groq = new Groq({ apiKey: process.env.GROQ_API_KEY });

async function testGroq() {
    console.log("Testing Groq API...");
    console.log("API Key present:", !!process.env.GROQ_API_KEY);
    try {
        const completion = await groq.chat.completions.create({
            messages: [
                { role: "user", content: "Hello, say test." }
            ],
            model: "llama-3.3-70b-versatile",
        });
        console.log("Response:", completion.choices[0]?.message?.content);
    } catch (error) {
        console.error("Groq Error:", error);
    }
}

testGroq();
