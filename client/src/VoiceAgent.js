// client/src/VoiceAgent.js - WITH WEATHER + EMAIL + CALENDAR
import React, { useEffect, useRef, useState } from "react";
import axios from "axios";
import { formatISO } from "date-fns";
import Calendar from "./Calendar";

const CITY_COORDINATES = {
    indore: { lat: 22.7196, lon: 75.8577 },
    mumbai: { lat: 19.076, lon: 72.8777 },
    delhi: { lat: 28.7041, lon: 77.1025 },
    bangalore: { lat: 12.9716, lon: 77.5946 },
    pune: { lat: 18.5204, lon: 73.8567 },
    jaipur: { lat: 26.9124, lon: 75.7873 },
    hyderabad: { lat: 17.385, lon: 78.4867 },
    chennai: { lat: 13.0827, lon: 80.2707 },
    kolkata: { lat: 22.5726, lon: 88.3639 },
    ahmedabad: { lat: 23.0225, lon: 72.5714 }
};

export default function VoiceAgent() {
    const [supported, setSupported] = useState(true);
    const [listening, setListening] = useState(false);
    const [messages, setMessages] = useState([]);
    const [language, setLanguage] = useState("en-IN");
    const [weatherInfo, setWeatherInfo] = useState(null);

    const [slots, setSlots] = useState({
        customerName: "",
        email: "",
        numberOfGuests: null,
        bookingDate: "",
        bookingTime: "",
        cuisinePreference: "",
        specialRequests: "",
        location: { city: "", lat: null, lon: null }
    });

    const slotsRef = useRef(slots);
    const recognitionRef = useRef(null);
    const waitingFor = useRef(null); // which slot / "confirm"
    const currentLanguage = useRef("en-IN");

    useEffect(() => {
        slotsRef.current = slots;
    }, [slots]);

    useEffect(() => {
        const SpeechRecognition =
            window.SpeechRecognition || window.webkitSpeechRecognition;
        if (!SpeechRecognition) {
            setSupported(false);
            addMessage(
                "agent",
                "Speech recognition not supported in this browser. Use Chrome."
            );
            return;
        }

        const rec = new SpeechRecognition();
        rec.lang = currentLanguage.current;
        rec.interimResults = false;
        rec.maxAlternatives = 1;

        rec.onresult = (ev) => {
            const text = ev.results[0][0].transcript;
            addMessage("user", text);
            handleUserText(text);
        };

        rec.onerror = (e) => {
            console.error("SpeechRecognition error", e);
            const errorMsg =
                currentLanguage.current === "hi-IN"
                    ? "मुझे सही से सुनाई नहीं दिया। फिर से कोशिश करें।"
                    : "I couldn't hear properly. Try again.";
            addMessage("agent", errorMsg);
            setListening(false);
        };

        rec.onend = () => {
            setListening(false);
        };

        recognitionRef.current = rec;

        const welcomeMsg =
            currentLanguage.current === "hi-IN"
                ? "नमस्ते — मैं आपकी रेस्टोरेंट बुकिंग में मदद कर सकता हूं। कुछ बोलें जैसे 'कल शाम 7 बजे इंदौर में 2 लोगों के लिए टेबल बुक करें'।"
                : "Hello — I can help you book a restaurant table. Say something like 'Book a table for 2 tomorrow at 7 pm in Indore'.";

        addMessage("agent", welcomeMsg);
        // eslint-disable-next-line react-hooks/exhaustive-deps
    }, [language]);

    function addMessage(from, text) {
        setMessages((m) => [...m, { from, text }]);
        if (from === "agent") speak(text);
    }

    function speak(text) {
        if (!("speechSynthesis" in window)) return;
        const u = new SpeechSynthesisUtterance(text);
        u.lang = currentLanguage.current;
        u.rate = 0.9;
        window.speechSynthesis.cancel();
        window.speechSynthesis.speak(u);
    }

    function switchLanguage(lang) {
        currentLanguage.current = lang;
        setLanguage(lang);

        if (recognitionRef.current) {
            recognitionRef.current.lang = lang;
        }

        const msg =
            lang === "hi-IN"
                ? "हिंदी में स्विच किया गया। अब आप हिंदी में बोल सकते हैं।"
                : "Switched to English. You can now speak in English.";

        addMessage("agent", msg);
    }

    function startListening(promptForSlot) {
        if (!recognitionRef.current) return;
        if (promptForSlot !== undefined) {
            waitingFor.current = promptForSlot;
        }
        setListening(true);
        try {
            recognitionRef.current.start();
        } catch (e) {
            console.warn("recognition start error", e);
        }
    }

    function stopListening() {
        if (!recognitionRef.current) return;
        try {
            recognitionRef.current.stop();
        } catch (e) {
            console.warn("recognition stop error", e);
        }
        setListening(false);
    }

    // --- Helpers ---

    async function fetchWeather(cityName) {
        try {
            const cityKey = cityName.toLowerCase();
            const coords = CITY_COORDINATES[cityKey];

            // DEBUG
            addMessage("agent", `DEBUG: Fetching weather for ${cityName} (${cityKey})`);

            if (!coords) {
                console.warn("No coordinates found for city:", cityName);
                addMessage("agent", `DEBUG: No coordinates found for ${cityName}`);
                return null;
            }

            const date =
                slotsRef.current.bookingDate ||
                new Date().toISOString().split("T")[0];

            const response = await axios.post("/api/weather", {
                date: date,
                lat: coords.lat,
                lon: coords.lon
            });

            addMessage("agent", `DEBUG: API Response: ${JSON.stringify(response.data)}`);

            if (response.data.weather) {
                const weather = response.data.weather;
                weather.city = cityName.charAt(0).toUpperCase() + cityName.slice(1);
                setWeatherInfo(weather);

                const isHindi = currentLanguage.current === "hi-IN";
                const msg = isHindi
                    ? `मौसम: ${weather.temp}°C, ${weather.condition}. ${response.data.reason === "indoor"
                        ? "अंदर बैठना बेहतर रहेगा।"
                        : "बाहर बैठना अच्छा रहेगा।"
                    }`
                    : `Weather: ${weather.temp}°C, ${weather.condition}. ${response.data.reason === "indoor"
                        ? "Indoor seating recommended."
                        : "Outdoor seating recommended."
                    }`;

                return { success: true, message: msg, weather };
            }
            return null;
        } catch (error) {
            console.warn("Weather fetch failed:", error);
            addMessage("agent", `DEBUG: Weather fetch failed: ${error.message}`);
            return null;
        }
    }

    function extractNumber(text) {
        const m = text.match(/\b(\d{1,2})\b/);
        if (m) return parseInt(m[1], 10);

        const wordsEn = {
            one: 1,
            two: 2,
            three: 3,
            four: 4,
            five: 5,
            six: 6,
            seven: 7,
            eight: 8,
            nine: 9,
            ten: 10
        };

        const wordsHi = {
            एक: 1,
            ek: 1,
            दो: 2,
            do: 2,
            तीन: 3,
            teen: 3,
            चार: 4,
            char: 4,
            पांच: 5,
            paanch: 5,
            panch: 5,
            छह: 6,
            chhah: 6,
            सात: 7,
            saat: 7,
            आठ: 8,
            aath: 8,
            नौ: 9,
            nau: 9,
            दस: 10,
            das: 10
        };

        const lower = text.toLowerCase();
        for (const [w, n] of Object.entries(wordsEn)) {
            if (lower.includes(w)) return n;
        }
        for (const [w, n] of Object.entries(wordsHi)) {
            if (lower.includes(w)) return n;
        }
        return null;
    }

    function extractTime(text) {
        const t = text.match(/(\d{1,2}(:\d{2})?\s*(am|pm|बजे)?)/i);
        return t ? t[1] : null;
    }

    function extractDate(text) {
        const lower = text.toLowerCase();

        if (lower.includes("tomorrow") || lower.includes("कल")) {
            const d = new Date();
            d.setDate(d.getDate() + 1);
            return formatISO(new Date(d.toDateString()));
        }
        if (lower.includes("आज") || lower.includes("aaj") || lower.includes("today")) {
            return formatISO(new Date(new Date().toDateString()));
        }
        if (lower.includes("परसों") || lower.includes("parso")) {
            const d = new Date();
            d.setDate(d.getDate() + 2);
            return formatISO(new Date(d.toDateString()));
        }

        const dm = text.match(/(\d{1,2})[\/\-\s](\d{1,2})(?:[\/\-\s](\d{2,4}))?/);
        if (dm) {
            const day = parseInt(dm[1], 10);
            const month = parseInt(dm[2], 10) - 1;
            const year = dm[3] ? parseInt(dm[3], 10) : new Date().getFullYear();
            const d = new Date(year, month, day);
            return formatISO(new Date(d.toDateString()));
        }
        return null;
    }

    function extractCity(text) {
        const cityPatterns = [
            /in ([A-Za-z ]+)/i,
            /में ([A-Za-z\u0900-\u097F ]+)/,
            /(indore|इंदौर)/i,
            /(mumbai|मुंबई)/i,
            /(delhi|दिल्ली)/i,
            /(bangalore|बैंगलोर)/i,
            /(pune|पुणे)/i,
            /(jaipur|जयपुर)/i,
            /(chennai|चेन्नई)/i,
            /(kolkata|कोलकाता)/i,
            /(hyderabad|हैदराबाद)/i,
            /(ahmedabad|अहमदाबाद)/i
        ];

        for (const pattern of cityPatterns) {
            const match = text.match(pattern);
            if (match) {
                let city = match[1] ? match[1].trim() : match[0].trim();
                if (/indore|इंदौर/i.test(city)) city = "indore";
                if (/mumbai|मुंबई/i.test(city)) city = "mumbai";
                if (/delhi|दिल्ली/i.test(city)) city = "delhi";
                if (/bangalore|बैंगलोर/i.test(city)) city = "bangalore";
                if (/pune|पुणे/i.test(city)) city = "pune";
                if (/jaipur|जयपुर/i.test(city)) city = "jaipur";
                if (/hyderabad|हैदराबाद/i.test(city)) city = "hyderabad";
                if (/chennai|चेन्नई/i.test(city)) city = "chennai";
                if (/kolkata|कोलकाता/i.test(city)) city = "kolkata";
                if (/ahmedabad|अहमदाबाद/i.test(city)) city = "ahmedabad";

                return city;
            }
        }
        return null;
    }

    async function callParseAPI(text, currentSlot = null) {
        try {
            const res = await axios.post("/api/parse", {
                text,
                currentSlot,
                language: currentLanguage.current
            });
            return res.data.parsed || null;
        } catch (e) {
            console.warn("Parse API failed:", e?.response?.data || e.message);
            return null;
        }
    }

    // --- Slot Flow ---

    async function askForNextSlot(s) {
        const isHindi = currentLanguage.current === "hi-IN";

        if (!s.customerName) {
            const msg = isHindi
                ? "बुकिंग किस नाम से करनी है?"
                : "What name should I save the booking under?";
            addMessage("agent", msg);
            startListening("customerName");
            return;
        }

        // EMAIL CHECK
        if (!s.email) {
            const msg = isHindi
                ? "आपका ईमेल क्या है? बुकिंग कन्फर्मेशन के लिए जरूरी है।"
                : "What's your email address? We'll send the booking confirmation there.";
            addMessage("agent", msg);
            startListening("email");
            return;
        }

        if (!s.numberOfGuests || s.numberOfGuests <= 0) {
            const msg = isHindi
                ? "कितने लोगों के लिए मेज बुक करनी है?"
                : "For how many guests should I book the table?";
            addMessage("agent", msg);
            startListening("numberOfGuests");
            return;
        }

        if (!s.bookingDate) {
            const msg = isHindi
                ? "किस तारीख के लिए बुकिंग करनी है?"
                : "For which date would you like to book?";
            addMessage("agent", msg);
            startListening("bookingDate");
            return;
        }

        if (!s.bookingTime) {
            const msg = isHindi
                ? "किस समय के लिए बुकिंग करनी है?"
                : "At what time should I book the table?";
            addMessage("agent", msg);
            startListening("bookingTime");
            return;
        }

        if (!s.location.city) {
            const msg = isHindi
                ? "किस शहर में रेस्टोरेंट चाहिए?"
                : "In which city should I look for a restaurant?";
            addMessage("agent", msg);
            startListening("location");
            return;
        }

        // All slots present -> confirm
        const summary = isHindi
            ? `ठीक है, ${s.customerName} — ${s.location.city} में ${s.numberOfGuests} लोगों के लिए, तारीख ${s.bookingDate}, समय ${s.bookingTime}. कन्फर्म करूं?`
            : `Got it, ${s.customerName} — a table for ${s.numberOfGuests} in ${s.location.city} on ${s.bookingDate} at ${s.bookingTime}. Should I confirm the booking?`;

        addMessage("agent", summary);
        waitingFor.current = "confirm";
    }

    async function postBooking(s) {
        const isHindi = currentLanguage.current === "hi-IN";

        const payload = {
            customerName: s.customerName,
            email: s.email, // EMAIL INCLUDED
            numberOfGuests: s.numberOfGuests || 1,
            bookingDate: s.bookingDate,
            bookingTime: s.bookingTime,
            cuisinePreference: s.cuisinePreference || "",
            specialRequests: s.specialRequests || "",
            location: s.location
        };

        const sendingMsg = isHindi
            ? "बुकिंग की जानकारी भेज रहा हूं..."
            : "Sending your booking details to the restaurant...";
        addMessage("agent", sendingMsg);

        try {
            const res = await axios.post("/api/bookings", payload);
            const successMsg = isHindi
                ? `बुकिंग पक्की हो गई। सीटिंग: ${res.data.seating}। बुकिंग ID: ${res.data.booking.bookingId}`
                : `Booking confirmed. Seating: ${res.data.seating}. Booking ID: ${res.data.booking.bookingId}`;

            addMessage("agent", successMsg);

            const emptySlots = {
                customerName: "",
                email: "",
                numberOfGuests: null,
                bookingDate: "",
                bookingTime: "",
                cuisinePreference: "",
                specialRequests: "",
                location: { city: "", lat: null, lon: null }
            };
            setSlots(emptySlots);
            setWeatherInfo(null);
        } catch (err) {
            console.error(err);
            const errorMsg = isHindi
                ? "माफ़ करें — बुकिंग नहीं हो पाई। बाद में कोशिश करें।"
                : "Sorry — I couldn't complete the booking. Try again later.";
            addMessage("agent", errorMsg);
        }
    }

    // --- Main handler ---

    async function handleUserText(text) {
        const currentSlots = slotsRef.current;
        const isHindi = currentLanguage.current === "hi-IN";
        const lowerText = text.toLowerCase();

        // 1) Weather queries
        const weatherKeywords = [
            "weather",
            "मौसम",
            "how is the weather",
            "whats the weather",
            "weather in"
        ];

        if (weatherKeywords.some((k) => lowerText.includes(k))) {
            let cityToCheck = extractCity(text) || currentSlots.location?.city;

            if (!cityToCheck) {
                const msg = isHindi
                    ? "किस शहर का मौसम जानना चाहते हैं?"
                    : "Which city's weather would you like to know?";
                addMessage("agent", msg);
                waitingFor.current = "location"; // next reply we treat as city
                return;
            }

            addMessage(
                "agent",
                isHindi ? "मौसम की जानकारी ला रहा हूं..." : "Fetching weather information..."
            );

            const weatherData = await fetchWeather(cityToCheck);
            if (weatherData) {
                addMessage("agent", weatherData.message);
            } else {
                const errorMsg = isHindi
                    ? `${cityToCheck} का मौसम नहीं मिल पाया।`
                    : `Couldn't fetch weather for ${cityToCheck}.`;
                addMessage("agent", errorMsg);
            }
            return;
        }

        // 3) Context slot handling (answers to specific questions)
        const contextSlot = waitingFor.current;
        let updatedSlots = { ...currentSlots };

        if (contextSlot === "customerName") {
            let cleanedName = text.trim();
            cleanedName = cleanedName.replace(/^\s*my name is\s+/i, "");
            cleanedName = cleanedName.replace(/^\s*mera naam\s+/i, "");
            cleanedName = cleanedName.replace(/^\s*मेरा नाम\s+/i, "");
            updatedSlots.customerName = cleanedName.trim();
            waitingFor.current = null;
        } else if (contextSlot === "email") {
            console.log("RAW EMAIL TEXT:", text);

            // Normalize common speech patterns and remove spaces
            let candidate = text.toLowerCase();

            candidate = candidate
                .replace(/\bat the rate of\b/gi, "@")
                .replace(/\bat the rate\b/gi, "@")
                .replace(/\bat rate\b/gi, "@")
                .replace(/\bat\b/gi, "@")
                .replace(/\bdot\b/gi, ".")
                .replace(/\s+/g, ""); // remove ALL spaces

            const atIndex = candidate.indexOf("@");
            const hasAt = atIndex > 0;
            const hasDotAfterAt =
                atIndex !== -1 && candidate.slice(atIndex + 1).includes(".");

            if (hasAt && hasDotAfterAt) {
                updatedSlots.email = candidate;
                waitingFor.current = null;
                const msg = isHindi
                    ? `ठीक है, आपका ईमेल ${candidate} नोट कर लिया है।`
                    : `Got it, I'll use ${candidate} as your email.`;
                addMessage("agent", msg);
            } else {
                const msg = isHindi
                    ? "यह ईमेल सही नहीं लगता। कृपया सही ईमेल दें।"
                    : "That doesn't look like a valid email. Please provide a valid email address.";
                addMessage("agent", msg);
                setSlots(updatedSlots);
                return;
            }
        } else if (contextSlot === "numberOfGuests") {
            const n = (extractNumber(text) ?? parseInt(text, 10)) || 0;
            updatedSlots.numberOfGuests = n;
            waitingFor.current = null;
        } else if (contextSlot === "bookingDate") {
            updatedSlots.bookingDate = extractDate(text) || text.trim();
            waitingFor.current = null;
        } else if (contextSlot === "bookingTime") {
            updatedSlots.bookingTime = extractTime(text) || text.trim();
            waitingFor.current = null;
        } else if (contextSlot === "location") {
            const city = extractCity(text) || text.toLowerCase().trim();
            if (city) {
                const coords = CITY_COORDINATES[city] || CITY_COORDINATES["indore"];
                updatedSlots.location = { city, lat: coords.lat, lon: coords.lon };
            }
            waitingFor.current = null;
        }

        // 4) AI parse to auto-fill anything else
        const parsed = await callParseAPI(text, contextSlot);

        if (parsed) {
            const parsedCity = parsed.city
                ? parsed.city.toLowerCase()
                : extractCity(text);

            let location = updatedSlots.location;
            if (parsedCity) {
                const coords =
                    CITY_COORDINATES[parsedCity] || CITY_COORDINATES["indore"];
                location = { city: parsedCity, lat: coords.lat, lon: coords.lon };
            }

            updatedSlots = {
                ...updatedSlots,
                customerName: parsed.customerName || updatedSlots.customerName,
                email: parsed.email || updatedSlots.email,
                numberOfGuests: parsed.numberOfGuests || updatedSlots.numberOfGuests,
                bookingDate: parsed.bookingDate || updatedSlots.bookingDate,
                bookingTime: parsed.bookingTime || updatedSlots.bookingTime,
                cuisinePreference:
                    parsed.cuisinePreference || updatedSlots.cuisinePreference,
                specialRequests:
                    parsed.specialRequests || updatedSlots.specialRequests,
                location
            };

            const msg = isHindi ? "समझ गया।" : "Got it.";
            addMessage("agent", msg);

            // If city just filled, try weather
            if (parsedCity && !currentSlots.location.city) {
                const weatherData = await fetchWeather(parsedCity);
                if (weatherData) {
                    addMessage("agent", weatherData.message);
                }
            }
        }

        setSlots(updatedSlots);
        await askForNextSlot(updatedSlots);
    }

    if (!supported) {
        return (
            <div style={{ padding: 16 }}>
                Your browser does not support speech recognition. Please use Chrome.
            </div>
        );
    }

    return (
        <div
            style={{
                border: "1px solid #eee",
                borderRadius: 8,
                padding: 16,
                maxWidth: 800,
                margin: "0 auto"
            }}
        >
            {/* Language Switcher */}
            <div
                style={{
                    marginBottom: 16,
                    display: "flex",
                    gap: 8,
                    justifyContent: "center",
                    alignItems: "center"
                }}
            >
                <span style={{ fontWeight: "bold", marginRight: 8 }}>Language:</span>
                <button
                    onClick={() => switchLanguage("en-IN")}
                    style={{
                        padding: "8px 16px",
                        fontSize: 16,
                        borderRadius: 6,
                        background: language === "en-IN" ? "#0066cc" : "#f0f0f0",
                        color: language === "en-IN" ? "white" : "black",
                        border: "none",
                        cursor: "pointer"
                    }}
                >
                    🇬🇧 English
                </button>
                <button
                    onClick={() => switchLanguage("hi-IN")}
                    style={{
                        padding: "8px 16px",
                        fontSize: 16,
                        borderRadius: 6,
                        background: language === "hi-IN" ? "#ff9933" : "#f0f0f0",
                        color: language === "hi-IN" ? "white" : "black",
                        border: "none",
                        cursor: "pointer"
                    }}
                >
                    🇮🇳 हिंदी
                </button>
            </div>

            {/* Weather Display */}
            {weatherInfo && (
                <div
                    style={{
                        marginBottom: 12,
                        padding: 12,
                        background: "#e3f2fd",
                        borderRadius: 6,
                        border: "1px solid #90caf9"
                    }}
                >
                    <strong>🌤️ {weatherInfo.city}:</strong> {weatherInfo.temp}°C,{" "}
                    {weatherInfo.condition}
                    <span style={{ marginLeft: 12, color: "#666" }}>
                        💧 {weatherInfo.precipitation * 100}% Rain Prob | 🌬️{" "}
                        {weatherInfo.windSpeed} m/s
                    </span>
                </div>
            )}

            {/* Voice Controls */}
            <div
                style={{
                    display: "flex",
                    gap: 8,
                    alignItems: "center",
                    marginBottom: 12
                }}
            >
                <button
                    onClick={() => {
                        const msg =
                            language === "hi-IN"
                                ? "सुन रहा हूं... अब बोलें।"
                                : "Listening... Speak now.";
                        addMessage("agent", msg);
                        startListening();
                    }}
                    style={{
                        padding: "10px 16px",
                        fontSize: 16,
                        borderRadius: 6,
                        background: listening ? "#ff4444" : "#00cc66",
                        color: "white",
                        border: "none",
                        cursor: "pointer",
                        fontWeight: "bold"
                    }}
                    disabled={listening}
                >
                    🎤{" "}
                    {listening
                        ? language === "hi-IN"
                            ? "सुन रहा हूं..."
                            : "Listening..."
                        : language === "hi-IN"
                            ? "बोलना शुरू करें"
                            : "Start Speaking"}
                </button>

                <button
                    onClick={stopListening}
                    style={{
                        padding: "10px 16px",
                        fontSize: 16,
                        borderRadius: 6,
                        background: "#cc0000",
                        color: "white",
                        border: "none",
                        cursor: "pointer"
                    }}
                    disabled={!listening}
                >
                    ⏹ {language === "hi-IN" ? "रुकें" : "Stop"}
                </button>

                <div
                    style={{
                        marginLeft: "auto",
                        color: "#666",
                        fontWeight: "bold"
                    }}
                >
                    {listening ? (
                        <span style={{ color: "#cc0000" }}>
                            ● {language === "hi-IN" ? "सुन रहा हूं" : "Listening"}
                        </span>
                    ) : (
                        <span>{language === "hi-IN" ? "रुका हुआ" : "Idle"}</span>
                    )}
                </div>
            </div>

            {/* Messages */}
            <div
                style={{
                    maxHeight: 320,
                    overflow: "auto",
                    padding: 12,
                    background: "#fafafa",
                    borderRadius: 6,
                    border: "1px solid #e0e0e0"
                }}
            >
                {messages.map((m, i) => (
                    <div
                        key={i}
                        style={{
                            margin: "8px 0",
                            padding: "8px 12px",
                            borderRadius: 8,
                            background: m.from === "agent" ? "#e3f2fd" : "#fff3e0",
                            color: "#111"
                        }}
                    >
                        <b
                            style={{
                                color: m.from === "agent" ? "#1976d2" : "#f57c00"
                            }}
                        >
                            {m.from === "agent" ? "🤖 Agent:" : "👤 You:"}
                        </b>{" "}
                        {m.text}
                    </div>
                ))}
            </div>

            {/* Debug Input */}
            <div
                style={{
                    marginTop: 12,
                    borderTop: "1px solid #eee",
                    paddingTop: 12
                }}

            >
                <h4>
                    {language === "hi-IN"
                        ? "डीबग: बोलने की बजाय टाइप करें"
                        : "Debug: Type instead of Speak"}
                </h4>
                <small style={{ color: "#666" }}>
                    {language === "hi-IN"
                        ? "उदाहरण: 'इंदौर का मौसम कैसा है?', 'कल शाम 7 बजे 2 लोगों के लिए'"
                        : "Try: 'What's the weather in Indore?', 'Book table for 2 tomorrow at 7pm'"}
                </small>
                <div style={{ display: "flex", gap: 8, marginTop: 8 }}>
                    <input
                        id="debug-input"
                        placeholder={
                            language === "hi-IN"
                                ? "आप जो कहना चाहते हैं वो टाइप करें..."
                                : "Type what you would say..."
                        }
                        style={{ flex: 1, padding: 8, fontSize: 14, borderRadius: 4 }}
                        onKeyDown={(e) => {
                            if (e.key === "Enter") {
                                addMessage("user", e.target.value);
                                handleUserText(e.target.value);
                                e.target.value = "";
                            }
                        }}
                    />
                    <button
                        onClick={() => {
                            const input = document.getElementById("debug-input");
                            if (input && input.value) {
                                addMessage("user", input.value);
                                handleUserText(input.value);
                                input.value = "";
                            }
                        }}
                        style={{ padding: "8px 16px", borderRadius: 4 }}
                    >
                        {language === "hi-IN" ? "भेजें" : "Send"}
                    </button>
                </div>
            </div>

            {/* Calendar Component */}
            <div
                style={{
                    marginTop: 12,
                    borderTop: "1px solid #eee",
                    paddingTop: 12
                }}
            >
                <h4>
                    {language === "hi-IN"
                        ? "📅 उपलब्ध तारीखें देखें"
                        : "📅 View Available Dates"}
                </h4>
                <Calendar
                    onSelectDate={(date) => {
                        setSlots((s) => ({ ...s, bookingDate: date }));
                        const msg =
                            language === "hi-IN"
                                ? `तारीख ${date} चुनी गई`
                                : `Selected date: ${date}`;
                        addMessage("agent", msg);
                    }}
                    language={language}
                />
            </div>

            {/* Manual Form */}
            <div
                style={{
                    marginTop: 12,
                    borderTop: "1px solid #eee",
                    paddingTop: 12
                }}
            >
                <h4>
                    {language === "hi-IN"
                        ? "मैनुअल बुकिंग (त्वरित परीक्षण)"
                        : "Manual Booking (Quick Test)"}
                </h4>
                <BookingForm
                    slots={slots}
                    setSlots={setSlots}
                    onSend={() => postBooking(slots)}
                    language={language}
                />
            </div>
        </div>
    );
}

