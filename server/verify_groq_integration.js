const Groq = require("groq-sdk");
require('dotenv').config({ path: '../.env' });

const groq = new Groq({ apiKey: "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" });

async function verifyGroq() {
    console.log("Verifying Groq Integration...");
    console.log("Model: llama-3.3-70b-versatile");

    try {
        // Test 1: Simple Chat (AI Route Logic)
        console.log("\nTest 1: Simple Chat (AI Route Logic)");
        const chatCompletion = await groq.chat.completions.create({
            messages: [{ role: "user", content: "Say 'AI OK'" }],
            model: "llama-3.3-70b-versatile",
        });
        console.log("AI Output:", chatCompletion.choices[0]?.message?.content);

        // Test 2: JSON Parsing (Parse Route Logic)
        console.log("\nTest 2: JSON Parsing (Parse Route Logic)");
        const systemPrompt = `Return ONLY a JSON object with { "status": "Parse OK" }. Do not include markdown.`;
        const parseCompletion = await groq.chat.completions.create({
            messages: [
                { role: "system", content: systemPrompt },
                { role: "user", content: "Test" }
            ],
            model: "llama-3.3-70b-versatile",
            temperature: 0,
        });
        const content = parseCompletion.choices[0]?.message?.content;
        console.log("Parse Raw Output:", content);

        const jsonStr = content.replace(/```json/g, '').replace(/```/g, '').trim();
        const parsed = JSON.parse(jsonStr);
        console.log("Parse JSON Output:", parsed);

    } catch (error) {
        console.error("Verification Failed:", error);
    }
}

verifyGroq();
