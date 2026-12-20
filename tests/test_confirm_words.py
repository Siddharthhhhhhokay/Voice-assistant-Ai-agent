"""Everyday yes and no in English, Hindi and Hindi in Roman letters, and the cancel / leave readers.

A yes must be a plain, complete yes. Anything with a change, a condition, a question, a correction ("theek karo" = fix
it) or a word we do not know is never a yes: asking again is cheap, a booking on a wrong yes is not.
"""
import pytest

from backend.agent.confirm import cancel_intent, classify, leave_intent
from backend.agent.nlu import MAX_TEXT, RuleExtractor, detect_language, keep_language
from tests.conftest import run_to_proposal, today

BID = "bk_0123456789ab"

YES = [
    # English
    "yes", "Yes!", "yeah", "yep", "yup", "ya", "y", "yes pls", "yes please", "ok", "okay", "OK.", "okk", "sure", "sure thing",
    "go ahead", "please go ahead", "please proceed", "book it", "book it now", "do it", "go for it", "let's do it",
    "absolutely", "of course", "definitely", "that works", "sounds good", "looks good", "perfect", "alright", "all right",
    "that's right", "that's correct", "i confirm", "yes, I confirm", "yes sir", "yes ma'am", "confirm", "confirmed",
    "yes confirm it", "agreed", "no worries go ahead", "no problem, go ahead", "done", "yessss", "OKKK", "👍", "yes 👍", "✅",
    "👌 thanks",
    # Hindi in Roman letters
    "haan", "Haan.", "ha", "haa", "han", "haanji", "hanji", "hnji", "ji haan", "haan ji", "ji", "theek hai", "thik hai",
    "thik h", "theek h", "haan theek hai", "bilkul", "bilkul sahi", "haan bilkul", "pakka", "haan pakka", "zaroor",
    "haan zaroor", "chalega", "haan chalega", "kar do", "kardo", "book kar do", "book karo", "kar dijiye", "kar dena",
    "ho jaye", "ho jaaye", "haan book kar do", "haan, confirm kar do.", "ok kar do", "ok book kar do", "haan bhai",
    "haan yaar", "ha bhai", "hmm haan", "accha theek hai", "achha haan", "sab theek hai", "haan sab sahi hai", "ekdum sahi",
    "haan theek hai dhanyavaad", "sahi hai", "haan ji bilkul", "perfect hai", "done hai",
    # Hindi
    "हाँ", "हां", "हाँ।", "हां जी।", "जी हाँ", "जी", "ठीक है", "ठीक है।", "हाँ ठीक है", "बिल्कुल", "बिलकुल", "हाँ बिल्कुल",
    "सही है", "सही", "एकदम सही", "कन्फर्म", "कंफर्म", "हाँ कन्फर्म", "ओके", "येस", "यस प्लीज", "पक्का", "जरूर", "ज़रूर",
    "हाँ ज़रूर", "चलेगा", "हाँ चलेगा", "अच्छा ठीक है", "अच्छा हाँ", "हाँ सब सही है", "हाँ ठीक है धन्यवाद",
    "हाँ भाई कर दो", "हाँ यार", "बुक कर दो", "ओके बुक कर दो", "कर दो", "कर दीजिए", "हाँ कर दो", "हां कर दो", "हो जाए",
    "हाँ, बुक कर दो।",
]


@pytest.mark.parametrize("text", YES)
def test_everyday_yes(text):
    assert classify(text) == "yes"


