"""Reply templates in English (en), Hindi in Devanagari (hi) and Roman Hinglish (hinglish).

Dates, times, cities and cuisines are given to say() as raw values (ISO date, "HH:MM", city id) and written the way
people say them: "Saturday 19 December", "8:00 pm" / "रात 8:00 बजे" / "raat 8:00 baje", "Indore" / "इंदौर".
"""
import re
from datetime import date

T = {
    "en": {
        "again_city": "Sorry, I didn't catch the city. I can book in {cities}.",
        "again_date": "Sorry, I didn't catch the date. You can say tomorrow, Saturday or 24 December.",
        "again_time": "Sorry, I didn't catch the time. You can say 7:30 pm or half past seven.",
        "again_time_options": "Which time would you like? Free times: {alternatives}. You can say the time or \"the first one\".",
        "again_party_size": "Sorry, I didn't catch how many people. I can book for 1 to 20, for example: 4 people.",
        "again_customer_name": "Sorry, I didn't catch the name. Please say just the name, for example: Asha Rao.",
        "again_email": "Sorry, I didn't catch the email. You can type it, or say: asha at example dot com.",
        "again_restaurant": "Which restaurant would you like? {list} Say its name or number.",
        "type_it": "I'm still not getting it, so typing may be easier.",
        "which_date": "Do you mean {a} or {b}?",
        "ask_city": "Which city? I have restaurants in {cities}.",
        "ask_restaurant": "These are the restaurants in {city}: {list} Which one would you like? Say its name or number.",
        "ask_date": "Which date would you like?",
        "ask_time": "What time should I book?",
        "ask_party_size": "For how many people?",
        "ask_customer_name": "What name should I save the booking under?",
        "ask_email": "What's your email address?",
        "item": "{n}. {name} ({area}, {cuisine})",
        "item_full": "{n}. {name} ({area}, {cuisine}, full at {time})",
        "item_plain": "{name} ({area})",
        "summary": "Please confirm: {restaurant} in {city}, {date} at {time}, for {party_size}, under the name {name}, email {email}. Shall I book it? (yes / no)",
        "reconfirm": "I didn't catch a clear yes. Do you want me to book {restaurant} on {date} at {time} for {party_size}? Say yes to confirm, or tell me what to change.",
        "declined": "Okay, I won't book that. What would you like to change?",
        "ack": "Okay, {what}.",
        "n_guests": "{n} guests",
        "n_guest": "{n} guest",
        "chg_name": "name {name}",
        "chg_email": "email {email}",
        "ask_number_kind": "Do you mean {guests} or {time}?",
        "booked": "Done. Your booking is confirmed. Booking ID: {booking_id}. {restaurant}, {date} at {time}, for {party_size}.",
        "full": "{time} on {date} is full. Free times that day: {alternatives}. Which one works?",
        "full_at": "{time} on {date} is full at {restaurant}. Free times that day: {alternatives}. Which one works?",
        "full_at_more": "{time} on {date} is full at {restaurant}. Free times there: {alternatives}. Or another restaurant that is free then: {list}. What would you like?",
        "full_day": "That day is fully booked. Please pick another date.",
        "no_restaurants": "I couldn't find a restaurant for that. Try another city or cuisine.",
        "no_cuisine": "I couldn't find {cuisine} in {city}, so I picked another restaurant.",
        "no_cuisine_list": "I couldn't find {cuisine} in {city}, so here is everything there.",
        "no_city": "Sorry, I don't have restaurants in {city} yet. I can book in {cities}. Which city?",
        "past_date": "That date has already passed. Which date would you like?",
        "past_time": "That time has already passed today. What time would you like?",
        "bad_time": "{restaurant} takes bookings from {open} to {close}. What time works?",
        "bad_input": "I couldn't use that. Could you say it again?",
        "cancel_need_id": "What's the booking ID you want to cancel?",
        "cancel_need_email": "What email was the booking made with?",
        "cancel_confirm": "I found booking {booking_id}: {restaurant}, {date} at {time}, for {party_size}. Do you want to cancel it? (yes / no)",
        "cancel_reconfirm": "I didn't catch a clear yes. Say yes to cancel booking {booking_id}, or no to keep it.",
        "cancel_left": "Okay, nothing is cancelled. What would you like to do?",
        "cancel_kept": "Okay, booking {booking_id} stays as it is.",
        "cancelled": "Booking {booking_id} is cancelled.",
        "already_cancelled": "Booking {booking_id} was already cancelled.",
        "cancel_not_found": "I couldn't find a booking with that ID and email.",
        "cancel_limit": "That's too many tries for now. Please wait a while and try again.",
        "error": "Sorry, something went wrong. Nothing was booked. Please try again.",
        # read-back of values only a language model heard (see readback() below); said first in the summary
        "rb_intro": "Please check what I heard: {heard}.",
        "rb_city": "in {city}",
        "rb_cuisine": "{cuisine} food",
        "rb_date": "{date}",
        "rb_time": "at {time}",
        "rb_party_size": "for {n} people",
        "rb_party_size_one": "for 1 person",
        "rb_customer_name": "under the name {name}",
    },
    "hi": {
        "again_city": "माफ़ करें, शहर समझ नहीं आया। मैं इन शहरों में बुक कर सकता हूँ: {cities}।",
        "again_date": "माफ़ करें, तारीख समझ नहीं आई। आप कल, शनिवार या 24 दिसंबर कह सकते हैं।",
        "again_time": "माफ़ करें, समय समझ नहीं आया। आप शाम 7 बजे या साढ़े सात बजे कह सकते हैं।",
        "again_time_options": "कौन सा समय चाहिए? खाली समय: {alternatives}। आप समय बता सकते हैं या \"पहला वाला\" कह सकते हैं।",
        "again_party_size": "माफ़ करें, कितने लोग हैं समझ नहीं आया। 1 से 20 लोगों तक बुक हो सकता है, जैसे: 4 लोग।",
        "again_customer_name": "माफ़ करें, नाम समझ नहीं आया। कृपया सिर्फ़ नाम बताएं, जैसे: आशा राव।",
        "again_email": "माफ़ करें, ईमेल समझ नहीं आया। आप टाइप कर सकते हैं।",
        "again_restaurant": "कौन सा रेस्टोरेंट चाहिए? {list} उसका नाम या नंबर बताएं।",
        "type_it": "मैं अब भी समझ नहीं पा रहा हूँ, टाइप करना आसान रहेगा।",
        "which_date": "{a} या {b}, कौन सी तारीख?",
        "ask_city": "किस शहर में? मेरे पास {cities} में रेस्टोरेंट हैं।",
        "ask_restaurant": "{city} में ये रेस्टोरेंट हैं: {list} कौन सा चाहिए? उसका नाम या नंबर बताएं।",
        "ask_date": "किस तारीख के लिए बुकिंग करनी है?",
        "ask_time": "किस समय के लिए बुकिंग करनी है?",
        "ask_party_size": "कितने लोगों के लिए?",
        "ask_customer_name": "बुकिंग किस नाम से करनी है?",
        "ask_email": "आपका ईमेल क्या है?",
        "item": "{n}. {name} ({area}, {cuisine})",
        "item_full": "{n}. {name} ({area}, {cuisine}, {time} पर भरा हुआ)",
        "item_plain": "{name} ({area})",
        "summary": "कृपया पुष्टि करें: {city} में {restaurant}, {date} को {time}, {party_size} लोगों के लिए, नाम {name}, ईमेल {email}। बुक कर दूं? (हाँ / नहीं)",
        "reconfirm": "मुझे साफ़ हाँ नहीं मिली। क्या {restaurant} में {date} को {time}, {party_size} लोगों के लिए बुक करूं? कन्फर्म करने के लिए हाँ कहें, या बताएं क्या बदलना है।",
        "declined": "ठीक है, बुक नहीं करूंगा। क्या बदलना है?",
        "ack": "ठीक है, {what}।",
        "n_guests": "{n} लोग",
        "n_guest": "{n} लोग",
        "chg_name": "नाम {name}",
        "chg_email": "ईमेल {email}",
        "ask_number_kind": "आपका मतलब {guests} या {time}?",
        "booked": "हो गया। बुकिंग पक्की है। बुकिंग ID: {booking_id}। {restaurant}, {date} को {time}, {party_size} लोग।",
        "full": "{date} को {time} जगह नहीं है। उस दिन खाली समय: {alternatives}। कौन सा ठीक रहेगा?",
        "full_at": "{restaurant} में {date} को {time} जगह नहीं है। उस दिन खाली समय: {alternatives}। कौन सा ठीक रहेगा?",
        "full_at_more": "{restaurant} में {date} को {time} जगह नहीं है। वहाँ खाली समय: {alternatives}। या उस समय खाली दूसरा रेस्टोरेंट: {list} क्या चाहिए?",
        "full_day": "उस दिन सारी बुकिंग भर चुकी हैं। कृपया दूसरी तारीख बताएं।",
        "no_restaurants": "इसके लिए कोई रेस्टोरेंट नहीं मिला। दूसरा शहर या खाना बताएं।",
        "no_cuisine": "{city} में {cuisine} नहीं मिला, इसलिए दूसरा रेस्टोरेंट चुना है।",
        "no_cuisine_list": "{city} में {cuisine} नहीं मिला, इसलिए वहाँ के सभी रेस्टोरेंट दिखा रहा हूँ।",
        "no_city": "माफ़ करें, {city} में अभी मेरे पास रेस्टोरेंट नहीं हैं। मैं {cities} में बुक कर सकता हूँ। कौन सा शहर?",
        "past_date": "यह तारीख निकल चुकी है। किस तारीख के लिए बुक करूं?",
        "past_time": "आज का यह समय निकल चुका है। कौन सा समय ठीक रहेगा?",
        "bad_time": "{restaurant} में बुकिंग {open} से {close} के बीच होती है। कौन सा समय ठीक रहेगा?",
        "bad_input": "मैं इसे समझ नहीं पाया। कृपया दोबारा बताएं।",
        "cancel_need_id": "किस बुकिंग को रद्द करना है? बुकिंग ID बताएं।",
        "cancel_need_email": "बुकिंग किस ईमेल से हुई थी?",
        "cancel_confirm": "बुकिंग {booking_id} मिल गई: {restaurant}, {date} को {time}, {party_size} लोग। क्या इसे रद्द कर दूं? (हाँ / नहीं)",
        "cancel_reconfirm": "मुझे साफ़ हाँ नहीं मिली। बुकिंग {booking_id} रद्द करने के लिए हाँ कहें, रखने के लिए नहीं कहें।",
        "cancel_left": "ठीक है, कुछ रद्द नहीं हुआ। आप क्या करना चाहेंगे?",
        "cancel_kept": "ठीक है, बुकिंग {booking_id} जैसी है वैसी ही रहेगी।",
        "cancelled": "बुकिंग {booking_id} रद्द कर दी गई।",
        "already_cancelled": "बुकिंग {booking_id} पहले ही रद्द हो चुकी थी।",
        "cancel_not_found": "इस ID और ईमेल से कोई बुकिंग नहीं मिली।",
        "cancel_limit": "अभी बहुत कोशिशें हो चुकी हैं। कृपया कुछ देर बाद दोबारा कोशिश करें।",
        "error": "माफ़ करें, कुछ गड़बड़ हो गई। कोई बुकिंग नहीं हुई। कृपया दोबारा कोशिश करें।",
        "rb_intro": "कृपया जांच लें कि मैंने सही सुना: {heard}।",
        "rb_city": "{city} में",
        "rb_cuisine": "{cuisine} खाना",
        "rb_date": "{date}",
        "rb_time": "{time}",
        "rb_party_size": "{n} लोगों के लिए",
        "rb_party_size_one": "1 व्यक्ति के लिए",
        "rb_customer_name": "नाम {name}",
    },
    "hinglish": {
        "again_city": "Sorry, city samajh nahi aayi. Main in cities mein book kar sakta hoon: {cities}.",
        "again_date": "Sorry, date samajh nahi aayi. Aap kal, Saturday ya 24 December bol sakte hain.",
        "again_time": "Sorry, time samajh nahi aaya. Aap shaam 7 baje ya saade saat baje bol sakte hain.",
        "again_time_options": "Kaun sa time chahiye? Khali time: {alternatives}. Aap time bol sakte hain ya \"pehla wala\".",
        "again_party_size": "Sorry, kitne log hain samajh nahi aaya. 1 se 20 log tak book ho sakta hai, jaise: 4 log.",
        "again_customer_name": "Sorry, naam samajh nahi aaya. Sirf naam bataiye, jaise: Asha Rao.",
        "again_email": "Sorry, email samajh nahi aaya. Aap type kar sakte hain.",
        "again_restaurant": "Kaun sa restaurant chahiye? {list} Uska naam ya number bataiye.",
        "type_it": "Main abhi bhi samajh nahi pa raha, type karna aasan rahega.",
        "which_date": "{a} ya {b}, kaun si date?",
        "ask_city": "Kis city mein? Mere paas {cities} mein restaurants hain.",
        "ask_restaurant": "{city} mein ye restaurants hain: {list} Kaun sa chahiye? Uska naam ya number bataiye.",
        "ask_date": "Kis date ke liye booking karni hai?",
        "ask_time": "Kis time ke liye booking karni hai?",
        "ask_party_size": "Kitne log honge?",
        "ask_customer_name": "Booking kis naam se karni hai?",
        "ask_email": "Aapka email kya hai?",
        "item": "{n}. {name} ({area}, {cuisine})",
        "item_full": "{n}. {name} ({area}, {cuisine}, {time} par full)",
        "item_plain": "{name} ({area})",
        "summary": "Confirm kijiye: {city} mein {restaurant}, {date} ko {time}, {party_size} log, naam {name}, email {email}. Book kar doon? (haan / nahi)",
        "reconfirm": "Mujhe clear haan nahi mila. Kya {restaurant} mein {date} ko {time}, {party_size} log ke liye book karun? Confirm ke liye haan bolein, ya batayein kya badalna hai.",
        "declined": "Theek hai, book nahi karunga. Kya badalna hai?",
        "ack": "Theek hai, {what}.",
        "n_guests": "{n} log",
        "n_guest": "{n} log",
        "chg_name": "naam {name}",
        "chg_email": "email {email}",
        "ask_number_kind": "Aapka matlab {guests} ya {time}?",
        "booked": "Ho gaya. Booking confirm hai. Booking ID: {booking_id}. {restaurant}, {date} ko {time}, {party_size} log.",
        "full": "{date} ko {time} jagah nahi hai. Us din khali time: {alternatives}. Kaun sa theek rahega?",
        "full_at": "{restaurant} mein {date} ko {time} jagah nahi hai. Us din khali time: {alternatives}. Kaun sa theek rahega?",
        "full_at_more": "{restaurant} mein {date} ko {time} jagah nahi hai. Wahan khali time: {alternatives}. Ya us time khali dusra restaurant: {list} Kya chahiye?",
        "full_day": "Us din saari booking full hain. Dusri date bataiye.",
        "no_restaurants": "Iske liye koi restaurant nahi mila. Dusri city ya cuisine bataiye.",
        "no_cuisine": "{city} mein {cuisine} nahi mila, isliye dusra restaurant chuna hai.",
        "no_cuisine_list": "{city} mein {cuisine} nahi mila, isliye wahan ke saare restaurants dikha raha hoon.",
        "no_city": "Sorry, {city} mein abhi mere paas restaurants nahi hain. Main {cities} mein book kar sakta hoon. Kaun si city?",
        "past_date": "Ye date nikal chuki hai. Kis date ke liye book karun?",
        "past_time": "Aaj ka ye time nikal chuka hai. Kaun sa time theek rahega?",
        "bad_time": "{restaurant} mein booking {open} se {close} ke beech hoti hai. Kaun sa time theek rahega?",
        "bad_input": "Main ise samajh nahi paya. Dobara bataiye.",
        "cancel_need_id": "Kaunsi booking cancel karni hai? Booking ID bataiye.",
        "cancel_need_email": "Booking kis email se hui thi?",
        "cancel_confirm": "Booking {booking_id} mil gayi: {restaurant}, {date} ko {time}, {party_size} log. Kya ise cancel kar doon? (haan / nahi)",
        "cancel_reconfirm": "Mujhe clear haan nahi mila. Booking {booking_id} cancel karne ke liye haan bolein, rakhne ke liye nahi.",
        "cancel_left": "Theek hai, kuch cancel nahi hua. Aap kya karna chahenge?",
        "cancel_kept": "Theek hai, booking {booking_id} jaisi hai waisi hi rahegi.",
        "cancelled": "Booking {booking_id} cancel ho gayi.",
        "already_cancelled": "Booking {booking_id} pehle hi cancel ho chuki thi.",
        "cancel_not_found": "Is ID aur email se koi booking nahi mili.",
        "cancel_limit": "Abhi bahut koshishen ho chuki hain. Thodi der baad dobara try kijiye.",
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
_CITY_HI = {
    "indore": "इंदौर", "mumbai": "मुंबई", "delhi": "दिल्ली", "bangalore": "बैंगलोर", "pune": "पुणे", "jaipur": "जयपुर",
    "hyderabad": "हैदराबाद", "chennai": "चेन्नई", "kolkata": "कोलकाता", "ahmedabad": "अहमदाबाद",
}
_CUISINE_HI = {
    "north indian": "नॉर्थ इंडियन", "south indian": "साउथ इंडियन", "street food": "स्ट्रीट फूड", "chinese": "चाइनीज़",
    "seafood": "सीफूड", "italian": "इटैलियन", "continental": "कॉन्टिनेंटल", "multi-cuisine": "मल्टी-कुज़ीन",
    "rajasthani": "राजस्थानी", "hyderabadi": "हैदराबादी",
}
_ISO = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_HHMM = re.compile(r"^\d{2}:\d{2}$")


def weekday(lang: str, iso: str) -> str:
    return _DAYS.get(lang, _DAYS["en"])[date.fromisoformat(iso).weekday()]


def spoken_date(lang: str, iso: str) -> str:
    d = date.fromisoformat(iso)
    return f"{weekday(lang, iso)} {d.day} {_MONTHS.get(lang, _MONTHS['en'])[d.month - 1]}"


def spoken_time(lang: str, hhmm: str) -> str:
    """"20:00" -> "8:00 pm", "रात 8:00 बजे", "raat 8:00 baje"."""
    h, m = int(hhmm[:2]), int(hhmm[3:5])
    clock = f"{h % 12 or 12}:{m:02d}"
    if lang not in ("hi", "hinglish"):
        return f"{clock} {'am' if h < 12 else 'pm'}"
    part = 3 if h < 4 else 0 if h < 12 else 1 if h < 16 else 2 if h < 20 else 3
    if lang == "hi":
        return f"{['सुबह', 'दोपहर', 'शाम', 'रात'][part]} {clock} बजे"
    return f"{['subah', 'dopahar', 'shaam', 'raat'][part]} {clock} baje"


def city_name(lang: str, city: str) -> str:
    return _CITY_HI.get(city, city.title()) if lang == "hi" else city.title()


def cuisine_name(lang: str, cuisine: str) -> str:
    return _CUISINE_HI.get(cuisine, cuisine) if lang == "hi" else cuisine.title() if cuisine.islower() else cuisine


CHANGE_ORDER = ("city", "restaurant", "cuisine", "date", "time", "party_size", "customer_name", "email")


def guests(lang: str, n: int) -> str:
    """"5 guests", "1 guest", "5 लोग", "5 log"."""
    return say(lang, "n_guest" if n == 1 else "n_guests", n=n)


def ack_change(lang: str, changes: dict) -> str:
    """What the user just changed, in their language, to put before the new summary: "Okay, 5 guests." / "ठीक है, 5 लोग।" /
    "Theek hai, 5 log." `changes` maps city, restaurant, cuisine, date, time, party_size, customer_name or email to the new value."""
    parts = []
    for k in CHANGE_ORDER:
        v = changes.get(k)
        if v in (None, ""):
            continue
        if k == "party_size":
            parts.append(guests(lang, v))
        elif k == "customer_name":
            parts.append(say(lang, "chg_name", name=v))
        elif k == "email":
            parts.append(say(lang, "chg_email", email=v))
        elif k == "restaurant":
            parts.append(v)
        else:  # city, cuisine, date and time are spoken the way the summary says them
            parts.append(_spoken(lang, k, v))
    return say(lang, "ack", what=", ".join(parts)) if parts else ""


def _spoken(lang: str, key: str, value) -> str:
    if key == "date":
        return spoken_date(lang, value) if isinstance(value, str) and _ISO.match(value) else str(value)
    if key == "time":
        return spoken_time(lang, value) if isinstance(value, str) and _HHMM.match(value) else str(value)
    return city_name(lang, value) if key == "city" else cuisine_name(lang, value)


def say(lang: str, key: str, **kw) -> str:
    return render(T, lang, key, kw)


def readback(lang: str, slots: dict, fields, say_fn=None) -> str:
    """"Please check what I heard: Tuesday 15 December at 8:00 pm, for 4 people." / "कृपया जांच लें कि मैंने सही सुना: ...।"
    for the slots in `fields` (city, cuisine, date, time, party_size, customer_name; only the ones with a value are said).
    `say_fn` is say or the phone say. Only English and Hindi have these lines; any other language is read back in English."""
    say_fn = say_fn or say
    lang = lang if lang in ("en", "hi") else "en"
    parts = []
    for k in ("city", "cuisine", "date", "time", "party_size", "customer_name"):
        v = slots.get(k)
        if k not in fields or v in (None, ""):
            continue
        if k == "party_size":
            parts.append((k, say_fn(lang, "rb_party_size_one" if v == 1 else "rb_party_size", n=v)))
        elif k == "customer_name":
            parts.append((k, say_fn(lang, "rb_customer_name", name=v)))
        else:
            parts.append((k, say_fn(lang, "rb_" + k, **{k: v})))
    heard = ""
    for i, (k, text) in enumerate(parts):
        if i:
            heard += " " if (k == "time" and parts[i - 1][0] == "date") else ", "  # "15 December at 8:00 pm, for 4 people"
        heard += text
    return say_fn(lang, "rb_intro", heard=heard)


def render(table: dict, lang: str, key: str, kw: dict) -> str:
    out = {}
    for k, v in kw.items():
        if k in ("date", "time", "open", "close") and isinstance(v, str) and (_ISO if k == "date" else _HHMM).match(v):
            v = spoken_date(lang, v) if k == "date" else spoken_time(lang, v)
        elif k == "city" and isinstance(v, str):
            v = city_name(lang, v)
        elif k == "cities":
            v = ", ".join(city_name(lang, c) for c in v)
        elif k == "cuisine" and isinstance(v, str):
            v = cuisine_name(lang, v)
        elif k == "alternatives":
            v = ", ".join(spoken_time(lang, t) for t in v)
        out[k] = v
    return table.get(lang, table["en"])[key].format(**out)
