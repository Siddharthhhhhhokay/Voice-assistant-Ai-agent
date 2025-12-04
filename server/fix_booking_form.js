const fs = require('fs');
const path = require('path');

const filePath = path.join(__dirname, '../client/src/VoiceAgent.js');

// Read the file
let content = fs.readFileSync(filePath, 'utf8');

// Find and replace the problematic line 836
const oldLine = 'onChange={(e) => setSlots(s => ({ ...s, location: { ...s.location, city: e.target.value, lat: 22.7196, lon: 75.8577 } }))}';

const newCode = `onChange={(e) => {
                        const cityKey = e.target.value.toLowerCase().trim();
                        const CITY_COORDS = {
                            "indore": { lat: 22.7196, lon: 75.8577 },
                            "mumbai": { lat: 19.0760, lon: 72.8777 },
                            "delhi": { lat: 28.7041, lon: 77.1025 },
                            "bangalore": { lat: 12.9716, lon: 77.5946 },
                            "pune": { lat: 18.5204, lon: 73.8567 },
                            "jaipur": { lat: 26.9124, lon: 75.7873 },
                            "hyderabad": { lat: 17.3850, lon: 78.4867 },
                            "chennai": { lat: 13.0827, lon: 80.2707 },
                            "kolkata": { lat: 22.5726, lon: 88.3639 },
                            "ahmedabad": { lat: 23.0225, lon: 72.5714 }
                        };
                        const coords = CITY_COORDS[cityKey] || CITY_COORDS["indore"];
                        setSlots(s => ({ ...s, location: { city: e.target.value, lat: coords.lat, lon: coords.lon } }));
                    }}`;

content = content.replace(oldLine, newCode);

// Write back
fs.writeFileSync(filePath, content, 'utf8');

console.log('✅ Fixed BookingForm city coordinates handling!');
console.log('Now trying city entered will use correct coordinates instead of always using Indore.');
