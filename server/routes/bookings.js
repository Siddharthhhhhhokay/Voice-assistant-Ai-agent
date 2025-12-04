const router = require('express').Router();
const Booking = require('../models/Booking');
const { getForecastForCoords, decideSeating } = require('../utils/weather');
const { sendBookingConfirmation, sendUnavailableNotification, sendBookingNotificationToOwner } = require('../utils/emailService');
const { v4: uuidv4 } = require('uuid');

// Configuration for booking limits
const MAX_BOOKINGS_PER_SLOT = 5;
const MAX_BOOKINGS_PER_DAY = 10; // New daily limit

/**
 * GET all bookings
 */
router.get('/', async (req, res) => {
    try {
        const bookings = await Booking.find().sort({ createdAt: -1 });
        res.json(bookings);
    } catch (err) {
        res.status(500).json({ message: err.message });
    }
});

/**
 * GET available dates for a specific month
 */
router.get('/availability/:year/:month', async (req, res) => {
    try {
        const { year, month } = req.params;

        // Get first and last day of the month
        const startDate = new Date(year, month - 1, 1);
        const endDate = new Date(year, month, 0);

        // Get all bookings for this month
        const bookings = await Booking.find({
            bookingDate: {
                $gte: startDate,
                $lte: endDate
            },
            status: { $ne: 'cancelled' }
        });

        // Count bookings per day and time slot
        const availabilityMap = {};
        const daysInMonth = endDate.getDate();

        // Initialize all dates as available
        for (let day = 1; day <= daysInMonth; day++) {
            const dateStr = new Date(year, month - 1, day).toISOString().split('T')[0];
            availabilityMap[dateStr] = {
                date: dateStr,
                slots: {},
                totalBookings: 0
            };
        }

        // Count bookings
        bookings.forEach(booking => {
            const dateStr = booking.bookingDate.toISOString().split('T')[0];
            const timeSlot = booking.bookingTime;

            if (availabilityMap[dateStr]) {
                if (!availabilityMap[dateStr].slots[timeSlot]) {
                    availabilityMap[dateStr].slots[timeSlot] = 0;
                }
                availabilityMap[dateStr].slots[timeSlot]++;
                availabilityMap[dateStr].totalBookings++;
            }
        });

        // Determine availability status for each date
        const availability = Object.values(availabilityMap).map(day => {
            // Check if any specific slot is full
            const isSlotFull = Object.values(day.slots).some(count => count >= MAX_BOOKINGS_PER_SLOT);

            // Check if the daily limit is reached
            const isDayFull = day.totalBookings >= MAX_BOOKINGS_PER_DAY;

            return {
                date: day.date,
                available: !isSlotFull && !isDayFull, // Available only if neither limit is reached
                totalBookings: day.totalBookings,
                slots: day.slots
            };
        });

        res.json({
            year: parseInt(year),
            month: parseInt(month),
            availability
        });

    } catch (err) {
        console.error("Availability Check Error:", err);
        res.status(500).json({ error: err.message });
    }
});

/**
 * CHECK if a specific date and time is available
 */
router.post('/check-availability', async (req, res) => {
    try {
        const { bookingDate, bookingTime, location } = req.body;

        if (!bookingDate || !bookingTime) {
            return res.status(400).json({ error: "bookingDate and bookingTime are required" });
        }

        // Count existing bookings for this date and time
        const existingBookings = await Booking.countDocuments({
            bookingDate: new Date(bookingDate),
            bookingTime: bookingTime,
            status: { $ne: 'cancelled' }
        });

        const available = existingBookings < MAX_BOOKINGS_PER_SLOT;

        if (!available) {
            // Find alternative dates in the same month
            const requestedDate = new Date(bookingDate);
            const year = requestedDate.getFullYear();
            const month = requestedDate.getMonth();

            const startDate = new Date(year, month, 1);
            const endDate = new Date(year, month + 1, 0);

            // Get all bookings in the month
            const monthBookings = await Booking.find({
                bookingDate: {
                    $gte: startDate,
                    $lte: endDate
                },
                status: { $ne: 'cancelled' }
            });

            // Find dates with availability
            const availableDates = [];
            const daysInMonth = endDate.getDate();

            for (let day = 1; day <= daysInMonth; day++) {
                const checkDate = new Date(year, month, day);
                const dateStr = checkDate.toISOString().split('T')[0];

                // Skip past dates
                if (checkDate < new Date()) continue;

                // Count bookings for this time slot on this day
                const dayBookings = monthBookings.filter(b => {
                    const bDate = new Date(b.bookingDate).toISOString().split('T')[0];
                    return bDate === dateStr && b.bookingTime === bookingTime;
                }).length;

                if (dayBookings < MAX_BOOKINGS_PER_SLOT) {
                    availableDates.push(dateStr);
                }
            }

            return res.json({
                available: false,
                message: "This time slot is fully booked",
                currentBookings: existingBookings,
                maxBookings: MAX_BOOKINGS_PER_SLOT,
                alternativeDates: availableDates.slice(0, 10) // Return up to 10 alternatives
            });
        }

        res.json({
            available: true,
            currentBookings: existingBookings,
            maxBookings: MAX_BOOKINGS_PER_SLOT
        });

    } catch (err) {
        console.error("Check Availability Error:", err);
        res.status(500).json({ error: err.message });
    }
});

