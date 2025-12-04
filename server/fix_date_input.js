const fs = require('fs');
const path = require('path');

const filePath = path.join(__dirname, '../client/src/VoiceAgent.js');

// Read the file
let content = fs.readFileSync(filePath, 'utf8');

// Find the date input onChange handler and replace it
const oldDateHandler = 'onChange={(e) => setSlots(s => ({ ...s, bookingDate: e.target.value }))}';

const newDateHandler = `onChange={(e) => {
                        const input = e.target.value;
                        const lower = input.toLowerCase();
                        let parsedDate = input;
                        
                        // Parse common date keywords
                        if (lower.includes("tomorrow") || lower.includes("कल")) {
                            const d = new Date();
                            d.setDate(d.getDate() + 1);
                            parsedDate = d.toISOString().split('T')[0];
                        } else if (lower.includes("today") || lower.includes("आज") || lower.includes("aaj")) {
                            parsedDate = new Date().toISOString().split('T')[0];
                        } else if (lower.includes("परसों") || lower.includes("parso")) {
                            const d = new Date();
                            d.setDate(d.getDate() + 2);
                            parsedDate = d.toISOString().split('T')[0];
                        }
                        
                        setSlots(s => ({ ...s, bookingDate: parsedDate }));
                    }}`;

content = content.replace(oldDateHandler, newDateHandler);

// Write back
fs.writeFileSync(filePath, content, 'utf8');

console.log('✅ Fixed BookingForm date input!');
console.log('Now you can type "tomorrow", "today", or a specific date (YYYY-MM-DD).');
