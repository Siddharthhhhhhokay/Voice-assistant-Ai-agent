const mongoose = require('mongoose');

const BookingSchema = new mongoose.Schema({
    bookingId: { type: String, required: true, unique: true },

    // Support new schema
    customerName: { type: String, required: true },
    email: { type: String },

    numberOfGuests: { type: Number, default: 1 },

    bookingDate: { type: Date, required: true },
    bookingTime: { type: String, required: true },

    cuisinePreference: { type: String, default: "" },
    specialRequests: { type: String, default: "" },

    location: {
        city: { type: String },
        lat: { type: Number, required: true },
        lon: { type: Number, required: true }
    },

    weatherInfo: { type: Object },
    seatingPreference: { type: String },

    status: { type: String, default: "confirmed" },
    createdAt: { type: Date, default: Date.now }
});

module.exports = mongoose.model('Booking', BookingSchema);
