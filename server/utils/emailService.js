const nodemailer = require('nodemailer');

// Email configuration
const transporter = nodemailer.createTransport({
    service: 'gmail', // You can use other services like Outlook, Yahoo, etc.
    auth: {
        user: process.env.EMAIL_USER, // Your email
        pass: process.env.EMAIL_PASSWORD // Your email password or app-specific password
    }
});

/**
 * Send booking confirmation email
 */
async function sendBookingConfirmation(booking) {
    try {
        const { customerName, email, numberOfGuests, bookingDate, bookingTime, location, bookingId, seatingPreference, weatherInfo } = booking;

        const formattedDate = new Date(bookingDate).toLocaleDateString('en-IN', {
            weekday: 'long',
            year: 'numeric',
            month: 'long',
            day: 'numeric'
        });

        const weatherText = weatherInfo
            ? `\n\n📊 Weather Forecast:\nTemperature: ${weatherInfo.temp}°C\nCondition: ${weatherInfo.condition}\nRecommended Seating: ${seatingPreference}`
            : '';

        const mailOptions = {
            from: {
                name: 'Vaiu AI Restaurant',
                address: process.env.EMAIL_USER
            },
            to: email,
            subject: `🎉 Booking Confirmed - ${bookingId}`,
            html: `
                <!DOCTYPE html>
                <html>
                <head>
                    <style>
                        body { font-family: Arial, sans-serif; line-height: 1.6; color: #333; }
                        .container { max-width: 600px; margin: 0 auto; padding: 20px; }
                        .header { background: linear-gradient(135deg, #667eea 0%, #764ba2 100%); color: white; padding: 30px; text-align: center; border-radius: 10px 10px 0 0; }
                        .content { background: #f9f9f9; padding: 30px; border-radius: 0 0 10px 10px; }
                        .booking-details { background: white; padding: 20px; border-radius: 8px; margin: 20px 0; box-shadow: 0 2px 4px rgba(0,0,0,0.1); }
                        .detail-row { display: flex; justify-content: space-between; padding: 10px 0; border-bottom: 1px solid #eee; }
                        .detail-label { font-weight: bold; color: #667eea; }
                        .footer { text-align: center; color: #666; margin-top: 30px; font-size: 12px; }
                        .button { background: #667eea; color: white; padding: 12px 30px; text-decoration: none; border-radius: 5px; display: inline-block; margin-top: 20px; }
                        .weather-box { background: #e3f2fd; padding: 15px; border-radius: 8px; margin-top: 15px; border-left: 4px solid #2196F3; }
                    </style>
                </head>
                <body>
                    <div class="container">
                        <div class="header">
                            <h1>🎊 Booking Confirmed!</h1>
                            <p>Your table is reserved</p>
                        </div>
                        <div class="content">
                            <p>Dear ${customerName},</p>
                            <p>Thank you for choosing Vaiu AI Restaurant! Your booking has been successfully confirmed.</p>
                            
                            <div class="booking-details">
                                <h3 style="color: #667eea; margin-top: 0;">📋 Booking Details</h3>
                                <div class="detail-row">
                                    <span class="detail-label">Booking ID:</span>
                                    <span><strong>${bookingId}</strong></span>
                                </div>
                                <div class="detail-row">
                                    <span class="detail-label">Guest Name:</span>
                                    <span>${customerName}</span>
                                </div>
                                <div class="detail-row">
                                    <span class="detail-label">Number of Guests:</span>
                                    <span>${numberOfGuests} ${numberOfGuests > 1 ? 'people' : 'person'}</span>
                                </div>
                                <div class="detail-row">
                                    <span class="detail-label">Date:</span>
                                    <span>${formattedDate}</span>
                                </div>
                                <div class="detail-row">
                                    <span class="detail-label">Time:</span>
                                    <span>${bookingTime}</span>
                                </div>
                                <div class="detail-row" style="border-bottom: none;">
                                    <span class="detail-label">Location:</span>
                                    <span>${location.city}</span>
                                </div>
                            </div>

                            ${weatherInfo ? `
                            <div class="weather-box">
                                <h4 style="margin-top: 0; color: #1976d2;">🌤️ Weather Forecast</h4>
                                <p style="margin: 5px 0;"><strong>Temperature:</strong> ${weatherInfo.temp}°C</p>
                                <p style="margin: 5px 0;"><strong>Condition:</strong> ${weatherInfo.condition} - ${weatherInfo.description}</p>
                                <p style="margin: 5px 0;"><strong>Recommended Seating:</strong> ${seatingPreference === 'outdoor' ? '🌳 Outdoor' : '🏠 Indoor'}</p>
                            </div>
                            ` : ''}

                            <p style="margin-top: 30px;">We look forward to serving you! If you need to modify or cancel your booking, please contact us with your booking ID.</p>
                            
                            <div style="text-align: center;">
                                <a href="#" class="button">View My Bookings</a>
                            </div>
                        </div>
                        <div class="footer">
                            <p>This is an automated message from Vaiu AI Restaurant</p>
                            <p>For support, reply to this email or call us at +91-XXXXXXXXXX</p>
                        </div>
                    </div>
                </body>
                </html>
            `
        };

        const info = await transporter.sendMail(mailOptions);
        console.log('✅ Booking confirmation email sent:', info.messageId);
        return { success: true, messageId: info.messageId };

    } catch (error) {
        console.error('❌ Error sending email:', error);
        return { success: false, error: error.message };
    }
}