NO = [
    "no", "No.", "nope", "nah", "n", "no thanks", "no thank you", "don't book", "do not book", "i don't want to book",
    "never", "not now", "stop", "cancel", "cancel it", "cancel karo", "wrong", "that's wrong", "not correct", "not ok",
    "of course not", "no way", "not at all", "👎", "❌", "never mind", "forget it", "start over",
    "nahi", "nahin", "nahi nahi", "nai", "nahi chahiye", "nahi karna", "mat karo", "mat karna", "galat hai", "galat",
    "bilkul nahi", "bilkul mat karo", "ji nahi", "ji nahin", "theek nahi hai", "yeh theek nahi hai", "sahi nahi", "rehne do",
    "rahne do", "rehne dijiye", "chhodo", "chodo", "chhod do", "jaane do", "na", "na na", "na, rehne do",
    "नहीं", "नही", "नहीं।", "नहीं नहीं", "नहीं चाहिए", "मत करो", "ना", "ना ना", "नो", "जी नहीं", "बिल्कुल नहीं",
    "बिलकुल नही", "नहीं यह ठीक नहीं है", "ठीक नहीं है", "सही नहीं है", "गलत है", "गलत", "रहने दो", "रहने दीजिए", "छोड़ो",
    "छोड़ दो", "जाने दो", "रद्द", "रद्द करो", "कैंसल", "कैंसिल", "कैन्सल", "कैंसल करो", "कैंसिल कर दो",
]


@pytest.mark.parametrize("text", NO)
def test_everyday_no(text):
    assert classify(text) == "no"


NOT_A_YES = [
    # fix / change / correction: "theek karo" means "fix it" and is never a yes
    "ठीक करो", "ठीक कर दो", "ठीक कीजिए", "सही करो", "सही कर दो", "theek karo", "theek kar do", "thik karo", "sahi karo",
    "sahi kar do", "theek se karo", "ठीक से करो", "haan theek karo",
    # change, condition, hesitation
    "yes but make it 8", "okay wait", "yes no", "haan lekin 4 log", "yes change the time", "yes actually", "ok but not 8",
    "yes if it is free", "yes only if we get a window seat", "agar ho sake to haan", "haan par time badal do",
    "Haan haan, theek hai... par ek minute, time badal do.", "sure, actually change the date", "हाँ लेकिन 4 लोग",
    "हाँ पर समय बदलो", "ठीक है लेकिन", "maybe", "perhaps", "shayad", "शायद", "not sure", "pata nahi", "पता नहीं",
    "i am not sure", "hmm", "umm", "accha", "अच्छा", "achha", "hold on", "one second", "ek minute", "ruko", "रुको",
    # questions, also with a question mark
    "ok?", "yes?", "haan?", "हाँ?", "kya", "क्या", "what time was that", "is it ok", "is it okay?", "can I cancel later?",
    "can i cancel later if plans change", "kya ye theek hai", "kya yeh sahi hai", "kab", "kitne baje", "why", "क्यों",
    "kal hi hai na", "4 log hi hain na?", "hai na", "ठीक है ना", "theek hai na",
    # a yes with extra content or an opposite sign
    "yes I want to book for friends too", "haan 7 baje", "haan 4 log", "haan Ravi Shah", "7 baje hi theek hai", "yes 8 pm",
    "yes and also a window seat", "ok 👎", "yes ❌", "👍 👎", "yeah right", "ha ha", "hmm no", "ok nahi",
    "tell me about the weather", "yes please call me", "haan mera naam Rahul hai", "no problem", "no worries",
    "koi problem nahi", "koi baat nahi", "dont worry", "thanks", "thank you", "please", "bhai", "धन्यवाद", "😊", "🙏",
    "cancel mat karo", "don't cancel", "cancel nahi karna", "कैंसल मत करो", "can I cancel?", "should I cancel",
    "", "   ", "...", "!!!", "।", "हाँ नहीं", "ji haan nahi", "do", "karo", "kar", "book", "to", "ab",
]


@pytest.mark.parametrize("text", NOT_A_YES)
def test_never_a_yes(text):
    assert classify(text) != "yes"


@pytest.mark.parametrize("text", [
    "yes but make it 8", "haan lekin 4 log", "ठीक करो", "theek karo", "ok?", "maybe", "hmm", "what time was that",
    "can I cancel later?", "kal hi hai na", "no problem", "yeah right", "haan 7 baje", "", "ok 👎",
])
def test_unclear_is_unclear_not_no(text):
    """Re-asking is the right answer to these; a "no" would throw the proposal away."""
    assert classify(text) == "unclear"


@pytest.mark.parametrize("extra", ["banana", "7 baje", "4 people", "Ravi", "but", "lekin", "?", "👎", "nahi", "not sure", "change the time",
                                   "theek karo", "kya", "if", "ruko", "cancel mat karo"])
