const express = require('express');
const router = express.Router();
const Groq = require("groq-sdk");

const groq = new Groq({ apiKey: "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" });

router.post('/', async (req, res) => {
    try {
        const { messages } = req.body;
        console.log("AI API Request:", messages);

        const completion = await groq.chat.completions.create({
            messages: messages,
            model: "llama-3.3-70b-versatile",
        });

        const reply = completion.choices[0]?.message?.content || "";

        console.log("AI API Reply:", reply);
        res.json({ reply });
    } catch (error) {
        console.error("AI API Error:", error);
        res.status(500).json({ error: "Failed to generate response" });
    }
});

module.exports = router;
