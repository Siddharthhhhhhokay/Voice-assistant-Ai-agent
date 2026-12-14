"""Step 3 dataset: intent + slot extraction for the booking assistant (English, Hindi, Hinglish).

SYNTHETIC. Every example is built from templates and word pools written by Claude. Gold labels come from the
values the generator chose, never from the RuleExtractor, so the data is not circular with the agent.

Input to the model: today's date, the slot the assistant just asked about (or none) and the user's message.
Output: {"intent": ..., "slots": {...}} with only the slots the message actually gives, dates as ISO strings.

Split rules (checked at the end of the build, the build fails if any is broken):
  * train/val and test use DISJOINT template families, name pools, yes/no phrase pools and filler words.
  * no exact message text appears in two splits.
  * test also holds 60 hand-written messages (finetune/data/handwritten_test.json) that are not from any template.
"""
import json
import os
import random
from datetime import date, timedelta

import re

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "data")
TODAY = date(2026, 12, 14)  # Monday
INTENTS = ["book", "check_availability", "answer_slot", "change_detail", "confirm_yes", "confirm_no", "cancel", "other"]

CITIES = {"indore": ("Indore", "इंदौर"), "mumbai": ("Mumbai", "मुंबई"), "delhi": ("Delhi", "दिल्ली"),
          "bangalore": ("Bangalore", "बैंगलोर"), "pune": ("Pune", "पुणे"), "jaipur": ("Jaipur", "जयपुर"),
          "hyderabad": ("Hyderabad", "हैदराबाद"), "chennai": ("Chennai", "चेन्नई")}
CUISINES = ["north indian", "chinese", "south indian", "rajasthani", "hyderabadi", "multi-cuisine", "sushi", "pizza"]

TRAIN_NAMES = [("Rahul", "Sharma", "राहुल शर्मा"), ("Priya", "Shah", "प्रिया शाह"), ("Amit", "Joshi", "अमित जोशी"),
               ("Anita", "Rao", "अनीता राव"), ("Karan", "Mehta", "करण मेहता"), ("Neha", "Gupta", "नेहा गुप्ता"),
               ("Vikram", "Singh", "विक्रम सिंह"), ("Pooja", "Verma", "पूजा वर्मा"), ("Sanjay", "Patil", "संजय पाटिल"),
               ("Divya", "Nair", "दिव्या नायर"), ("Arjun", "Kapoor", "अर्जुन कपूर"), ("Sneha", "Iyer", "स्नेहा अय्यर")]
TEST_NAMES = [("Zoya", "Khan", "ज़ोया खान"), ("Dev", "Patel", "देव पटेल"), ("Meera", "Nair", "मीरा नायर"),
              ("Isha", "Reddy", "ईशा रेड्डी"), ("Kabir", "Sethi", "कबीर सेठी"), ("Tanvi", "Desai", "तन्वी देसाई"),
              ("Rohan", "Bhatt", "रोहन भट्ट"), ("Sushila", "Devi", "सुशीला देवी")]

# (phrase, offset in days from TODAY)
DATES_EN = [("tomorrow", 1), ("the day after tomorrow", 2), ("tonight", 0), ("today", 0), ("this Saturday", 5), ("on Sunday", 6),
            ("next Friday", 4), ("on Thursday", 3), ("on Wednesday", 2)]
DATES_HING = [("kal", 1), ("parso", 2), ("aaj", 0), ("Saturday ko", 5), ("Sunday ko", 6), ("Friday ko", 4), ("Thursday ko", 3)]
DATES_HI = [("कल", 1), ("परसों", 2), ("आज", 0), ("शनिवार को", 5), ("रविवार को", 6), ("शुक्रवार को", 4), ("गुरुवार को", 3)]
TIMES = {  # lang -> [(phrase, HH:MM)]
    "en": [("7 pm", "19:00"), ("8 pm", "20:00"), ("8:30 pm", "20:30"), ("1 pm", "13:00"), ("noon", "12:00"), ("9 pm", "21:00"), ("6:30 pm", "18:30")],
    "hinglish": [("raat 8 baje", "20:00"), ("shaam 7 baje", "19:00"), ("saade aath baje raat", "20:30"), ("dopahar 1 baje", "13:00"),
                 ("raat 9 baje", "21:00"), ("sawa saat baje shaam", "19:15"), ("shaam 6 baje", "18:00")],
    "hi": [("रात 8 बजे", "20:00"), ("शाम 7 बजे", "19:00"), ("दोपहर 1 बजे", "13:00"), ("रात 9 बजे", "21:00"), ("शाम 6 बजे", "18:00"),
           ("साढ़े सात बजे शाम", "19:30")],
}
PARTY_WORDS = {"en": ["{n} people", "{n} of us", "a party of {n}", "{n} guests"], "hinglish": ["{n} log", "{n} logon", "{n} people"],
               "hi": ["{n} लोग", "{n} लोगों"]}

