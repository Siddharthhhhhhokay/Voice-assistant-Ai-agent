const axios = require('axios');

const baseUrl = 'http://localhost:4000/api';

async function verifyFlow() {
    console.log("Verifying API Flow...");

    // 1. Parse Request
    console.log("\nTesting /api/parse...");
    try {
        const parseResponse = await axios.post(`${baseUrl}/parse`, {
            text: "Book a table for 2 tomorrow at 7 pm in Indore",
            currentSlot: "general"
        });
        console.log("Parse Response:", JSON.stringify(parseResponse.data.parsed, null, 2));
    } catch (error) {
        console.error("Parse Request Failed:", error.message);
        if (error.response) console.error("Data:", error.response.data);
    }

    // 2. AI Request
    console.log("\nTesting /api/ai...");
    try {
        const aiResponse = await axios.post(`${baseUrl}/ai`, {
            messages: [
                { role: "system", content: "You are a helpful assistant." },
                { role: "user", content: "Confirm booking for Siddharth, 2 people, tomorrow at 7 PM in Indore." }
            ]
        });
        console.log("AI Response:", aiResponse.data.reply);
    } catch (error) {
        console.error("AI Request Failed:", error.message);
        if (error.response) console.error("Data:", error.response.data);
    }
}

verifyFlow();
