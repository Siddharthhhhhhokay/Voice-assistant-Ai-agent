const axios = require('axios');

async function testBooking() {
    try {
        console.log("Testing Booking API...");

        const bookingData = {
            customerName: "Test User",
            email: "test@example.com",
            numberOfGuests: 2,
            bookingDate: "2025-12-05",
            bookingTime: "19:00",
            cuisinePreference: "Indian",
            specialRequests: "Window seat",
            location: {
                city: "Indore",
                lat: 22.7196,
                lon: 75.8577
            }
        };

        const response = await axios.post('http://localhost:4000/api/bookings', bookingData);
        console.log("\nBooking Response:", JSON.stringify(response.data, null, 2));
        console.log("\n✅ Booking successful!");

    } catch (error) {
        console.error("\n❌ Booking failed!");
        console.error("Error:", error.message);
        if (error.response) {
            console.error("Status:", error.response.status);
            console.error("Response:", error.response.data);
        }
    }
}

testBooking();
