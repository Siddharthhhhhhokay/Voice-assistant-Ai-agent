const axios = require('axios');

async function test() {
    try {
        console.log("Testing Weather API...");
        // Test Mumbai coordinates
        const res = await axios.post('http://localhost:4000/api/weather', {
            date: new Date().toISOString().split('T')[0],
            lat: 19.0760,
            lon: 72.8777
        });
        console.log("Weather API Response:", JSON.stringify(res.data, null, 2));
    } catch (e) {
        console.error("Test Failed:", e.message);
        if (e.response) console.error(e.response.data);
    }
}
test();
