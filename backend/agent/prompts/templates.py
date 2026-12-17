"""Reply templates in English (en), Hindi in Devanagari (hi) and Roman Hinglish (hinglish)."""
from datetime import date

T = {
    "en": {
        "again_city": "Sorry, I didn't catch the city. I can book in {cities}.",
        "again_date": "Sorry, I didn't catch the date. You can say tomorrow, Saturday or 24 December.",
        "again_time": "Sorry, I didn't catch the time. You can say 7:30 pm or half past seven.",
        "again_party_size": "Sorry, I didn't catch how many people. I can book for 1 to 20, for example: 4 people.",
        "again_customer_name": "Sorry, I didn't catch the name. Please say just the name, for example: Asha Rao.",
        "again_email": "Sorry, I didn't catch the email. You can type it, or say: asha at example dot com.",
        "type_it": "I'm still not getting it, so typing may be easier.",
        "which_date": "Do you mean {a} or {b}?",
        "ask_city": "Which city should I book in?",
        "ask_date": "Which date would you like?",
        "ask_time": "What time should I book?",
        "ask_party_size": "For how many people?",
        "ask_customer_name": "What name should I save the booking under?",
        "ask_email": "What's your email address?",
        "summary": "Please confirm: {restaurant} in {city}, {day} {date} at {time}, for {party_size}, under the name {name}, email {email}. Shall I book it? (yes / no)",
        "reconfirm": "I didn't catch a clear yes. Do you want me to book {restaurant} on {date} at {time} for {party_size}? Say yes to confirm, or tell me what to change.",
        "declined": "Okay, I won't book that. What would you like to change?",
        "booked": "Done. Your booking is confirmed. Booking ID: {booking_id}. {restaurant}, {date} at {time}, for {party_size}.",
        "full": "{time} on {date} is full. Free times that day: {alternatives}. Which one works?",
        "full_day": "That day is fully booked. Please pick another date.",
        "no_restaurants": "I couldn't find a restaurant for that. Try another city or cuisine.",
        "no_cuisine": "I couldn't find {cuisine} in {city}, so I picked another restaurant.",
        "past_date": "That date has already passed. Which date would you like?",
        "bad_time": "Bookings are between 11:00 and 23:00. What time works?",
        "bad_input": "I couldn't use that. Could you say it again?",
        "cancel_need_id": "What's the booking ID you want to cancel?",
        "cancel_need_email": "What email was the booking made with?",
        "cancelled": "Booking {booking_id} is cancelled.",
        "already_cancelled": "Booking {booking_id} was already cancelled.",
        "cancel_not_found": "I couldn't find a booking with that ID and email.",
        "error": "Sorry, something went wrong. Nothing was booked. Please try again.",
    },
    "hi": {
        "again_city": "माफ़ करें, शहर समझ नहीं आया। मैं इन शहरों में बुक कर सकता हूँ: {cities}.",
        "again_date": "माफ़ करें, तारीख समझ नहीं आई। आप कल, शनिवार या 24 दिसंबर कह सकते हैं।",
        "again_time": "माफ़ करें, समय समझ नहीं आया। आप शाम 7 बजे या साढ़े सात बजे कह सकते हैं।",
        "again_party_size": "माफ़ करें, कितने लोग हैं समझ नहीं आया। 1 से 20 लोगों तक बुक हो सकता है, जैसे: 4 लोग।",
        "again_customer_name": "माफ़ करें, नाम समझ नहीं आया। कृपया सिर्फ़ नाम बताएं, जैसे: आशा राव।",
        "again_email": "माफ़ करें, ईमेल समझ नहीं आया। आप टाइप कर सकते हैं, या कहें: asha at the rate example dot com.",
        "type_it": "मैं अब भी समझ नहीं पा रहा हूँ, टाइप करना आसान रहेगा।",
        "which_date": "{a} या {b}, कौन सी तारीख?",
        "ask_city": "किस शहर में बुकिंग करनी है?",
        "ask_date": "किस तारीख के लिए बुकिंग करनी है?",
        "ask_time": "किस समय के लिए बुकिंग करनी है?",
        "ask_party_size": "कितने लोगों के लिए?",
        "ask_customer_name": "बुकिंग किस नाम से करनी है?",
        "ask_email": "आपका ईमेल क्या है?",
        "summary": "कृपया पुष्टि करें: {city} में {restaurant}, {day} {date} को {time} बजे, {party_size} लोगों के लिए, नाम {name}, ईमेल {email}. बुक कर दूं? (हाँ / नहीं)",
        "reconfirm": "मुझे साफ़ हाँ नहीं मिली। क्या {restaurant} में {date} को {time} बजे {party_size} लोगों के लिए बुक करूं? कन्फर्म करने के लिए हाँ कहें, या बताएं क्या बदलना है।",
        "declined": "ठीक है, बुक नहीं करूंगा। क्या बदलना है?",
        "booked": "हो गया। बुकिंग पक्की है। बुकिंग ID: {booking_id}. {restaurant}, {date} को {time} बजे, {party_size} लोग।",
        "full": "{date} को {time} बजे जगह नहीं है। उस दिन खाली समय: {alternatives}. कौन सा ठीक रहेगा?",
        "full_day": "उस दिन सारी बुकिंग भर चुकी हैं। कृपया दूसरी तारीख बताएं।",
        "no_restaurants": "इसके लिए कोई रेस्टोरेंट नहीं मिला। दूसरा शहर या खाना बताएं।",
        "no_cuisine": "{city} में {cuisine} नहीं मिला, इसलिए दूसरा रेस्टोरेंट चुना है।",
        "past_date": "यह तारीख निकल चुकी है। किस तारीख के लिए बुक करूं?",
        "bad_time": "बुकिंग 11:00 से 23:00 के बीच होती है। कौन सा समय ठीक रहेगा?",
        "bad_input": "मैं इसे समझ नहीं पाया। कृपया दोबारा बताएं।",
        "cancel_need_id": "किस बुकिंग को रद्द करना है? बुकिंग ID बताएं।",
        "cancel_need_email": "बुकिंग किस ईमेल से हुई थी?",
        "cancelled": "बुकिंग {booking_id} रद्द कर दी गई।",
        "already_cancelled": "बुकिंग {booking_id} पहले ही रद्द हो चुकी थी।",
        "cancel_not_found": "इस ID और ईमेल से कोई बुकिंग नहीं मिली।",
        "error": "माफ़ करें, कुछ गड़बड़ हो गई। कोई बुकिंग नहीं हुई। कृपया दोबारा कोशिश करें।",
    },
    "hinglish": {
        "again_city": "Sorry, city samajh nahi aayi. Main in cities mein book kar sakta hoon: {cities}.",
        "again_date": "Sorry, date samajh nahi aayi. Aap kal, Saturday ya 24 December bol sakte hain.",
        "again_time": "Sorry, time samajh nahi aaya. Aap shaam 7 baje ya saade saat baje bol sakte hain.",
        "again_party_size": "Sorry, kitne log hain samajh nahi aaya. 1 se 20 log tak book ho sakta hai, jaise: 4 log.",
        "again_customer_name": "Sorry, naam samajh nahi aaya. Sirf naam bataiye, jaise: Asha Rao.",
        "again_email": "Sorry, email samajh nahi aaya. Aap type kar sakte hain, ya bolein: asha at the rate example dot com.",
        "type_it": "Main abhi bhi samajh nahi pa raha, type karna aasan rahega.",
        "which_date": "{a} ya {b}, kaun si date?",
        "ask_city": "Kis city mein booking karni hai?",
        "ask_date": "Kis date ke liye booking karni hai?",
        "ask_time": "Kis time ke liye booking karni hai?",
        "ask_party_size": "Kitne log honge?",
        "ask_customer_name": "Booking kis naam se karni hai?",
        "ask_email": "Aapka email kya hai?",
        "summary": "Confirm kijiye: {city} mein {restaurant}, {day} {date} ko {time} baje, {party_size} log, naam {name}, email {email}. Book kar doon? (haan / nahi)",
        "reconfirm": "Mujhe clear haan nahi mila. Kya {restaurant} mein {date} ko {time} baje {party_size} log ke liye book karun? Confirm ke liye haan bolein, ya batayein kya badalna hai.",
        "declined": "Theek hai, book nahi karunga. Kya badalna hai?",
        "booked": "Ho gaya. Booking confirm hai. Booking ID: {booking_id}. {restaurant}, {date} ko {time} baje, {party_size} log.",
        "full": "{date} ko {time} baje jagah nahi hai. Us din khali time: {alternatives}. Kaun sa theek rahega?",
        "full_day": "Us din saari booking full hain. Dusri date bataiye.",
        "no_restaurants": "Iske liye koi restaurant nahi mila. Dusri city ya cuisine bataiye.",
        "no_cuisine": "{city} mein {cuisine} nahi mila, isliye dusra restaurant chuna hai.",
        "past_date": "Ye date nikal chuki hai. Kis date ke liye book karun?",
        "bad_time": "Booking 11:00 se 23:00 ke beech hoti hai. Kaun sa time theek rahega?",
        "bad_input": "Main ise samajh nahi paya. Dobara bataiye.",
        "cancel_need_id": "Kaunsi booking cancel karni hai? Booking ID bataiye.",
        "cancel_need_email": "Booking kis email se hui thi?",
        "cancelled": "Booking {booking_id} cancel ho gayi.",
        "already_cancelled": "Booking {booking_id} pehle hi cancel ho chuki thi.",
        "cancel_not_found": "Is ID aur email se koi booking nahi mili.",
        "error": "Sorry, kuch gadbad ho gayi. Koi booking nahi hui. Dobara try kijiye.",
    },
}


_DAYS = {
    "en": ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"],
    "hi": ["सोमवार", "मंगलवार", "बुधवार", "गुरुवार", "शुक्रवार", "शनिवार", "रविवार"],
}
_MONTHS = {
    "en": ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"],
    "hi": ["जनवरी", "फरवरी", "मार्च", "अप्रैल", "मई", "जून", "जुलाई", "अगस्त", "सितंबर", "अक्टूबर", "नवंबर", "दिसंबर"],
}


def weekday(lang: str, iso: str) -> str:
    return _DAYS.get(lang, _DAYS["en"])[date.fromisoformat(iso).weekday()]


def spoken_date(lang: str, iso: str) -> str:
    d = date.fromisoformat(iso)
    return f"{weekday(lang, iso)} {d.day} {_MONTHS.get(lang, _MONTHS['en'])[d.month - 1]}"


def say(lang: str, key: str, **kw) -> str:
    return T.get(lang, T["en"])[key].format(**kw)