/**
 * Send booking notification to restaurant owner
 */
async function sendBookingNotificationToOwner(booking) {
    try {
        const ownerEmail = process.env.OWNER_EMAIL;

        if (!ownerEmail) {
            console.warn('⚠️ OWNER_EMAIL not configured - skipping owner notification');
            return { success: false, error: 'OWNER_EMAIL not configured' };
        }

        const { customerName, email, numberOfGuests, bookingDate, bookingTime, location, bookingId, seatingPreference, weatherInfo, cuisinePreference, specialRequests } = booking;

        const formattedDate = new Date(bookingDate).toLocaleDateString('en-IN', {
            weekday: 'long',
            year: 'numeric',
            month: 'long',
            day: 'numeric'
        });

        const weatherText = weatherInfo
            ? `\n\n📊 Weather Forecast:\nTemperature: ${weatherInfo.temp}°C\nCondition: ${weatherInfo.condition}\nRecommended Seating: ${seatingPreference}`
            : '';

        const mailOptions = {
            from: {
                name: 'Vaiu AI Restaurant System',
                address: process.env.EMAIL_USER
            },
            to: ownerEmail,
            subject: `🔔 New Booking Received - ${bookingId}`,
            html: `
                <!DOCTYPE html>
                <html>
                <head>
                    <style>
                        body { font-family: Arial, sans-serif; line-height: 1.6; color: #333; }
                        .container { max-width: 600px; margin: 0 auto; padding: 20px; }
                        .header { background: linear-gradient(135deg, #667eea 0%, #764ba2 100%); color: white; padding: 30px; text-align: center; border-radius: 10px 10px 0 0; }
                        .content { background: #f9f9f9; padding: 30px; border-radius: 0 0 10px 10px; }
                        .booking-details { background: white; padding: 20px; border-radius: 8px; margin: 20px 0; box-shadow: 0 2px 4px rgba(0,0,0,0.1); }
                        .detail-row { display: flex; justify-content: space-between; padding: 10px 0; border-bottom: 1px solid #eee; }
                        .detail-label { font-weight: bold; color: #667eea; }
                        .footer { text-align: center; color: #666; margin-top: 30px; font-size: 12px; }
                        .weather-box { background: #e3f2fd; padding: 15px; border-radius: 8px; margin-top: 15px; border-left: 4px solid #2196F3; }
                        .highlight { background: #fff3cd; padding: 15px; border-radius: 8px; margin: 15px 0; border-left: 4px solid #ffc107; }
                    </style>
                </head>
                <body>
                    <div class="container">
                        <div class="header">
                            <h1>🔔 New Booking Alert</h1>
                            <p>A new reservation has been made</p>
                        </div>
                        <div class="content">
                            <p><strong>Restaurant Owner Notification</strong></p>
                            <p>You have received a new booking through the Vaiu AI Restaurant system.</p>
                            
                            <div class="booking-details">
                                <h3 style="color: #667eea; margin-top: 0;">📋 Booking Details</h3>
                                <div class="detail-row">
                                    <span class="detail-label">Booking ID:</span>
                                    <span><strong>${bookingId}</strong></span>
                                </div>
                                <div class="detail-row">
                                    <span class="detail-label">Customer Name:</span>
                                    <span>${customerName}</span>
                                </div>
                                <div class="detail-row">
                                    <span class="detail-label">Customer Email:</span>
                                    <span><a href="mailto:${email}">${email}</a></span>
                                </div>
                                <div class="detail-row">
                                    <span class="detail-label">Number of Guests:</span>
                                    <span>${numberOfGuests} ${numberOfGuests > 1 ? 'people' : 'person'}</span>
                                </div>
                                <div class="detail-row">
                                    <span class="detail-label">Date:</span>
                                    <span>${formattedDate}</span>
                                </div>
                                <div class="detail-row">
                                    <span class="detail-label">Time:</span>
                                    <span>${bookingTime}</span>
                                </div>
                                <div class="detail-row">
                                    <span class="detail-label">Location:</span>
                                    <span>${location.city}</span>
                                </div>
                                ${cuisinePreference ? `
                                <div class="detail-row">
                                    <span class="detail-label">Cuisine Preference:</span>
                                    <span>${cuisinePreference}</span>
                                </div>
                                ` : ''}
                                ${specialRequests ? `
                                <div class="detail-row" style="border-bottom: none;">
                                    <span class="detail-label">Special Requests:</span>
                                    <span>${specialRequests}</span>
                                </div>
                                ` : ''}
                            </div>

                            ${weatherInfo ? `
                            <div class="weather-box">
                                <h4 style="margin-top: 0; color: #1976d2;">🌤️ Weather Forecast</h4>
                                <p style="margin: 5px 0;"><strong>Temperature:</strong> ${weatherInfo.temp}°C</p>
                                <p style="margin: 5px 0;"><strong>Condition:</strong> ${weatherInfo.condition} - ${weatherInfo.description}</p>
                                <p style="margin: 5px 0;"><strong>Recommended Seating:</strong> ${seatingPreference === 'outdoor' ? '🌳 Outdoor' : '🏠 Indoor'}</p>
                            </div>
                            ` : ''}

                            <div class="highlight">
                                <strong>⚡ Action Required:</strong> Please prepare the table for the specified date and time. A confirmation email has been sent to the customer.
                            </div>

                            <p style="margin-top: 30px;">This is an automated notification from your Vaiu AI Restaurant booking system.</p>
                        </div>
                        <div class="footer">
                            <p>Vaiu AI Restaurant Management System</p>
                            <p>Booking ID: ${bookingId} | Date: ${new Date().toLocaleDateString('en-IN')}</p>
                        </div>
                    </div>
                </body>
                </html>
            `
        };

        const info = await transporter.sendMail(mailOptions);
        console.log('✅ Owner notification email sent:', info.messageId);
        return { success: true, messageId: info.messageId };

    } catch (error) {
        console.error('❌ Error sending owner notification:', error);
        return { success: false, error: error.message };
    }
}