@pytest.mark.parametrize("text", YES)
def test_anything_added_to_a_yes_makes_it_not_a_yes(text, extra):
    """The strict part: a yes plus any other content, doubt, question or opposite is asked again."""
    assert classify(f"{text} {extra}") != "yes"
    assert classify(f"{extra} {text}") != "yes"


_DO_IT_TAILS = ["karo", "kar do", "kardo", "krdo", "kardijiye", "kar dijiye", "kar dena", "kijiye", "dijiye", "करो", "कर दो", "कर दीजिए"]
_MEANS_DO_IT = {"ok", "okay", "okk", "oki", "k", "kk", "yes", "yeah", "yep", "yup", "ya", "y", "sure", "confirm", "confirmed", "haan",
                "han", "haa", "ha", "hn", "haanji", "hanji", "hnji", "ji", "jee", "pakka", "zaroor", "bilkul", "done", "proceed",
                "हाँ", "हां", "जी", "ओके", "येस", "यस", "पक्का", "जरूर", "कन्फर्म", "बिल्कुल", "बिलकुल"}
_SPELLINGS = {"bilkull", "haanjee", "haji", "hnn", "jii", "jaroor", "jarur", "jroor", "zarur", "yess", "yupp", "yah", "yea", "okie",
              "ऑके", "ओकै", "कंफर्म", "कनफर्म", "हांजी", "हाँजी", "हा", "यैस", "kardo", "krdo", "kardijiye"}
_ADJECTIVES = ["theek", "thik", "thek", "sahi", "correct", "fine", "perfect", "great", "alright", "exactly", "absolutely", "definitely",
               "certainly", "agreed", "chalega", "ठीक", "सही", "चलेगा", "bilkul sahi", "ekdum sahi", "all good", "looks good", "sounds good",
               "that works", "thats right", "thats correct", "एकदम सही", "ठीक रहेगा", "theek rahega"]


@pytest.mark.parametrize("tail", _DO_IT_TAILS)
@pytest.mark.parametrize("word", _ADJECTIVES)
def test_an_adjective_followed_by_a_do_verb_means_fix_it_never_yes(word, tail):
    assert classify(f"{word} {tail}") != "yes"


@pytest.mark.parametrize("tail", _DO_IT_TAILS)
@pytest.mark.parametrize("word", sorted(_MEANS_DO_IT))
def test_a_word_that_means_do_it_stays_a_yes_with_a_do_verb(word, tail):
    assert classify(f"{word} {tail}") == "yes"


def test_every_single_word_yes_is_either_do_it_or_blocked_before_a_do_verb():
    """Every one-word yes in the lexicon followed by karo / kar do / kardijiye ...: only the do-it words stay yes."""
    from backend.agent.confirm import _YES

    for word in sorted({p[0] for p in _YES if len(p) == 1}):
        for tail in _DO_IT_TAILS:
            if classify(f"{word} {tail}") == "yes":
                assert word in _MEANS_DO_IT | _SPELLINGS, f"{word} {tail}"


def test_unicode_spellings_are_one_word():
    # nukta, chandrabindu and anusvara, the combined and the split forms, and the danda
    assert classify("ज़रूर") == classify("जरूर") == "yes"
    assert classify("हाँ") == classify("हां") == "yes"
    assert classify("ज़रूर।") == "yes"
    assert classify("ok॥") == "yes"
    assert classify("हाँ। बुक कर दो।") == "yes"
    assert classify("नहीं।") == "no"


def test_very_long_text_is_never_a_yes_and_is_fast():
    assert classify("yes " * 50) == "unclear"
    assert classify("हाँ " * 100000) == "unclear"


# ---- the same words reach the agent through the whole chat ---------------------------------------------------------
@pytest.mark.parametrize("reply", ["book kar do", "हाँ।", "haanji", "go ahead", "ओके", "yes sir", "kar do", "ho jaye", "chalega"])
def test_everyday_yes_books_in_a_chat(agent, store, reply):
    run_to_proposal(agent)
    out = agent.chat("s1", reply)
    assert out["booking"] is not None and store.count_confirmed() == 1


