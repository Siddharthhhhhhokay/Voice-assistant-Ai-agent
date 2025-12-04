const axios = require('axios');

async function testBooking() {
    try {
        const response = await axios.post('http://localhost:4000/api/bookings', {
            customerName: "Alice",
            numberOfGuests: 3,
            bookingDate: "2025-12-25",
            bookingTime: "19:30",
            cuisinePreference: "Italian",
            specialRequests: "Window seat",
            location: { city: "Indore", lat: 22.7196, lon: 75.8577 }
        });
        console.log('Success:', response.data);
    } catch (error) {
        console.error('Error:', error.response ? error.response.data : error.message);
    }
}

testBooking();
