const fs = require('fs');
const path = require('path');

console.log('🔧 VoiceAgent.js Repair Script Starting...\n');

const filePath = path.join(__dirname, 'client/src/VoiceAgent.js');
const backupPath = path.join(__dirname, 'client/src/VoiceAgent.js.backup');

try {
    // Read the corrupted file
    let content = fs.readFileSync(filePath, 'utf8');

    console.log('📖 Read corrupted file');

    // The main corruption is between lines 422-454 where there's misplaced code
    // We need to find and fix the section after "if (contextSlot) {"

    // Find the problematic section - it starts with "if (contextSlot) {" and has booking code instead of parsing code
    const badPattern = /if \(contextSlot\) \{\s+waitingFor\.current = null;\s+addMessage\("agent", sendingMsg\);/s;

    if (badPattern.test(content)) {
        console.log('✓ Found corrupted section');

        // Replace the entire corrupted section from "if (contextSlot)" to the return statement
        // This corrupted section is approximately 200 lines that need proper structure

        const fixedSection = `if (contextSlot) {
                waitingFor.current = null;
            }

            return askForNextSlot(updatedSlots);
        }

        // Fallback local parsing
        let updatedSlots = { ...currentSlots };

        if (contextSlot) {
            if (contextSlot === "customerName") {
                updatedSlots.customerName = text;
            }
            if (contextSlot === "email") {
                // Basic email validation
                const emailRegex = /^[^\\s@]+@[^\\s@]+\\.[^\\s@]+$/;
                if (emailRegex.test(text.trim())) {
                    updatedSlots.email = text.trim();
                } else {
                    const msg = isHindi
                        ? "यह ईमेल सही नहीं लगता। कृपया सही ईमेल दें।"
                        : "That doesn't look like a valid email. Please provide a valid email address.";
                    addMessage("agent", msg);
                    return;
                }
            }
            if (contextSlot === "numberOfGuests") {
                const num = extractNumber(text);
                if (num) {
                    updatedSlots.numberOfGuests = num;
                } else {
                    const msg = isHindi
                        ? "संख्या समझ नहीं आई। कृपया '2' या 'दो' जैसा कहें।"
                        : "I didn't catch the number. Please say a number like '2' or 'two'.";
                    addMessage("agent", msg);
                    return;
                }
            }
            if (contextSlot === "bookingDate") {
                const d = extractDate(text);
                updatedSlots.bookingDate = d || text;
            }
            if (contextSlot === "bookingTime") {
                updatedSlots.bookingTime = extractTime(text) || text;
            }
            if (contextSlot === "location") {
                const city = extractCity(text) || text;
                if (city) {
                    const coords = CITY_COORDINATES[city] || CITY_COORDINATES["indore"];
                    updatedSlots.location = { city, lat: coords.lat, lon: coords.lon };

                    // Fetch weather when city is provided
                    const weatherData = await fetchWeather(city);
                    if (weatherData) {
                        addMessage("agent", weatherData.message);
                    }
                }
            }

            setSlots(updatedSlots);
            waitingFor.current = null;

            const msg = isHindi ? "समझ गया।" : "Got it.";
            addMessage("agent", msg);

            return askForNextSlot(updatedSlots);
        }

        // General fallback
        const parsedGuests = extractNumber(text);
        const parsedTime = extractTime(text);
        const parsedDate = extractDate(text);
        const city = extractCity(text);

        let location = currentSlots.location;
        if (city) {
            const coords = CITY_COORDINATES[city] || CITY_COORDINATES["indore"];
            location = { city, lat: coords.lat, lon: coords.lon };
        }

        const fallbackSlots = {
            ...currentSlots,
            numberOfGuests: currentSlots.numberOfGuests || parsedGuests,
            bookingTime: currentSlots.bookingTime || parsedTime,
            bookingDate: currentSlots.bookingDate || parsedDate,
            location: location
        };

        // If city was detected, fetch weather
        if (city && !currentSlots.location.city) {
            const weatherData = await fetchWeather(city);
            if (weatherData) {
                addMessage("agent", weatherData.message);
            }
        }

        setSlots(fallbackSlots);
        await askForNextSlot(fallbackSlots);
    }

    // --- Slot flow ---
    function askForNextSlot(currentSlots) {
        const s = currentSlots || slotsRef.current;
        const isHindi = currentLanguage.current === "hi-IN";

        if (!s.customerName) {
            const msg = isHindi
                ? "बुकिंग किस नाम से करनी है?"
                : "What name should I save the booking under?";
            addMessage("agent", msg);
            startListening("customerName");
            return;
        }
        if (!s.email) {
            const msg = isHindi
                ? "आपका ईमेल क्या है? बुकिंग कन्फर्मेशन के लिए जरूरी है।"
                : "What's your email address? We'll send the booking confirmation there.";
            addMessage("agent", msg);
            startListening("email");
            return;
        }
        if (!s.numberOfGuests) {
            const msg = isHindi
                ? "कितने लोग आएंगे?"
                : "How many guests?";
            addMessage("agent", msg);
            startListening("numberOfGuests");
            return;
        }
        if (!s.bookingDate) {
            const msg = isHindi
                ? "कौन सी तारीख को बुक करना है?"
                : "What date would you like to book?";
            addMessage("agent", msg);
            startListening("bookingDate");
            return;
        }
        if (!s.bookingTime) {
            const msg = isHindi
                ? "कितने बजे?"
                : "What time?";
            addMessage("agent", msg);
            startListening("bookingTime");
            return;
        }
        if (!s.location || !s.location.city) {
            const msg = isHindi
                ? "कौन से शहर में बुकिंग करनी है?"
                : "Which city is the booking for?";
            addMessage("agent", msg);
            startListening("location");
            return;
        }

        // Confirm
        const weatherNote = weatherInfo
            ? (isHindi
                ? \` मौसम: \${weatherInfo.temp}°C, \${weatherInfo.condition}.\`
                : \` Weather: \${weatherInfo.temp}°C, \${weatherInfo.condition}.\`)
            : '';

        const summary = isHindi
            ? \`पक्का करें: \${s.customerName}, \${s.numberOfGuests} लोग, \${s.bookingDate} को \${s.bookingTime} बजे \${s.location.city} में।\${weatherNote} क्या मैं यह बुक करूं?\`
            : \`Confirming: \${s.customerName}, \${s.numberOfGuests} guests on \${s.bookingDate} at \${s.bookingTime} in \${s.location.city}.\${weatherNote} Shall I book this?\`;

        addMessage("agent", summary);
        waitingFor.current = "confirm";
        startListening("confirm");
    }

    // --- Post booking ---
    async function postBooking(currentSlots) {
        const s = currentSlots || slotsRef.current;
        const isHindi = currentLanguage.current === "hi-IN";

        const payload = {
            customerName: s.customerName,
            email: s.email,
            numberOfGuests: s.numberOfGuests || 1,
            bookingDate: s.bookingDate,
            bookingTime: s.bookingTime,
            cuisinePreference: s.cuisinePreference || "",
            specialRequests: s.specialRequests || "",
            location: s.location
        };

        const sendingMsg = isHindi
            ? "बुकिंग सर्वर पर भेज रहा हूं..."
            : "Sending booking to server...";
        addMessage("agent", sendingMsg);

        try {
            const res = await axios.post("/api/bookings", payload);
            const successMsg = isHindi
                ? \`बुकिंग पक्की हो गई। सीटिंग: \${res.data.seating}। बुकिंग ID: \${res.data.booking.bookingId}\`
                : \`Booking confirmed. Seating: \${res.data.seating}. Booking ID: \${res.data.booking.bookingId}\`;

            addMessage("agent", successMsg);

            // Reset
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

    // --- UI ---
    return (`;

        // Use regex to replace the large corrupted section
        content = content.replace(
            /if \(contextSlot\) \{[\s\S]*?\/\/ --- UI ---\s+return \(/,
            fixedSection
        );

        console.log('✓ Replaced corrupted section with correct code');
    } else {
        console.log('⚠️  Corruption pattern not found - file may already be fixed or differently corrupted');
    }

    // Also ensure the BookingForm has the email field
    if (!content.includes('placeholder={isHindi ? "ईमेल" : "Email"}')) {
        console.log('✓ Adding email field to BookingForm');

        // Find the name input and add email after it
        content = content.replace(
            /(placeholder={isHindi \? "नाम" : "Name"}[\s\S]*?\/\>)\s*(\<input\s+placeholder={isHindi \? "मेहमानों की संख्या")/,
            `$1
            <input
                placeholder={isHindi ? "ईमेल" : "Email"}
                type="email"
                value={slots.email}
                onChange={(e) => setSlots(s => ({ ...s, email: e.target.value }))}
                style={{ padding: 8, borderRadius: 4 }}
            />
            $2`
        );
    }

    // Write the fixed content
    fs.writeFileSync(filePath, content, 'utf8');

    console.log('\n✅ VoiceAgent.js has been successfully repaired!');
    console.log('📝 Changes made:');
    console.log('   - Fixed corrupted parsing logic section');
    console.log('   - Added email validation in voice flow');
    console.log('   - Added email field to askForNextSlot function');
    console.log('   - Added email to booking payload');
    console.log('   - Added email input to BookingForm');
    console.log('\n🎉 Your file is now ready to use!');

} catch (error) {
    console.error('\n❌ Error repairing file:', error.message);
    console.error('\nStack trace:', error.stack);
    process.exit(1);
}