@pytest.mark.parametrize("reply", [
    "ठीक करो", "सही करो", "theek karo", "ok 👎", "ok?", "yeah right", "kal hi hai na", "haan 7 baje", "can I cancel later?",
    "no problem", "cancel mat karo", "yes but 4 people", "maybe", "पता नहीं",
])
def test_not_a_clear_yes_never_books_in_a_chat(agent, store, reply):
    run_to_proposal(agent)
    out = agent.chat("s1", reply)
    assert store.count_confirmed() == 0 and out["booking"] is None
    assert not any(t[0] == "book" for t in out["tool_log"])


@pytest.mark.parametrize("reply", ["rehne do", "छोड़ो", "नहीं।", "कैंसल", "कैंसिल", "bilkul nahi", "ji nahi"])
def test_everyday_no_declines_in_a_chat(agent, store, reply):
    run_to_proposal(agent)
    out = agent.chat("s1", reply)
    assert store.count_confirmed() == 0 and out["stage"] == "collecting"


# ---- cancel_intent ------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("text", [
    "cancel", "cancel my booking", "I want to cancel", "please cancel it", "cancel the reservation", "can i cancel the reservation",
    "I'd like to cancel my booking", "cancel that booking", f"cancel {BID} rahul@example.com", f"{BID} cancel",
    "cancel booking", "radd karo", "booking radd karni hai", "booking cancel karni hai", "meri booking cancel kar do",
    "mujhe booking cancel karwani hai", "cancel kardo", "cancel kijiye", "meri booking hatao", "booking hata do",
    "booking nahi chahiye ab", "delete my booking", "remove my reservation", "kya main booking cancel kar sakta hoon",
    "रद्द", "रद्द करो", "बुकिंग रद्द करनी है", "बुकिंग कैंसल करनी है", "कैंसल", "कैंसिल कर दो", "बुकिंग कैन्सल करना है",
    "मेरी बुकिंग हटा दो", "बुकिंग निरस्त करें", "बुकिंग कैंसल करनी है।", "cancel।", "cancel it, no wait, actually cancel it",
    "don't know the id, but cancel it", f"{BID} ko cancel karna hai",
])
def test_cancel_intent_cancel(text):
    assert cancel_intent(text) == "cancel"


@pytest.mark.parametrize("text", [
    "I don't want to cancel", "please do not cancel", "don't cancel", "dont cancel it", "never cancel", "no need to cancel",
    "I do not want to cancel my booking", f"I don't want to cancel {BID} rahul@example.com", f"please do not cancel {BID}, my email is rahul@example.com",
    f"{BID} rahul@example.com cancel nahi karna", f"cancel mat karo {BID} ravi@gmail.com", f"{BID} ko cancel mat karna ravi@gmail.com",
    "cancel mat karo", "cancel mat karna", "cancel nahi karna", "cancel nahi karni", "cancel karne ki zaroorat nahi hai",
    "booking cancel nahi karni", "mujhe cancel nahi karwana", "cancel nahi chahiye", "cancel rehne do", "cancel it, no wait, don't cancel",
    "कैंसल मत करो", "रद्द मत करना", "बुकिंग कैंसल नहीं करनी", "कैंसल नहीं करना है", "meri booking rakho",
])
def test_cancel_intent_keep(text):
    assert cancel_intent(text) == "keep"


