const axios = require('axios');

// Hardcoded key as requested
const WEATHER_API_KEY = "295385732a598263636dd70cc09c7773";

async function getForecastForCoords(dateStr, lat, lon) {
    try {
        if (!lat || !lon) return null;

        // OpenWeatherMap 5-day forecast API
        const url = `https://api.openweathermap.org/data/2.5/forecast?lat=${lat}&lon=${lon}&units=metric&appid=${WEATHER_API_KEY}`;

        const response = await axios.get(url);
        const list = response.data.list;

        // Find the forecast closest to the booking time (12:00 PM on booking date)
        const targetDate = new Date(dateStr);
        targetDate.setHours(12, 0, 0, 0); // Target noon

        // Find item with closest timestamp
        let closest = null;
        let minDiff = Infinity;

        for (const item of list) {
            const itemDate = new Date(item.dt * 1000);
            const diff = Math.abs(itemDate - targetDate);

            // Only consider same day (or very close if late night)
            if (itemDate.getDate() === targetDate.getDate() && itemDate.getMonth() === targetDate.getMonth()) {
                if (diff < minDiff) {
                    minDiff = diff;
                    closest = item;
                }
            }
        }

        if (!closest) {
            // Fallback: just take the first one if date match fails (e.g. today)
            closest = list[0];
        }

        return {
            temp: closest.main.temp,
            condition: closest.weather[0].main, // e.g. "Rain", "Clear"
            description: closest.weather[0].description,
            precipitation: closest.pop || 0, // Probability of precipitation
            windSpeed: closest.wind.speed
        };

    } catch (error) {
        console.error("Error fetching weather:", error.response?.data || error.message);
        return null;
    }
}

function decideSeating(weather, dateStr) {
    if (!weather) {
        return { seating: "indoor", reason: "Weather data unavailable" };
    }

    const { temp, condition, precipitation } = weather;
    const condLower = condition.toLowerCase();

    // Rain check
    if (precipitation > 0.3 || condLower.includes('rain') || condLower.includes('drizzle') || condLower.includes('thunderstorm')) {
        return { seating: "indoor", reason: `Rainy weather (${condition})` };
    }

    // Temperature check
    if (temp < 10) {
        return { seating: "indoor", reason: `Too cold (${temp}°C)` };
    }

    if (temp > 35) {
        return { seating: "indoor", reason: `Too hot (${temp}°C)` };
    }

    return { seating: "outdoor", reason: `Pleasant weather (${temp}°C, ${condition})` };
}

module.exports = { getForecastForCoords, decideSeating };