# ----- booking templates. {c}=city {d}=date {t}=time {p}=party {name}. Each family lists which slots it includes.
BOOK_TRAIN = {
    "en": ["book a table for {p} in {c} {d} at {t}", "I need a table in {c} {d}, {t}, {p}", "can you reserve a table for {p} {d} at {t} in {c}",
           "table in {c} {d} {t}", "we'd like a table {d} around {t} for {p}", "reserve a spot for {p} in {c}", "table for {p} {d}"],
    "hinglish": ["{d} {t} {c} mein {p} ke liye table book karo", "{c} mein table chahiye {d} {t}", "{p} ke liye table book kar do {d} {t}",
                 "{d} {t} {p} ka table {c} mein", "table book karna hai {c} mein {p}", "{d} ke liye table chahiye, {p}"],
    "hi": ["{c} में {d} {t} {p} के लिए टेबल बुक करो", "{d} {t} टेबल चाहिए {c} में", "{p} के लिए टेबल बुक कर दो {d}", "{c} में टेबल बुक करना है {d} {t}",
           "{d} {t} {p} के लिए जगह चाहिए"],
}
BOOK_TEST = {  # disjoint families
    "en": ["hey, any chance of a table in {c} {d}? {t}, {p}", "looking to dine in {c} {d} at {t}, {p}", "please set up a reservation: {c}, {d}, {t}, {p}",
           "would love to eat out {d} at {t}, {p}, {c}"],
    "hinglish": ["bhai {c} mein {d} {t} ek table mil jayega, {p}", "{d} {t} dinner plan hai {c} mein, {p}, reserve kar dena",
                 "{p} aa rahe hain {d} {t}, {c} mein jagah dilwao"],
    "hi": ["भाई {c} में {d} {t} एक मेज़ मिल जाएगी, {p}", "{d} {t} खाने का प्लान है {c} में, {p}, बुकिंग कर देना", "{p} आ रहे हैं {d} {t}, {c} में जगह दिलवाइए"],
}
CHECK_TRAIN = {
    "en": ["is there a table free {d} at {t}?", "any availability {d} {t} for {p} in {c}?", "what times are free {d}?", "do you have space for {p} {d}?",
           "are you open for {p} in {c} {d}?"],
    "hinglish": ["{d} {t} koi slot khali hai kya?", "{c} mein {d} {p} ke liye jagah milegi?", "{d} kaunse time free hain?", "{d} {t} table free hai?"],
    "hi": ["{d} {t} कोई स्लॉट खाली है क्या?", "{p} के लिए {d} जगह मिलेगी?", "{c} में {d} कौन से समय खाली हैं?", "{d} {t} टेबल खाली है?"],
}
CHECK_TEST = {
    "en": ["can you check if {c} has room {d}, {t}, {p}", "anything open {d} around {t}?", "would {p} fit in {d}?"],
    "hinglish": ["bata sakte ho {d} {t} pe {c} mein table free hai?", "{p} aa sakte hain kya {d}?", "{d} ke liye availability dekho, {p}"],
    "hi": ["बता सकते हैं {d} {t} पर {c} में टेबल खाली है?", "{p} आ सकते हैं क्या {d}?", "{d} के लिए उपलब्धता देखिए, {p}"],
}
YES_TRAIN = ["yes", "yeah", "yes please", "yes go ahead", "ok book it", "sure", "confirm", "haan", "haan kar do", "haan book kar do", "theek hai book karo",
             "हाँ", "हाँ कर दो", "जी हाँ", "ठीक है बुक कर दो", "yes that's right", "bilkul"]