@pytest.mark.parametrize("text", [
    "", "hello", "book a table in delhi", "i want to change my booking", "what is the cancellation policy",
    "can i cancel later if plans change", "can I cancel later?", "can i cancel for free", "should I cancel",
    f"should I cancel {BID}? rahul@example.com", "what if I cancel", "how do I cancel", "when can i cancel",
    "if i need to cancel i will call", "I might cancel", "maybe cancel", "thinking of cancelling", "I'll cancel later",
    "my plan got cancelled", "the flight was cancelled", "I cancelled it already", "mera plan cancel ho gaya", "cancel ho gayi",
    "booking cancel kar diya", "maine cancel kar di", "cancel that, Mumbai instead", "cancel the 8 pm, make it 9 instead",
    "cancellation fee kitna hai", "agar cancel karna ho to", "cancel kab tak free hai",
    "baad mein cancel karunga", "kya main baad mein cancel kar sakta hoon", "kya cancel karna padega",
    "क्या मैं बाद में कैंसल कर सकता हूँ", "अगर कैंसल करना हो तो", "प्लान कैंसल हो गया", "कैंसल कब तक फ्री है",
    "delete", "remove the onions", "hatao", "table for 2",
])
def test_cancel_intent_none(text):
    assert cancel_intent(text) is None


def test_cancel_intent_ignores_digits_and_words_inside_an_id_or_an_email():
    assert cancel_intent(f"cancel {BID} no.problem@example.com") == "cancel"
    assert cancel_intent(f"I dont know my email, cancel {BID}") == "cancel"


def test_rule_extractor_cancel_follows_cancel_intent():
    ex = RuleExtractor(today)
    assert ex.extract("बुकिंग कैंसल करनी है").cancel is True
    assert ex.extract(f"cancel it {BID} a@b.com").cancel is True
    assert ex.extract(f"cancel it {BID.upper()} a@b.com").booking_id == BID  # an upper case id is the same id
    for text in ["can i cancel later if plans change", "cancel mat karo", f"I don't want to cancel {BID} rahul@example.com",
                 "mera plan cancel ho gaya", "should I cancel"]:
        assert ex.extract(text).cancel is False


@pytest.mark.parametrize("text", [
    f"I don't want to cancel {BID} rahul@example.com", f"please do not cancel {BID}, my email is rahul@example.com",
    f"should I cancel {BID}? rahul@example.com", f"cancel mat karo {BID} rahul@example.com",
    f"{BID} rahul@example.com cancel nahi karna", f"dont cancel {BID} rahul@example.com", f"{BID} ko cancel mat karna rahul@example.com",
    f"{BID} कैंसल मत करो rahul@example.com",
])
def test_a_negated_or_hypothetical_cancel_never_cancels_a_booking(agent, store, text):
    out = run_to_proposal(agent)
    booked = agent.chat("s1", "yes")["booking"]
    assert booked["status"] == "confirmed"
    out = agent.chat("s2", text.replace(BID, booked["booking_id"]))
    assert store.count_confirmed() == 1 and out["stage"] != "cancelling"
    assert not any(t[0] == "cancel" for t in out["tool_log"])


def test_a_clear_cancel_still_cancels(agent, store):
    run_to_proposal(agent)
    booked = agent.chat("s1", "yes")["booking"]
    agent.chat("s2", f"cancel {booked['booking_id']} rahul@example.com")
    agent.chat("s2", "yes")  # the agent reads the booking back and asks first
    assert store.count_confirmed() == 0


# ---- leave_intent -------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("text", [
    "never mind", "nevermind", "Never mind.", "actually never mind", "forget it", "forget about it", "leave it", "drop it",
    "start over", "start again", "let's start from scratch", "go back", "stop", "quit", "exit", "please stop",
    "i changed my mind", "restart", "please restart", "reset", "rehne do", "rahne do", "nahi rehne do", "rehne dijiye", "chhodo", "chodo", "chhod do", "jaane do",
    "koi baat nahi", "mann badal gaya", "shuru se", "dobara shuru karo", "naye sire se", "रहने दो", "छोड़ो", "छोड़ो।",
    "रहने दीजिए", "छोड़ दो", "जाने दो", "कोई बात नहीं", "मन बदल गया", "फिर से शुरू", "शुरू से करते हैं", "रहने दो, कैंसल",
])
def test_leave_intent_yes(text):
    assert leave_intent(text) is True


@pytest.mark.parametrize("text", [
    "", "book a table in delhi tomorrow", "yes", "haan", "cancel my booking", "don't forget it", "do not leave it",
    "never forget it", "mat chhodo", "stop at 8", "the back table please", "forget my name", "I am starting at 8", "restart at 9", "reset the time to 8", "back table please",
    "8 baje", "नहीं", "no",
])
def test_leave_intent_no(text):
    assert leave_intent(text) is False


