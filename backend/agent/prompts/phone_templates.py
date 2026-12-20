"""Reply templates for phone calls (English and Hindi only).

Phone mode starts from the web templates and replaces what cannot be said on a call: nothing here says "type", "tap" or
"email" and nothing needs a screen. A list is read as "Number 1, name, area, cuisine". A booking id or the last digits of
the caller's number are spoken one character at a time with commas between them, so the voice reads them slowly.
Plain text only, no SSML.
"""
from backend.agent.prompts.templates import T, render


def spell(value: str) -> str:
    """"bk_4a7" -> "b, k, 4, a, 7"; "0042" -> "0, 0, 4, 2". The underscore of a booking id is not spoken."""
    return ", ".join(c for c in str(value) if c != "_")


PHONE = {
    "en": {
        "greeting": "Welcome to Vaiu, the restaurant booking assistant. I can book a table for you. To cancel a booking, just say cancel.",
        "item": "Number {n}, {name}, {area}, {cuisine}",
        "item_full": "Number {n}, {name}, {area}, {cuisine}, full at {time}",
        "item_plain": "{name} in {area}",
        "type_it": "I'm still having trouble understanding. Let me ask again.",
        "summary": "Please confirm: {restaurant} in {city}, {date} at {time}, for {party_size} people, under the name {name}, "
                   "phone number ending {tail}. Shall I book it? Say yes or no.",
        "booked": "Done. Your booking is confirmed. {restaurant}, {date} at {time}, for {party_size} people.",
        "cancel_need_id": "What's the booking ID you want to cancel? Please say it one character at a time, starting with b, k.",
        "cancel_confirm": "I found booking {booking_id}: {restaurant}, {date} at {time}, for {party_size}. Do you want to cancel it? Say yes or no.",
        "cancel_not_found": "I couldn't find a booking with that ID for this phone number.",
        "ask_email": "Which number should I use?",  # never asked: the caller's number is the contact
        "again_email": "Sorry, I didn't catch that.",
        "chg_email": "number {email}",
        "cancel_need_email": "Which booking should I cancel?",
        # the read-back of what only a language model heard: the same wording as the web, said before the summary
        "rb_intro": "Please check what I heard: {heard}.",
    },
    "hi": {
        "greeting": "वाइयू रेस्टोरेंट बुकिंग में आपका स्वागत है। मैं आपके लिए टेबल बुक कर सकता हूँ। बुकिंग रद्द करने के लिए बस रद्द कहें।",
        "item": "नंबर {n}, {name}, {area}, {cuisine}",
        "item_full": "नंबर {n}, {name}, {area}, {cuisine}, {time} पर भरा हुआ",
        "item_plain": "{area} में {name}",
        "type_it": "मुझे अब भी समझने में दिक्कत हो रही है। मैं दोबारा पूछता हूँ।",
        "summary": "कृपया पुष्टि करें: {city} में {restaurant}, {date} को {time}, {party_size} लोगों के लिए, नाम {name}, "
                   "फ़ोन नंबर के आख़िरी चार अंक {tail}। बुक कर दूं? हाँ या नहीं बोलें।",
        "booked": "हो गया। बुकिंग पक्की है। {restaurant}, {date} को {time}, {party_size} लोग।",
        "cancel_need_id": "किस बुकिंग को रद्द करना है? बुकिंग ID एक-एक अक्षर करके बताएं, b, k से शुरू करके।",
        "cancel_confirm": "बुकिंग {booking_id} मिल गई: {restaurant}, {date} को {time}, {party_size} लोग। क्या इसे रद्द कर दूं? हाँ या नहीं बोलें।",
        "cancel_not_found": "इस ID और इस फ़ोन नंबर से कोई बुकिंग नहीं मिली।",
        "ask_email": "मुझे कौन सा नंबर इस्तेमाल करना है?",
        "again_email": "माफ़ करें, मुझे समझ नहीं आया।",
        "chg_email": "नंबर {email}",
        "cancel_need_email": "किस बुकिंग को रद्द करना है?",
        "rb_intro": "कृपया जांच लें कि मैंने सही सुना: {heard}।",
    },
}

TABLE = {lang: {**T[lang], **PHONE[lang]} for lang in PHONE}


def say_phone(lang: str, key: str, **kw) -> str:
    """Like templates.say for a call: English or Hindi (anything else is read as English)."""
    if "booking_id" in kw:
        kw["booking_id"] = spell(kw["booking_id"])
    return render(TABLE, lang if lang in TABLE else "en", key, kw)
