const router = require('express').Router();
const { getForecastForCoords, decideSeating } = require('../utils/weather');

router.post('/', async (req, res) => {
    try {
        const { date, lat, lon } = req.body;

        if (!date || !lat || !lon) {
            return res.status(400).json({ error: "Missing required fields: date, lat, lon" });
        }

        const weather = await getForecastForCoords(date, lat, lon);
        const decision = decideSeating(weather, date);

        res.json({
            weather,
            seating: decision.seating,
            reason: decision.reason
        });

    } catch (err) {
        console.error("Weather Route Error:", err);
        res.status(500).json({ error: err.message });
    }
});

module.exports = router;