/**
 * Send booking unavailability notification
 */
async function sendUnavailableNotification(email, customerName, requestedDate, availableDates) {
    try {
        const mailOptions = {
            from: {
                name: 'Vaiu AI Restaurant',
                address: process.env.EMAIL_USER
            },
            to: email,
            subject: '⚠️ Requested Date Unavailable - Alternative Dates Available',
            html: `
                <!DOCTYPE html>
                <html>
                <head>
                    <style>
                        body { font-family: Arial, sans-serif; line-height: 1.6; color: #333; }
                        .container { max-width: 600px; margin: 0 auto; padding: 20px; }
                        .header { background: linear-gradient(135deg, #f093fb 0%, #f5576c 100%); color: white; padding: 30px; text-align: center; border-radius: 10px 10px 0 0; }
                        .content { background: #f9f9f9; padding: 30px; border-radius: 0 0 10px 10px; }
                        .dates-list { background: white; padding: 20px; border-radius: 8px; margin: 20px 0; }
                        .date-item { padding: 10px; margin: 5px 0; background: #e8f5e9; border-left: 4px solid #4caf50; border-radius: 4px; }
                        .footer { text-align: center; color: #666; margin-top: 30px; font-size: 12px; }
                    </style>
                </head>
                <body>
                    <div class="container">
                        <div class="header">
                            <h1>⚠️ Booking Unavailable</h1>
                        </div>
                        <div class="content">
                            <p>Dear ${customerName},</p>
                            <p>Unfortunately, we're fully booked on <strong>${new Date(requestedDate).toLocaleDateString('en-IN')}</strong>.</p>
                            
                            <p>However, we have availability on the following dates this month:</p>
                            
                            <div class="dates-list">
                                <h3 style="color: #4caf50; margin-top: 0;">📅 Available Dates</h3>
                                ${availableDates.map(date => `
                                    <div class="date-item">
                                        ✅ ${new Date(date).toLocaleDateString('en-IN', { weekday: 'long', year: 'numeric', month: 'long', day: 'numeric' })}
                                    </div>
                                `).join('')}
                            </div>

                            <p>Would you like to book one of these alternative dates? Please let us know!</p>
                        </div>
                        <div class="footer">
                            <p>Vaiu AI Restaurant - Making reservations smarter</p>
                        </div>
                    </div>
                </body>
                </html>
            `
        };

        const info = await transporter.sendMail(mailOptions);
        console.log('✅ Unavailability email sent:', info.messageId);
        return { success: true, messageId: info.messageId };

    } catch (error) {
        console.error('❌ Error sending unavailability email:', error);
        return { success: false, error: error.message };
    }
}

module.exports = {
    sendBookingConfirmation,
    sendUnavailableNotification,
    sendBookingNotificationToOwner
};
