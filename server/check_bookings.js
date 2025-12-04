const mongoose = require('mongoose');
const Booking = require('./models/Booking');
require('dotenv').config({ path: '../.env' });

const MONGO_URI = "mongodb+srv://siddharth_db:KHUSHIPATEL@vaiuaiagent.fvxn1ee.mongodb.net/vaiu_db?retryWrites=true&w=majority&appName=vaiuaiagent";

mongoose.connect(MONGO_URI)
    .then(async () => {
        console.log("Connected to DB");

        const start = new Date("2025-12-05T00:00:00.000Z");
        const end = new Date("2025-12-05T23:59:59.999Z");

        const bookings = await Booking.find({
            bookingDate: { $gte: start, $lte: end }
        });

        console.log(`Found ${bookings.length} bookings for Dec 5th:`);
        bookings.forEach(b => {
            console.log(`- Time: ${b.bookingTime}, Guests: ${b.numberOfGuests}, Status: ${b.status}`);
        });

        process.exit();
    })
    .catch(err => {
        console.error(err);
        process.exit(1);
    });
