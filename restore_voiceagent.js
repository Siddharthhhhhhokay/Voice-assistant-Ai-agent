const fs = require('fs');
const path = require('path');

// This script will restore VoiceAgent.js from the corrupted version
// by removing the corrupted section and regenerating proper code structure

const filePath = path.join(__dirname, '../client/src/VoiceAgent_corrupted.js');
const outputPath = path.join(__dirname, '../client/src/VoiceAgent.js');

// Read corrupted file
let content = fs.readFileSync(filePath, 'utf8');

// The corruption is in lines 422-454 where booking logic got mixed with parsing logic
// We need to remove this section and replace with proper code

// Find the problematic section
const corruptedSection = `            if (contextSlot) {
                waitingFor.current = null;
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

// The correct replacement
const correctSection = `            if (contextSlot) {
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
                    addMessage("agent",`;

try {
    content = content.replace(corruptedSection, correctSection);

    fs.writeFileSync(outputPath, content, 'utf8');
    console.log('✅ VoiceAgent.js has been restored!');
} catch (error) {
    console.error('❌ Error restoring file:', error.message);
    process.exit(1);
}
