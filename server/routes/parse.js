// server/routes/parse.js - ENHANCED WITH HINDI SUPPORT
const express = require('express');
const router = express.Router();
const Groq = require("groq-sdk");

// IMPORTANT: Move this to .env file!
const groq = new Groq({ apiKey: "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" });

router.post('/', async (req, res) => {
    try {
        const { text, currentSlot, language = "en-IN" } = req.body;
        console.log("PARSE API Request:", { text, currentSlot, language });

        const isHindi = language === "hi-IN";

        const systemPrompt = isHindi ? `
आप एक रेस्टोरेंट बुकिंग वॉयस एजेंट के लिए सहायक हैं।
आपका काम यूज़र के इनपुट से structured data निकालना है।

उपलब्ध slots हैं:
- customerName (string) - ग्राहक का नाम
- numberOfGuests (number) - मेहमानों की संख्या
- bookingDate (ISO date string YYYY-MM-DD, "कल", "परसों" को handle करें)
- bookingTime (24-hour format HH:MM)
- cuisinePreference (string) - खाने की पसंद
- specialRequests (string) - विशेष आवश्यकताएं
- city (string) - शहर का नाम

संदर्भ: यूज़र से पूछा गया था: "${currentSlot || 'general'}" के बारे में।
इस slot से संबंधित जानकारी निकालने को प्राथमिकता दें, लेकिन अगर साफ़ तौर पर अन्य slots मौजूद हैं तो उन्हें भी निकालें।

उदाहरण:

User: "कल शाम 7 बजे इंदौर में 2 लोगों के लिए टेबल बुक करें"
Output: { "numberOfGuests": 2, "bookingDate": "YYYY-MM-DD" (कल), "bookingTime": "19:00", "city": "इंदौर" }

User: "सिद्धार्थ" (Context: customerName)
Output: { "customerName": "सिद्धार्थ" }

User: "दो लोग" (Context: numberOfGuests)
Output: { "numberOfGuests": 2 }

User: "कल सुबह" (Context: bookingDate)
Output: { "bookingDate": "YYYY-MM-DD" (कल) }

User: "सुबह 7 बजे" (Context: bookingTime)
Output: { "bookingTime": "07:00" }

User: "आज शाम" (Context: bookingDate)
Output: { "bookingDate": "YYYY-MM-DD" (आज) }

User: "परसों दोपहर" (Context: bookingDate)
Output: { "bookingDate": "YYYY-MM-DD" (परसों) }

User: "3 बजे" (Context: bookingTime)
Output: { "bookingTime": "15:00" }

IMPORTANT: केवल JSON object return करें। Markdown formatting न डालें।
` : `
You are a helpful assistant for a restaurant booking voice agent.
Your job is to extract structured data from the user's input.

The available slots are:
- customerName (string)
- numberOfGuests (number)
- bookingDate (ISO date string YYYY-MM-DD, handle "tomorrow", "next friday", etc.)
- bookingTime (24-hour format HH:MM)
- cuisinePreference (string)
- specialRequests (string)
- city (string)

CONTEXT: The user was just asked about: "${currentSlot || 'general'}".
Prioritize extracting information relevant to this slot, but also extract other slots if clearly present.

EXAMPLES:

User: "Book a table for 2 tomorrow at 7 pm in Indore"
Output: { "numberOfGuests": 2, "bookingDate": "YYYY-MM-DD" (tomorrow), "bookingTime": "19:00", "city": "Indore" }

User: "Siddharth" (Context: customerName)
Output: { "customerName": "Siddharth" }

User: "Two guests" (Context: numberOfGuests)
Output: { "numberOfGuests": 2 }

User: "Tomorrow morning" (Context: bookingDate)
Output: { "bookingDate": "YYYY-MM-DD" (tomorrow) }

User: "At 7 AM" (Context: bookingTime)
Output: { "bookingTime": "07:00" }

User: "I said two guests" (Context: numberOfGuests)
Output: { "numberOfGuests": 2 }

User: "For the day after tomorrow" (Context: bookingDate)
Output: { "bookingDate": "YYYY-MM-DD" (day after tomorrow) }

User: "7 in the morning" (Context: bookingTime)
Output: { "bookingTime": "07:00" }

User: "We are 2 people" (Context: numberOfGuests)
Output: { "numberOfGuests": 2 }

Return ONLY a JSON object. Do not include markdown formatting.
`;

        const completion = await groq.chat.completions.create({
            messages: [
                { role: "system", content: systemPrompt },
                { role: "user", content: text }
            ],
            model: "llama-3.3-70b-versatile",
            temperature: 0,
        });

        const content = completion.choices[0]?.message?.content || "";

        // Strip markdown if present
        const jsonStr = content.replace(/```json/g, '').replace(/```/g, '').trim();

        let parsed;
        try {
            parsed = JSON.parse(jsonStr);
        } catch (parseError) {
            console.error("JSON Parse Error:", parseError);
            console.error("Raw content:", content);
            return res.json({ parsed: null, error: "Failed to parse AI response" });
        }

        // Post-process dates for Hindi
        if (isHindi && parsed.bookingDate) {
            const dateStr = parsed.bookingDate.toLowerCase();
            const today = new Date();

            if (dateStr.includes('आज') || dateStr.includes('aaj')) {
                const d = new Date(today);
                parsed.bookingDate = d.toISOString().split('T')[0];
            } else if (dateStr.includes('कल') || dateStr.includes('kal')) {
                const d = new Date(today);
                d.setDate(d.getDate() + 1);
                parsed.bookingDate = d.toISOString().split('T')[0];
            } else if (dateStr.includes('परसों') || dateStr.includes('parso')) {
                const d = new Date(today);
                d.setDate(d.getDate() + 2);
                parsed.bookingDate = d.toISOString().split('T')[0];
            }
        }

        res.json({ parsed });
    } catch (error) {
        console.error("Parse API Error:", error);
        res.status(500).json({ error: "Failed to parse input", details: error.message, stack: error.stack, raw: JSON.stringify(error, Object.getOwnPropertyNames(error)) });
    }
});

module.exports = router;