const fs = require('fs');

// Read the corrupted file
const corrupted = fs.readFileSync('d:/vaiu/client/src/VoiceAgent_corrupted.js', 'utf8');

// Find the location where a proper structure exists
// The corruption started around line 420-454 where there's code that should not be there

// Extract sections: top (1-421), bottom (455-end)
const lines = corrupted.split('\n');

console.log(`Total lines: ${lines.length}`);
console.log(`Line 420-424:`);
for (let i = 419; i < 425; i++) {
    console.log(`${i + 1}: ${lines[i]}`);
}