// Separate BookingForm component
function BookingForm({ slots, setSlots, onSend, language }) {
    const isHindi = language === "hi-IN";

    return (
        <div style={{ marginTop: 8, display: "grid", gap: 8 }}>
            <input
                placeholder={isHindi ? "नाम" : "Name"}
                value={slots.customerName}
                onChange={(e) =>
                    setSlots((s) => ({ ...s, customerName: e.target.value }))
                }
                style={{ padding: 8, borderRadius: 4 }}
            />

            {/* EMAIL INPUT */}
            <input
                placeholder={isHindi ? "ईमेल" : "Email"}
                type="email"
                value={slots.email}
                onChange={(e) => setSlots((s) => ({ ...s, email: e.target.value }))}
                style={{ padding: 8, borderRadius: 4 }}
            />

            <input
                placeholder={isHindi ? "मेहमानों की संख्या" : "Number of Guests"}
                type="number"
                value={slots.numberOfGuests || ""}
                onChange={(e) =>
                    setSlots((s) => ({
                        ...s,
                        numberOfGuests: parseInt(e.target.value || 0, 10)
                    }))
                }
                style={{ padding: 8, borderRadius: 4 }}
            />

            <input
                placeholder={isHindi ? "तारीख (YYYY-MM-DD)" : "Date (YYYY-MM-DD)"}
                value={slots.bookingDate}
                onChange={(e) => {
                    const input = e.target.value;
                    const lower = input.toLowerCase();
                    let parsedDate = input;

                    if (lower.includes("tomorrow") || lower.includes("कल")) {
                        const d = new Date();
                        d.setDate(d.getDate() + 1);
                        parsedDate = d.toISOString().split("T")[0];
                    } else if (
                        lower.includes("today") ||
                        lower.includes("आज") ||
                        lower.includes("aaj")
                    ) {
                        parsedDate = new Date().toISOString().split("T")[0];
                    } else if (lower.includes("परसों") || lower.includes("parso")) {
                        const d = new Date();
                        d.setDate(d.getDate() + 2);
                        parsedDate = d.toISOString().split("T")[0];
                    }

                    setSlots((s) => ({ ...s, bookingDate: parsedDate }));
                }}
                style={{ padding: 8, borderRadius: 4 }}
            />

            <input
                placeholder={isHindi ? "समय (HH:MM)" : "Time (HH:MM)"}
                value={slots.bookingTime}
                onChange={(e) =>
                    setSlots((s) => ({ ...s, bookingTime: e.target.value }))
                }
                style={{ padding: 8, borderRadius: 4 }}
            />

            <input
                placeholder={isHindi ? "शहर" : "City"}
                value={slots.location.city}
                onChange={(e) => {
                    const cityKey = e.target.value.toLowerCase().trim();
                    const coords =
                        CITY_COORDINATES[cityKey] || CITY_COORDINATES["indore"];
                    setSlots((s) => ({
                        ...s,
                        location: {
                            city: e.target.value,
                            lat: coords.lat,
                            lon: coords.lon
                        }
                    }));
                }}
                style={{ padding: 8, borderRadius: 4 }}
            />

            <button
                onClick={() => onSend()}
                style={{
                    padding: "10px",
                    background: "#00cc66",
                    color: "white",
                    border: "none",
                    borderRadius: 4,
                    cursor: "pointer",
                    fontWeight: "bold"
                }}
            >
                {isHindi ? "बुकिंग भेजें" : "Send Booking"}
            </button>
        </div>
    );
}