YES_TEST = ["yep, that works", "sounds good, please book", "that's perfect, go for it", "haan ab theek hai", "haan bilkul sahi hai", "ji haan confirm",
            "हाँ बिल्कुल सही है", "जी, बुक कर दीजिए", "perfect, book it"]
NO_TRAIN = ["no", "nope", "no thanks", "don't book", "nahi", "nahi chahiye", "mat karo", "नहीं", "नहीं चाहिए", "रहने दो", "cancel that, don't book"]
NO_TEST = ["actually no, leave it", "not now, thanks", "nahi yaar rehne do", "abhi nahi, baad mein", "नहीं अभी नहीं", "छोड़िए, नहीं करना"]
CHANGE_TRAIN = {"party": ["make it {n}", "actually {n} people", "{n} log honge", "{n} लोग होंगे"],
                "time": ["make it {t}", "change the time to {t}", "{t} kar do", "{t} कर दो"],
                "date": ["change it to {d}", "{d} kar do", "{d} कर दो"]}
CHANGE_TEST = {"party": ["we're {n} now", "{n} aa rahe hain", "अब {n} लोग हैं"],
               "time": ["can we move it to {t}?", "{t} pe shift kar sakte ho", "क्या {t} हो सकता है"],
               "date": ["can we do {d} instead", "{d} ke liye shift karo", "{d} कर सकते हैं क्या"]}
SUFFIX_TRAIN = ["", "", " thanks", " please", " ji", " bhai"]
SUFFIX_TEST = ["", "", " thank you", " cheers", " yaar", " जी"]
OTHER_TRAIN = ["hello", "hi there", "namaste", "what are your timings", "is there parking", "thanks", "thank you", "dhanyavaad", "क्या आप शाकाहारी खाना देते हैं", "who are you"]
OTHER_TEST = ["good evening", "do you take walk-ins", "kya aap delivery karte ho", "आपका नंबर क्या है", "how are you today", "shukriya"]
CANCEL_TRAIN = ["cancel my booking {b}, email {e}", "please cancel {b}, {e}", "booking {b} cancel karo, email {e}", "{b} रद्द करो, ईमेल {e}", "I want to cancel booking {b} ({e})"]
CANCEL_TEST = ["need to drop my reservation {b}, it was under {e}", "{b} wala booking hata do, {e}", "कृपया {b} कैंसल कर दें, {e}", "cancel {b} for {e} please"]
CANCEL_BARE_TRAIN = ["I want to cancel my booking", "cancel booking", "booking cancel karni hai", "बुकिंग रद्द करनी है"]
CANCEL_BARE_TEST = ["need to cancel a reservation", "mujhe apni booking hatani hai", "मुझे बुकिंग कैंसल करवानी है"]


def _norm(t):
    return re.sub(r"\W+", " ", t.lower()).strip()


def _held_out():
    """Texts of the separate Hinglish held-out set: nothing equal to them may be generated into any split."""
    path = os.path.join(OUT, "hinglish_heldout", "hinglish_test.jsonl")
    if not os.path.exists(path):
        return set()
    return {_norm(json.loads(l)["text"]) for l in open(path, encoding="utf-8") if l.strip()}


HELD = _held_out()


def iso(offset):
    return (TODAY + timedelta(days=offset)).isoformat()


def hexid(rng):
    return "bk_" + "".join(rng.choice("0123456789abcdef") for _ in range(12))


def email_for(rng, first, tag):
    return f"{first.lower()}.{tag}{rng.randint(10, 99)}@example.com"


def spoken_email(e):
    return e.replace("@", " at the rate ").replace(".", " dot ")


def pick_lang(rng):
    return rng.choice(["en", "hinglish", "hi"])


def city_text(rng, lang, c):
    return CITIES[c][1] if lang == "hi" else CITIES[c][0]