/**
 * CREATE new booking with calendar and email integration
 */
router.post('/', async (req, res) => {
    try {
        const body = req.body || {};
        console.log("BOOKING API Request:", body);

        // Normalize fields
        const customerName = body.customerName || body.name || null;
        const email = body.email || null;
        const numberOfGuests = body.numberOfGuests || body.guests || 1;
        const bookingDate = body.bookingDate || body.date;
        const bookingTime = body.bookingTime || body.time;
        const cuisinePreference = body.cuisinePreference || body.cuisine || '';
        const specialRequests = body.specialRequests || body.specialRequests || '';
        const location = body.location || null;

        // VALIDATION
        if (!customerName) return res.status(400).json({ error: "customerName or name is required" });
        if (!email) return res.status(400).json({ error: "email is required for booking confirmation" });
        if (!bookingDate) return res.status(400).json({ error: "bookingDate or date is required" });
        if (!bookingTime) return res.status(400).json({ error: "bookingTime or time is required" });
        if (!location || location.lat == null || location.lon == null)
            return res.status(400).json({ error: "location.lat and location.lon are required" });

        // Validate email format
        const emailRegex = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
        if (!emailRegex.test(email)) {
            return res.status(400).json({ error: "Invalid email format" });
        }

        // CHECK AVAILABILITY
        const existingBookings = await Booking.countDocuments({
            bookingDate: new Date(bookingDate),
            bookingTime: bookingTime,
            status: { $ne: 'cancelled' }
        });

        if (existingBookings >= MAX_BOOKINGS_PER_SLOT) {
            // Find alternative dates
            const requestedDate = new Date(bookingDate);
            const year = requestedDate.getFullYear();
            const month = requestedDate.getMonth();

            const startDate = new Date(year, month, 1);
            const endDate = new Date(year, month + 1, 0);

            const monthBookings = await Booking.find({
                bookingDate: {
                    $gte: startDate,
                    $lte: endDate
                },
                status: { $ne: 'cancelled' }
            });

            const availableDates = [];
            const daysInMonth = endDate.getDate();

            for (let day = 1; day <= daysInMonth; day++) {
                const checkDate = new Date(year, month, day);
                const dateStr = checkDate.toISOString().split('T')[0];

                if (checkDate < new Date()) continue;

                const dayBookings = monthBookings.filter(b => {
                    const bDate = new Date(b.bookingDate).toISOString().split('T')[0];
                    return bDate === dateStr && b.bookingTime === bookingTime;
                }).length;

                if (dayBookings < MAX_BOOKINGS_PER_SLOT) {
                    availableDates.push(dateStr);
                }
            }

            // Send unavailability email
            await sendUnavailableNotification(email, customerName, bookingDate, availableDates.slice(0, 10));

            return res.status(409).json({
                error: "Time slot is fully booked",
                available: false,
                currentBookings: existingBookings,
                maxBookings: MAX_BOOKINGS_PER_SLOT,
                alternativeDates: availableDates.slice(0, 10),
                message: "Please choose an alternative date. An email with available dates has been sent."
            });
        }

        // WEATHER FORECAST
        let weather = null;
        try {
            weather = await getForecastForCoords(bookingDate, location.lat, location.lon);
        } catch (err) {
            console.warn("Weather API error:", err.message);
        }

        const seatingDecision = weather
            ? decideSeating(weather, bookingDate)
            : { seating: "indoor", reason: "no-weather" };

        // CREATE BOOKING
        const booking = new Booking({
            bookingId: uuidv4(),
            customerName,
            email,
            numberOfGuests,
            bookingDate,
            bookingTime,
            cuisinePreference,
            specialRequests,
            location,
            weatherInfo: weather,
            seatingPreference: seatingDecision.seating,
            status: "confirmed"
        });

        await booking.save();

        // SEND CONFIRMATION EMAIL TO CUSTOMER
        const emailResult = await sendBookingConfirmation(booking);

        // SEND NOTIFICATION TO RESTAURANT OWNER
        const ownerEmailResult = await sendBookingNotificationToOwner(booking);

        return res.json({
            message: "Booking confirmed",
            seating: seatingDecision.seating,
            booking,
            emailSent: emailResult.success,
            emailMessageId: emailResult.messageId,
            ownerNotified: ownerEmailResult.success
        });

    } catch (err) {
        console.error("POST /api/bookings ERROR:", err);
        res.status(500).json({ error: err.message });
    }
});

/**
 * CANCEL booking
 */
router.patch('/:bookingId/cancel', async (req, res) => {
    try {
        const { bookingId } = req.params;

        const booking = await Booking.findOne({ bookingId });

        if (!booking) {
            return res.status(404).json({ error: "Booking not found" });
        }

        booking.status = 'cancelled';
        await booking.save();

        res.json({
            message: "Booking cancelled successfully",
            booking
        });

    } catch (err) {
        console.error("Cancel Booking Error:", err);
        res.status(500).json({ error: err.message });
    }
});

module.exports = router;
