const fs = require('fs');
const path = require('path');

console.log('\n🔄 Simple Patch Strategy for VoiceAgent.js\n');

// Start fresh from the working original backup
const sourcePath = path.join(__dirname, 'client/src/VoiceAgent_WORKING_ORIGINAL.js');
const targetPath = path.join(__dirname, 'client/src/VoiceAgent.js');

try {
    // Copy the working original to be our starting point
    let content = fs.readFileSync(sourcePath, 'utf8');
    console.log('✓ Loaded working original file');

    let patchesApplied = 0;

    // PATCH 1: Add email check in askForNextSlot function  
    // Find: if (!s.numberOfGuests)
    // Add email check BEFORE it
    const patch1Find = `        if (!s.numberOfGuests) {
            const msg = isHindi
                ? "कितने लोग आएंगे?"
                : "How many guests?";`;

    const patch1Replace = `        if (!s.email) {
            const msg = isHindi
                ? "आपका ईमेल क्या है? बुकिंग कन्फर्मेशन के लिए जरूरी है।"
                : "What's your email address? We'll send the booking confirmation there.";
            addMessage("agent", msg);
            startListening("email");
            return;
        }
        if (!s.numberOfGuests) {
            const msg = isHindi
                ? "कितने लोग आएंगे?"
                : "How many guests?";`;

    if (content.includes(patch1Find)) {
        content = content.replace(patch1Find, patch1Replace);
        console.log('✓ Patch 1: Added email check in askForNextSlot');
        patchesApplied++;
    }

    // PATCH 2: Add email handling in contextSlot parsing
    // Find: if (contextSlot === "numberOfGuests")
    // Add email handling BEFORE it
    const patch2Find = `            if (contextSlot === "numberOfGuests") {`;

    const patch2Replace = `            if (contextSlot === "email") {
                // Basic email validation
                const emailRegex = /^[^\\s@]+@[^\\s@]+\\.[^\\s@]+$/;
                if (emailRegex.test(text.trim())) {
                    updatedSlots.email = text.trim();
                } else {
                    const msg = isHindi
                        ? "यह ईमेल सही नहीं लगता। कृपया सही ईमेल दें।"
                        : "That doesn't look like a valid email. Please provide a valid email address.";
                    addMessage("agent", msg);
                    return;
                }
            }
            if (contextSlot === "numberOfGuests") {`;

    if (content.includes(patch2Find)) {
        content = content.replace(patch2Find, patch2Replace);
        console.log('✓ Patch 2: Added email validation in contextSlot');
        patchesApplied++;
    }

    // PATCH 3: Add email to booking payload
    // Find: customerName: s.customerName,
    // Add email after it
    const patch3Find = `        const payload = {
            customerName: s.customerName,
            numberOfGuests:`;

    const patch3Replace = `        const payload = {
            customerName: s.customerName,
            email: s.email,
            numberOfGuests:`;

    if (content.includes(patch3Find)) {
        content = content.replace(patch3Find, patch3Replace);
        console.log('✓ Patch 3: Added email to booking payload');
        patchesApplied++;
    }

    // PATCH 4: Add email input to BookingForm
    // Find the name input end and add email input after
    const patch4Find = `            <input
                placeholder={isHindi ? "नाम" : "Name"}
                value={slots.customerName}
                onChange={(e) => setSlots(s => ({ ...s, customerName: e.target.value }))}
                style={{ padding: 8, borderRadius: 4 }}
            />
            <input
                placeholder={isHindi ? "मेहमानों की संख्या"`;

    const patch4Replace = `            <input
                placeholder={isHindi ? "नाम" : "Name"}
                value={slots.customerName}
                onChange={(e) => setSlots(s => ({ ...s, customerName: e.target.value }))}
                style={{ padding: 8, borderRadius: 4 }}
            />
            <input
                placeholder={isHindi ? "ईमेल" : "Email"}
                type="email"
                value={slots.email}
                onChange={(e) => setSlots(s => ({ ...s, email: e.target.value }))}
                style={{ padding: 8, borderRadius: 4 }}
            />
            <input
                placeholder={isHindi ? "मेहमानों की संख्या"`;

    if (content.includes(patch4Find)) {
        content = content.replace(patch4Find, patch4Replace);
        console.log('✓ Patch 4: Added email input to BookingForm');
        patchesApplied++;
    }

    // Write the patched content
    fs.writeFileSync(targetPath, content, 'utf8');

    console.log(`\n✅ Successfully applied ${patchesApplied}/4 patches!`);
    console.log('📝 VoiceAgent.js is now ready with email integration\n');

    if (patchesApplied < 4) {
        console.log('⚠️  Warning: Some patches were not applied. File may have unexpected structure.');
        process.exit(1);
    }

} catch (error) {
    console.error('\n❌ Error applying patches:', error.message);
    process.exit(1);
}
