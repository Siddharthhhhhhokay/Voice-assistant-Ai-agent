# Vaiu

Vaiu is a voice AI agent for restaurant table bookings, built with React, Express, MongoDB and the Groq API. It conducts the booking conversation in English or Hindi, checks availability, adds a weather-based seating suggestion and sends confirmation emails.

## Features

- Bilingual voice interface (English `en-IN` and Hindi `hi-IN`) using the browser Web Speech API for speech recognition and speech synthesis. A text box is also provided for typing instead of speaking.
- Step-by-step slot filling for name, email, number of guests, date, time and city. After each reply the server sends the text to a Groq-hosted Llama model (`llama-3.3-70b-versatile`) to extract any booking details it contains, such as "tomorrow at 7 pm in Indore".
- Spoken-email handling: phrases such as "at the rate" and "dot" are converted to `@` and `.`, and spaces are removed.
- Once all details are collected the agent reads them back. The booking itself is created when you press **Send Booking** in the booking form below the chat, which is pre-filled from the conversation and can be edited by hand. A spoken or typed "yes" does not submit the booking in the current client code.
- Visual monthly calendar. Dates are marked unavailable when the day's booking total reaches 10 or any single time slot reaches 5 bookings.
- Capacity check on booking: a time slot accepts at most 5 bookings. When a slot is full the API responds with HTTP 409 and up to 10 alternative dates, and emails those dates to the customer. The 10-per-day limit is applied only to the calendar availability endpoint, not when a booking is created.
- Weather forecast from OpenWeatherMap for the booking date and location. The server recommends indoor seating for rain, temperatures below 10 °C or above 35 °C, and outdoor seating otherwise.
- Confirmation email to the customer and a notification email to the restaurant owner (sent via Gmail through Nodemailer). The owner email is skipped if `OWNER_EMAIL` is not set.
- Bookings can be cancelled through the API, which sets the booking status to `cancelled`.

## Tech Stack

- Frontend: React 19 (Create React App), Axios, date-fns, Web Speech API
- Backend: Node.js, Express 5, Mongoose (MongoDB), Nodemailer, Axios, `groq-sdk`
- External services: Groq API, OpenWeatherMap forecast API, Gmail SMTP

## Project Structure

```
client/                  React app (proxies /api to http://localhost:4000)
  src/VoiceAgent.js      Conversation flow, speech input/output, booking submission
  src/Calendar.js        Availability calendar
server/
  index.js               Express entry point, MongoDB connection, route mounting
  models/Booking.js      Booking schema
  routes/bookings.js     Create, list, cancel bookings; availability checks
  routes/parse.js        Groq-based extraction of booking details (English and Hindi prompts)
  routes/weather.js      Forecast and seating recommendation
  routes/ai.js           Generic Groq chat endpoint (not called by the client)
  utils/weather.js       OpenWeatherMap lookup and seating rules
  utils/emailService.js  Customer, owner and unavailable-date emails
```

The repository also contains one-off helper and debugging scripts (`apply_email_patches.js`, `fix_voiceagent.js`, `repair_voiceagent.js`, `restore_voiceagent.js`, and several `test_*`, `reproduce_*` and `verify_*` scripts in `server/`). They are not part of the application.

## API Endpoints

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/api/bookings` | List all bookings, newest first |
| GET | `/api/bookings/availability/:year/:month` | Per-day availability for a month |
| POST | `/api/bookings/check-availability` | Check whether a date and time slot is free |
| POST | `/api/bookings` | Create a booking, fetch weather, send emails |
| PATCH | `/api/bookings/:bookingId/cancel` | Cancel a booking |
| POST | `/api/parse` | Extract booking details from free text (`text`, `currentSlot`, `language`) |
| POST | `/api/weather` | Forecast and seating recommendation for `date`, `lat`, `lon` |
| POST | `/api/ai` | Forward chat `messages` to Groq |

## Getting Started

### Prerequisites

- Node.js and npm
- A MongoDB database (for example MongoDB Atlas)
- A Groq API key
- An OpenWeatherMap API key
- A Gmail account with an app password, for outgoing email
- A browser with Web Speech API support (the app shows a message recommending Chrome when it is missing)

### Install

```bash
cd server
npm install

cd ../client
npm install
```

### Configure

The server loads a `.env` file from the repository root (`server/index.js` reads `../.env`). These variable names are read by the application:

| Variable | Used for |
| --- | --- |
| `PORT` | Server port (defaults to 4000) |
| `EMAIL_USER` | Gmail address used to send email |
| `EMAIL_PASSWORD` | Gmail app password |
| `OWNER_EMAIL` | Address that receives new-booking notifications |

Some settings are not yet read from the environment. In the current code they are set directly in source files, and you need to replace them with your own values before running the app:

- the MongoDB connection string, in `server/index.js`
- the Groq API key, in `server/routes/parse.js` and `server/routes/ai.js`
- the OpenWeatherMap API key, in `server/utils/weather.js`

The helper scripts in `server/` that call Groq (for example `test_model.js`) read `GROQ_API_KEY` from `.env`.

### Run

Start the backend and the frontend in separate terminals:

```bash
cd server
npm start        # http://localhost:4000 (npm run dev uses nodemon)

cd client
npm start        # http://localhost:3000
```

Open `http://localhost:3000`, allow microphone access, choose a language and start speaking or typing. An example conversation:

1. "Book a table for 2 tomorrow at 7 pm in Indore"
2. "My name is John Doe"
3. The email address, spoken or typed
4. Review the summary the agent reads back, then press **Send Booking**

## Limitations

- City recognition uses a fixed list of ten Indian cities (Indore, Mumbai, Delhi, Bangalore, Pune, Jaipur, Hyderabad, Chennai, Kolkata, Ahmedabad). Any other city name is accepted but its coordinates, and therefore the weather lookup, default to Indore.
- The client has no automated tests beyond the Create React App placeholder.