# ---- language: English or Hindi only. Roman letters are English, Devanagari is Hindi ----------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("text", [
    "Rahul bol raha hoon", "Anita bol rahi hoon", "main Rahul Sharma bol raha hoon", "aane wale shanivar ko",
    "hum char adult aur do bacche honge", "delhi mein karte hain", "kya aap mere liye ek table rakh sakte ho", "kal ke liye",
    "cancel kardo", "mera naam Rahul hai", "sirf Rahul", "chalega",
])
def test_roman_hindi_is_english_for_the_reply_language(text):
    assert detect_language(text) == "en"  # Hinglish is not a mode any more; the rules still read these words as slots


@pytest.mark.parametrize("text", [
    "book a table for two in pune tomorrow at 8", "my name is Rahul Sharma", "yes", "hello", "I want a window seat", "rahul@gmail.com",
    "Ravi Kar", "Abhi", "Abhi Sharma", "Rahi Patel", "Shakti", "Sakti Roy", "Bade", "Ko Lee", "mere", "a mere 4 people",
    "my name is Abhi", "Is the main course vegetarian", "can you do 9 pm", "we will be 4 people", "no thanks, that works for me",
    "please book the table", "Ko Lee", "What time do you close", "tomorrow", "Pune",
])
def test_plain_english_stays_english(text):
    assert detect_language(text) == "en"


def test_hindi_script_is_hindi():
    assert detect_language("राहुल") == "hi" and detect_language("हाँ।") == "hi"


@pytest.mark.parametrize("text", ["Rahul", "yes", "ok", "rahul@gmail.com", "4", "Pune", "tomorrow", "Rahul Sharma", "8 pm", "no thanks"])
@pytest.mark.parametrize("previous", ["hi"])
def test_a_short_english_looking_reply_keeps_the_conversation_language(text, previous):
    assert keep_language(text, previous) == previous


@pytest.mark.parametrize("text", [
    "I would like to book a table for two please", "can you please book it for tomorrow", "what is your cancellation policy",
    "please switch to English, I do not understand",
])
def test_a_clear_switch_to_english_is_followed(text):
    assert keep_language(text, "hi") == "en"


def test_keep_language_follows_the_text_when_it_is_not_english():
    assert keep_language("kal shaam 7 baje", "en") == "en"  # Roman letters: English
    assert keep_language("हाँ", "en") == "hi" and keep_language("हाँ", None) == "hi"
    assert keep_language("hello", None) == "en"


@pytest.mark.parametrize("previous", ["hinglish", "", None, "fr"])
def test_an_old_or_unknown_stored_language_becomes_english(previous):
    assert keep_language("yes", previous) == "en" and keep_language("kal shaam 7 baje", previous) == "en"
    assert keep_language("हाँ", previous) == "hi"


# ---- the danda and long input through the rule extractor -----------------------------------------------------------
@pytest.mark.parametrize("text,field,value", [
    ("चार।", "party_size", 4), ("4।", "party_size", 4), ("इंदौर में कल शाम 7 बजे 4 लोग।", "party_size", 4),
    ("इंदौर में कल शाम 7 बजे 4 लोग।", "date", "2026-12-15"),
])
def test_danda_is_punctuation_in_the_rule_extractor(text, field, value):
    assert getattr(RuleExtractor(today).extract(text, asking="party_size" if field == "party_size" else None), field) == value


def test_danda_when_a_date_is_asked():
    ex = RuleExtractor(today)
    assert ex.extract("कल।", asking="date").date == "2026-12-15"
    assert ex.extract("परसों।", asking="date").date == "2026-12-16"


def test_the_rule_extractor_reads_only_the_start_of_a_very_long_message():
    import time

    start = time.time()
    s = RuleExtractor(today).extract("table for 4 tomorrow 7 pm in indore " + "a " * 50000)
    assert time.time() - start < 5 and s.party_size == 4 and s.city == "indore"
    assert MAX_TEXT >= 200