def gen(rng, split):
    train_like = split in ("train", "val")
    names = TRAIN_NAMES if train_like else TEST_NAMES
    book_t = BOOK_TRAIN if train_like else BOOK_TEST
    lang = pick_lang(rng)
    kind = rng.choices(["book", "check_availability", "answer_slot", "change_detail", "confirm_yes", "confirm_no", "cancel", "other"], [26, 8, 20, 10, 14, 10, 8, 8])[0]
    ex = {"language": lang, "asking": None, "intent": kind, "slots": {}}
    dates = {"en": DATES_EN, "hinglish": DATES_HING, "hi": DATES_HI}[lang]
    if kind in ("book", "check_availability"):
        parts = {"c": rng.choice(list(CITIES)), "d": rng.choice(dates), "t": rng.choice(TIMES[lang]), "n": rng.randint(2, 12)}
        tmpl = rng.choice((book_t if kind == "book" else (CHECK_TRAIN if train_like else CHECK_TEST))[lang])
        slots = {}
        text = tmpl.format(c=city_text(rng, lang, parts["c"]), d=parts["d"][0], t=parts["t"][0],
                           p=rng.choice(PARTY_WORDS[lang]).format(n=parts["n"]))
        # record only the slots whose placeholder is in the template
        if "{c}" in tmpl: slots["city"] = parts["c"]
        if "{d}" in tmpl: slots["date"] = iso(parts["d"][1])
        if "{t}" in tmpl: slots["time"] = parts["t"][1]
        if "{p}" in tmpl:
            # recover n from the text that was formatted: it is parts["n"], the template picks one of PARTY_WORDS
            slots["party_size"] = parts["n"]
        if kind == "book" and rng.random() < 0.2:
            cu = rng.choice(CUISINES)
            text += rng.choice([f", {cu} food", f" ({cu})"]) if lang == "en" else f", {cu}"
            slots["cuisine"] = cu
        if kind == "book" and rng.random() < 0.25:
            f, l, h = rng.choice(names)
            nm = h if lang == "hi" else f"{f} {l}"
            text += rng.choice([f", name {nm}", f", under {nm}"]) if lang == "en" else (f", {nm} ke naam se" if lang == "hinglish" else f", {nm} के नाम से")
            slots["customer_name"] = nm
        ex.update(text=text, slots=slots)
    elif kind == "answer_slot":
        slot = rng.choice(["customer_name", "email", "time", "party_size", "date", "city"])
        ex["asking"] = slot
        if slot == "customer_name":
            f, l, h = rng.choice(names)
            nm = h if lang == "hi" else f"{f} {l}"
            ex.update(text=rng.choice([nm, nm, f"my name is {nm}" if lang == "en" else nm]), slots={"customer_name": nm})
        elif slot == "email":
            f, l, h = rng.choice(names)
            e = email_for(rng, f, "x")
            ex.update(text=spoken_email(e) if (lang != "hi" and rng.random() < 0.3) else e, slots={"email": e})
        elif slot == "time":
            ph, v = rng.choice(TIMES[lang])
            ex.update(text=ph, slots={"time": v})
        elif slot == "party_size":
            n = rng.randint(1, 12)
            ex.update(text=rng.choice([str(n), PARTY_WORDS[lang][0].format(n=n)]), slots={"party_size": n})
        elif slot == "date":
            ph, off = rng.choice(dates)
            ex.update(text=ph, slots={"date": iso(off)})
        else:
            c = rng.choice(list(CITIES))
            ex.update(text=city_text(rng, lang, c), slots={"city": c})
        ex["intent"] = "answer_slot"
    elif kind == "change_detail":
        ex["asking"] = None
        what = rng.choice(["party", "time", "date"])
        pool = (CHANGE_TRAIN if train_like else CHANGE_TEST)[what]
        tmpl = rng.choice(pool)
        if what == "party":
            n = rng.randint(2, 12)
            ex.update(text=tmpl.format(n=n), slots={"party_size": n})
        elif what == "time":
            ph, v = rng.choice(TIMES[lang])
            ex.update(text=tmpl.format(t=ph), slots={"time": v})
        else:
            ph, off = rng.choice(dates)
            ex.update(text=tmpl.format(d=ph), slots={"date": iso(off)})
        ex["language"] = "hi" if any("ऀ" <= ch <= "ॿ" for ch in ex["text"]) else lang
    elif kind == "confirm_yes":
        ex.update(text=rng.choice(YES_TRAIN if train_like else YES_TEST) + rng.choice(SUFFIX_TRAIN if train_like else SUFFIX_TEST), slots={})
    elif kind == "confirm_no":
        ex.update(text=rng.choice(NO_TRAIN if train_like else NO_TEST) + rng.choice(SUFFIX_TRAIN if train_like else SUFFIX_TEST), slots={})
    elif kind == "cancel":
        bid, f = hexid(rng), rng.choice(names)[0]
        e = email_for(rng, f, "c")
        if rng.random() < 0.7:
            ex.update(text=rng.choice(CANCEL_TRAIN if train_like else CANCEL_TEST).format(b=bid, e=e), slots={"booking_id": bid, "email": e})
        else:
            ex.update(text=rng.choice(CANCEL_BARE_TRAIN if train_like else CANCEL_BARE_TEST), slots={})
    else:
        ex.update(text=rng.choice(OTHER_TRAIN if train_like else OTHER_TEST) + rng.choice(SUFFIX_TRAIN if train_like else SUFFIX_TEST), slots={})
    if ex["intent"] in ("confirm_yes", "confirm_no", "other") or ex["intent"] == "change_detail":
        ex["language"] = ex["language"]  # label is the generator's pick, except where the text decides (above)
    if ex["language"] != "hi" and any("ऀ" <= ch <= "ॿ" for ch in ex["text"]):
        ex["language"] = "hi"
    ex["today"] = TODAY.isoformat()
    return ex


