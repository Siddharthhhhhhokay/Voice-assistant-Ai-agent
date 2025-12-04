const path = require('path');
require('dotenv').config({ path: path.resolve(__dirname, '../.env') });
console.log('MONGO_URI:', process.env.MONGO_URI ? 'Defined' : 'Undefined');
console.log('WEATHER_API: Enabled (Hardcoded Key)');

const express = require('express');
const mongoose = require('mongoose');
const cors = require('cors');

const bookingRouter = require('./routes/bookings');
const parseRouter = require('./routes/parse');
const aiRouter = require('./routes/ai');
const weatherRouter = require('./routes/weather'); // NEW

const app = express();
app.use(cors());
app.use(express.json());
app.use((req, res, next) => {
  console.log(`${req.method} ${req.url}`);
  next();
});

app.use('/api/bookings', bookingRouter);
app.use('/api/parse', parseRouter);
app.use('/api/ai', aiRouter);
app.use('/api/weather', weatherRouter); // NEW ROUTE

const PORT = process.env.PORT || 4000;

const MONGO_URI = "mongodb+srv://siddharth_db:KHUSHIPATEL@vaiuaiagent.fvxn1ee.mongodb.net/vaiu_db?retryWrites=true&w=majority&appName=vaiuaiagent";

mongoose.connect(MONGO_URI)
  .then(() => {
    console.log("MongoDB connected");
    app.listen(PORT, () => console.log(`Server running on port ${PORT}`));
  })
  .catch(err => console.log(err));