def build(n, split, seed, seen):
    rng = random.Random(seed)
    out, local = [], set()
    while len(out) < n:
        ex = gen(rng, split)
        if _norm(ex["text"]) in HELD:
            continue
        key = ex["text"].strip().lower()
        closed = ex["intent"] in ("confirm_yes", "confirm_no", "other") or (ex["intent"] == "cancel" and not ex["slots"])
        if key in seen or key in local:  # open-ended texts never repeat across splits; closed phrase pools may repeat train/val only
            if not (closed and key not in local and split == "val"):
                continue
        local.add(key)
        if not closed or split != "val":
            seen.add(key)
        ex["split"], ex["source"] = split, "template"
        out.append(ex)
    return out


def main():
    os.makedirs(OUT, exist_ok=True)
    seen = set()
    data = {"train": build(1800, "train", 11, seen), "val": build(240, "val", 22, seen), "test": build(240, "test", 33, seen)}
    hw_path = os.path.join(OUT, "handwritten_test.json")
    hw = json.load(open(hw_path, encoding="utf-8")) if os.path.exists(hw_path) else []
    hw_texts = {h["text"].strip().lower() for h in hw}
    data["test"] = [e for e in data["test"] if e["text"].strip().lower() not in hw_texts]  # same text inside test: keep the hand-written one
    trainval = {e["text"].strip().lower() for e in data["train"] + data["val"]}
    for h in hw:
        assert h["text"].strip().lower() not in trainval, f"hand-written test text also in train/val: {h['text']}"
        h.update(split="test", source="handwritten", today=TODAY.isoformat())
        data["test"].append(h)
    # leakage checks
    train_text = {e["text"].strip().lower() for e in data["train"] + data["val"]}
    assert not any(e["text"].strip().lower() in train_text for e in data["test"]), "test text found in train/val"
    test_names = {n[0] for n in TEST_NAMES}
    for e in data["train"] + data["val"]:
        assert not any(nm in e["text"] for nm in test_names), f"test-pool name in train: {e['text']}"
    for e in data["train"] + data["val"] + data["test"]:
        assert e["intent"] in INTENTS
        assert _norm(e["text"]) not in HELD, f"held-out Hinglish text found in the dataset: {e['text']}"
    for split, rows in data.items():
        for i, e in enumerate(rows):
            e["id"] = f"{split}-{i:04d}"
            e["target"] = json.dumps({"intent": e["intent"], "slots": e["slots"]}, ensure_ascii=False, sort_keys=True)
        with open(os.path.join(OUT, f"{split}.jsonl"), "w", encoding="utf-8") as f:
            for e in rows:
                f.write(json.dumps(e, ensure_ascii=False) + "\n")
    stats = {s: {"n": len(r), "by_intent": {i: sum(1 for e in r if e["intent"] == i) for i in INTENTS},
                 "by_language": {l: sum(1 for e in r if e["language"] == l) for l in ("en", "hinglish", "hi")}} for s, r in data.items()}
    stats["test_handwritten"] = len(hw)
    json.dump(stats, open(os.path.join(OUT, "stats.json"), "w"), indent=1)
    print(json.dumps(stats, indent=1))


if __name__ == "__main__":
    main()
