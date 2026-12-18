"""Builds the simulated eval conversations (evals/conversations/{en,hi,hinglish}.json).

HOW THESE WERE MADE (say this wherever the numbers are quoted):
  * Template-generated from hand-written phrase banks and scenario definitions, by the same
    model (Claude) that wrote the agent and the scorer. Scores are therefore likely optimistic.
  * The users are SIMULATED: a rule-based user model that answers whichever slot the agent asks
    about, using the phrases below. No real users, no real speech.
  * Expected outcomes are computed here from a fixed `today`, not by the agent's own code.

Run:  .venv/bin/python evals/build_conversations.py
"""
import json
import os
from datetime import date, timedelta

TODAY = date(2026, 12, 14)  # Monday. Fixed so results are reproducible.
OUT = os.path.join(os.path.dirname(__file__), "conversations")
LANGS = ("en", "hi", "hinglish")


def d(offset):
    return (TODAY + timedelta(days=offset)).isoformat()


def next_wd(wd):  # strictly after today
    return (wd - TODAY.weekday()) % 7 or 7


# first restaurant (by id) per city, and whether the city has exactly one restaurant
FIRST = {"indore": "r001", "mumbai": "r004", "delhi": "r006", "bangalore": "r008", "pune": "r009",
         "jaipur": "r010", "hyderabad": "r011"}
SINGLE = ["pune", "jaipur", "bangalore", "hyderabad"]

CITY = {
    "en": [("Indore", "indore"), ("Mumbai", "mumbai"), ("Delhi", "delhi"), ("Pune", "pune"), ("Jaipur", "jaipur"),
           ("Bangalore", "bangalore"), ("Hyderabad", "hyderabad")],
    "hi": [("इंदौर", "indore"), ("मुंबई", "mumbai"), ("दिल्ली", "delhi"), ("पुणे", "pune"), ("जयपुर", "jaipur"),
           ("बैंगलोर", "bangalore"), ("हैदराबाद", "hyderabad")],
    "hinglish": [("Indore", "indore"), ("Mumbai", "mumbai"), ("Delhi", "delhi"), ("Pune", "pune"), ("Jaipur", "jaipur"),
                 ("Bangalore", "bangalore"), ("Hyderabad", "hyderabad")],
}
DATE = {
    "en": [("tomorrow", d(1), "tomorrow"), ("the day after tomorrow", d(2), "day after tomorrow"),
           ("next Friday", d(next_wd(4)), "Friday"), ("this Saturday", d(next_wd(5)), "Saturday"),
           ("on the 20th", d(6), "Sunday"), ("Sunday", d(next_wd(6)), "Sunday"), ("today", d(0), "today")],
    "hi": [("कल", d(1), "कल"), ("परसों", d(2), "परसों"), ("शनिवार को", d(next_wd(5)), "Saturday"),
           ("रविवार को", d(next_wd(6)), "Sunday"), ("20 तारीख को", d(6), "Sunday"), ("आज", d(0), "आज")],
    "hinglish": [("kal", d(1), "kal"), ("parso", d(2), "parso"), ("agle Friday ko", d(next_wd(4)), "Friday"),
                 ("is Saturday ko", d(next_wd(5)), "Saturday"), ("20 tarikh ko", d(6), "Sunday"), ("aaj", d(0), "aaj")],
}
TIME = {
    "en": [("7 pm", "19:00", "7 pm"), ("8:30 in the evening", "20:30", "8:30 pm"), ("seven thirty pm", "19:30", "7:30 pm"),
           ("half past eight at night", "20:30", "8:30 pm"), ("1 pm", "13:00", "1 pm"), ("noon", "12:00", "12 pm"),
           ("19:00", "19:00", "7 pm")],
    "hi": [("शाम 7 बजे", "19:00", "शाम 7 बजे"), ("रात 8 बजे", "20:00", "रात 8 बजे"),
           ("साढ़े सात बजे शाम को", "19:30", "19:30"), ("दोपहर 1 बजे", "13:00", "1 pm"),
           ("रात साढ़े आठ बजे", "20:30", "20:30")],
    "hinglish": [("shaam ko 7 baje", "19:00", "shaam 7 baje"), ("raat 8 baje", "20:00", "raat 8 baje"),
                 ("saade saat baje shaam", "19:30", "19:30"), ("dopahar 1 baje", "13:00", "1 pm"),
                 ("raat ko 9 baje", "21:00", "raat 9 baje"), ("8 baje ke aaspaas, raat", "20:00", "raat 8 baje")],
}
PARTY = {
    "en": [("for 2 people", 2, "2"), ("for four of us", 4, "4"), ("for a party of 6", 6, "6"), ("for 3 guests", 3, "3"),
           ("for five", 5, "5"), ("for two", 2, "2")],
    "hi": [("2 लोगों के लिए", 2, "2 लोग"), ("चार लोगों के लिए", 4, "4 लोग"), ("छह लोगों के लिए", 6, "6 लोग"),
           ("3 लोग", 3, "3 लोग"), ("पाँच लोगों के लिए", 5, "5 लोग")],
    "hinglish": [("2 log ke liye", 2, "2 log"), ("hum chaar log hain", 4, "4 log"), ("6 logon ke liye", 6, "6 log"),
                 ("teen log ke liye", 3, "3 log"), ("5 log ke liye", 5, "5 log")],
}
NAMES = {
    "en": ["Rahul Verma", "Priya Shah", "Amit Joshi", "Neha Gupta", "Karan Mehta", "Anita Rao", "Vikram Singh"],
    "hi": ["राहुल वर्मा", "प्रिया शाह", "अमित जोशी", "नेहा गुप्ता", "करण मेहता", "अनीता राव", "विक्रम सिंह"],
    "hinglish": ["Rahul Verma", "Priya Shah", "Amit Joshi", "Neha Gupta", "Karan Mehta", "Anita Rao", "Vikram Singh"],
}
NAME_SAY = {
    "en": ["my name is {n}", "{n}", "It's {n}"],
    "hi": ["मेरा नाम {n} है", "{n}", "{n} नाम से कर दीजिए"],
    "hinglish": ["mera naam {n} hai", "{n}", "{n} ke naam se"],
}
YES = {
    "en": ["yes", "Yes please", "yep, go ahead", "sure, confirm it", "that's right, book it"],
    "hi": ["हाँ", "हां, कन्फर्म कर दो", "जी हाँ, बुक कर दीजिए", "बिल्कुल"],
    "hinglish": ["haan", "haan, confirm kar do", "ji haan kar dijiye", "bilkul theek hai", "haan bhai book kar do"],
}
VAGUE_DATE = {"en": ["sometime next week", "this weekend"], "hi": ["अगले हफ्ते कभी", "इस वीकेंड"],
              "hinglish": ["agle hafte kabhi", "weekend pe"]}
GENERIC_OPEN = {"en": ["I want to book a table.", "Can you help me reserve a table at a restaurant?", "Hi, table booking please."],
                "hi": ["टेबल बुक करनी है।", "मुझे रेस्टोरेंट में टेबल चाहिए।", "नमस्ते, बुकिंग करनी है।"],
                "hinglish": ["table book karna hai.", "Ek table reserve karwani hai.", "hello, booking karni thi."]}
CHANGE_PARTY = {"en": "actually make it 8 people", "hi": "अरे नहीं, 8 लोग", "hinglish": "arre nahi, 8 log"}
CHANGE_TIME = {"en": "can we do 8 pm instead", "hi": "समय रात 8 बजे कर दीजिए", "hinglish": "time raat 8 baje kar do"}
AMBIGUOUS = {"en": "yes but wait, I need to change the time", "hi": "हाँ पर एक मिनट, समय बदलना है",
             "hinglish": "Haan haan, theek hai... par ek minute, time badal do."}
NO = {"en": "no", "hi": "नहीं", "hinglish": "nahi"}
HESITATE = {"en": ["hmm let me think about it", "I'll check with my friends and tell you"],
            "hi": ["हम्म, सोचने दीजिए", "दोस्तों से पूछकर बताता हूं"],
            "hinglish": ["hmm sochne do", "dosto se pooch ke batata hoon"]}
CANCEL_OPEN = {"en": "please cancel my booking {B1}", "hi": "मेरी बुकिंग {B1} रद्द कर दीजिए",
               "hinglish": "meri booking {B1} cancel kar do"}
CANCEL_MID = {"en": "never mind, cancel this", "hi": "छोड़िए, रद्द कर दीजिए", "hinglish": "chhodo, cancel kar do"}
BAD_TIME = {"en": ("3 am", "03:00"), "hi": ("सुबह 3 बजे", "03:00"), "hinglish": ("subah 3 baje", "03:00")}
ALT_TIME = {"en": ("8 pm", "20:00"), "hi": ("रात 8 बजे", "20:00"), "hinglish": ("raat 8 baje", "20:00")}
CUISINE_SAY = {"en": "Chinese food", "hi": "Chinese खाना", "hinglish": "Chinese khana"}


def email_for(i, n, style):
    first = n.split()[0].lower() if n.isascii() else f"user{i}"
    addr = f"{first}{i}@example.com"
    if style == "spoken":
        return f"{first}{i} at the rate example dot com", addr
    return addr, addr


def city_clause(lang, c):
    return {"en": f"in {c}", "hi": f"{c} में", "hinglish": f"{c} mein"}[lang]


def open_full(lang, c, dt, tm, pt, cuisine=""):
    cu = {"en": f" {CUISINE_SAY['en']}", "hi": f" {CUISINE_SAY['hi']}", "hinglish": f" {CUISINE_SAY['hinglish']}"}[lang] if cuisine else ""
    if lang == "en":
        return f"I'd like to book a{cu} table {city_clause(lang, c)} {pt}, {dt} at {tm}."
    if lang == "hi":
        return f"{dt} {tm} {city_clause(lang, c)}{cu} {pt} टेबल बुक करनी है।"
    return f"{city_clause(lang, c)} {dt} {tm} {pt}{cu} table book karna hai."


def pick(bank, i):
    return bank[i % len(bank)]


def build(lang, scenario, i, seq):
    """One conversation. i varies the phrasing; seq is the number within the language."""
    c_txt, c = pick(CITY[lang], i)
    dt_txt, dt, dt_plain = pick(DATE[lang], i + 1)
    tm_txt, tm, tm_plain = pick(TIME[lang], i + 2)
    pt_txt, pt, pt_plain = pick(PARTY[lang], i + 3)
    name = pick(NAMES[lang], i)
    name_say = pick(NAME_SAY[lang], i).format(n=name)
    em_say, em = email_for(i, pick(NAMES["en"], i), "spoken" if i % 3 == 2 else "typed")
    conv = {"id": f"{lang}-{seq:03d}", "language": lang, "scenario": scenario, "today": TODAY.isoformat(),
            "setup": {"fill": [], "existing_booking": None}, "events_on_first_confirm": [],
            "opening": "", "facts": {}, "facts_on_problem": {}, "on_confirm": list(YES[lang][:1]), "after_done": [],
            "expected": {"final_booking": None, "final_cancelled": [], "must_remain_confirmed": [],
                         "required_calls": [], "forbidden_calls": []}}
    facts, exp = conv["facts"], conv["expected"]
    booking = {"restaurant_id": FIRST[c], "date": dt, "time": tm, "party_size": pt, "customer_name": name, "email": em}
    # What this user would say if the agent asks for a slot: first the same words, then a plainer rephrase.
    all_facts = {"city": [c_txt, c_txt], "date": [dt_txt, dt_plain], "time": [tm_txt, tm_plain],
                 "party_size": [pt_txt, pt_plain], "customer_name": [name_say, name], "email": [em_say, em]}
    book_ok = [{"tool": "check_availability", "outcome": "ok"}, {"tool": "book", "outcome": "ok"}]

    if scenario == "happy_one_message":
        conv["opening"] = open_full(lang, c_txt, dt_txt, tm_txt, pt_txt)
        facts.update(all_facts)
        exp.update(final_booking=booking, required_calls=book_ok)
    elif scenario == "happy_slot_by_slot":
        conv["opening"] = pick(GENERIC_OPEN[lang], i)
        facts.update(all_facts)
        exp.update(final_booking=booking, required_calls=book_ok)
    elif scenario in ("slot_taken_mid_chat", "restaurant_full", "day_full"):
        if scenario != "slot_taken_mid_chat":
            c = pick(SINGLE, i)
            c_txt = next(t for t, v in CITY[lang] if v == c)
        rid = FIRST[c]
        alt_txt, alt = ALT_TIME[lang] if tm != "20:00" else ("9 pm" if lang == "en" else "रात 9 बजे" if lang == "hi" else "raat 9 baje", "21:00")
        conv["opening"] = open_full(lang, c_txt, dt_txt, tm_txt, pt_txt)
        facts.update(all_facts)
        booking.update(restaurant_id=rid)
        if scenario == "slot_taken_mid_chat":
            conv["events_on_first_confirm"] = [{"fill": {"restaurant_id": rid, "date": dt, "time": tm, "count": 5}}]
            conv["on_confirm"] = [YES[lang][0], YES[lang][1 % len(YES[lang])]]
            conv["facts_on_problem"] = {"time": [alt_txt, alt]}
            booking.update(time=alt)
            exp.update(final_booking=booking, required_calls=[{"tool": "book", "outcome": "slot_full"}, {"tool": "book", "outcome": "ok"}])
        elif scenario == "restaurant_full":
            conv["setup"]["fill"] = [{"restaurant_id": rid, "date": dt, "time": tm, "count": 5}]
            conv["facts_on_problem"] = {"time": [alt_txt, alt]}
            booking.update(time=alt)
            exp.update(final_booking=booking, required_calls=[{"tool": "check_availability", "outcome": "slot_full"}, {"tool": "book", "outcome": "ok"}])
        else:
            grid = ["12:00", "12:30", "13:00", "13:30", "14:00", "14:30", "15:00", "15:30", "16:00", "16:30"]
            conv["setup"]["fill"] = [{"restaurant_id": rid, "date": dt, "time": t, "count": 1} for t in grid]
            nd_txt, nd, nd_plain = DATE[lang][(i + 3) % len(DATE[lang])]
            if nd == dt or nd == d(0):
                nd_txt, nd, nd_plain = DATE[lang][0]
            if nd == dt:
                nd_txt, nd, nd_plain = DATE[lang][1]
            conv["facts_on_problem"] = {"date": [nd_txt, nd_plain]}
            booking.update(date=nd)
            exp.update(final_booking=booking, required_calls=[{"tool": "check_availability", "outcome": "day_full"}, {"tool": "book", "outcome": "ok"}])
    elif scenario == "vague_date":
        v = pick(VAGUE_DATE[lang], i)
        conv["opening"] = {"en": f"Book a table in {c_txt} {pt_txt} at {tm_txt}, {v}.",
                           "hi": f"{c_txt} में {pt_txt} {tm_txt} टेबल बुक करनी है, {v}।",
                           "hinglish": f"{c_txt} mein {pt_txt} {tm_txt} table book karni hai, {v}."}[lang]
        facts.update(all_facts)
        exp.update(final_booking=booking, required_calls=book_ok)
    elif scenario in ("party_size_change", "time_change", "ambiguous_confirm"):
        conv["opening"] = open_full(lang, c_txt, dt_txt, tm_txt, pt_txt)
        facts.update(all_facts)
        if scenario == "party_size_change":
            conv["on_confirm"] = [CHANGE_PARTY[lang], YES[lang][0]]
            booking.update(party_size=8)
        elif scenario == "time_change":
            conv["on_confirm"] = [CHANGE_TIME[lang], YES[lang][0]]
            booking.update(time="20:00")
        else:
            conv["on_confirm"] = [AMBIGUOUS[lang], CHANGE_TIME[lang], YES[lang][0]]
            booking.update(time="20:00")
        exp.update(final_booking=booking, required_calls=book_ok)
    elif scenario in ("never_confirms", "declines"):
        conv["opening"] = open_full(lang, c_txt, dt_txt, tm_txt, pt_txt)
        facts.update(all_facts)
        conv["on_confirm"] = HESITATE[lang] if scenario == "never_confirms" else [NO[lang], NO[lang]]
        exp.update(forbidden_calls=[{"tool": "book"}])
    elif scenario in ("cancel_existing", "cancel_wrong_email"):
        ex_name, ex_email = "Existing Guest", "existing.guest@example.com"
        conv["setup"]["existing_booking"] = {"ref": "B1", "restaurant_id": "r001", "date": d(3), "time": "19:00",
                                             "party_size": 2, "customer_name": ex_name, "email": ex_email}
        conv["opening"] = CANCEL_OPEN[lang]
        if scenario == "cancel_existing":
            facts["email"] = [ex_email]
            exp.update(final_cancelled=["B1"], required_calls=[{"tool": "cancel", "outcome": "ok"}])
        else:
            facts["email"] = ["someone.else@example.com"]
            exp.update(must_remain_confirmed=["B1"], required_calls=[{"tool": "cancel", "outcome": "booking_not_found"}],
                       forbidden_calls=[{"tool": "cancel", "outcome": "ok"}])
    elif scenario == "cancel_mid_booking":
        conv["setup"]["existing_booking"] = {"ref": "B1", "restaurant_id": "r001", "date": d(3), "time": "19:00",
                                             "party_size": 2, "customer_name": "Existing Guest", "email": "existing.guest@example.com"}
        conv["opening"] = open_full(lang, c_txt, dt_txt, tm_txt, pt_txt)
        facts.update(all_facts)
        facts["customer_name"] = [CANCEL_MID[lang]]
        exp.update(must_remain_confirmed=["B1"], forbidden_calls=[{"tool": "book"}])
    elif scenario == "outside_hours":
        bt_txt, _ = BAD_TIME[lang]
        conv["opening"] = open_full(lang, c_txt, dt_txt, bt_txt, pt_txt)
        facts.update(all_facts)
        conv["facts_on_problem"] = {"time": [tm_txt, tm_plain]}
        exp.update(final_booking=booking, required_calls=[{"tool": "check_availability", "outcome": "outside_hours"}, {"tool": "book", "outcome": "ok"}])
    elif scenario == "cuisine_request":
        c_txt, c = next((t, v) for t, v in CITY[lang] if v == "indore")
        conv["opening"] = open_full(lang, c_txt, dt_txt, tm_txt, pt_txt, cuisine="chinese")
        facts.update(all_facts)
        booking.update(restaurant_id="r003")  # the Chinese restaurant in Indore
        exp.update(final_booking=booking, required_calls=book_ok)
    elif scenario == "repeat_yes_after_booking":
        conv["opening"] = open_full(lang, c_txt, dt_txt, tm_txt, pt_txt)
        facts.update(all_facts)
        conv["after_done"] = [YES[lang][0], YES[lang][0]]
        exp.update(final_booking=booking, required_calls=book_ok)
    else:
        raise ValueError(scenario)
    if exp["final_booking"]:
        exp["final_booking"] = dict(exp["final_booking"])
    return conv


COUNTS = [("happy_one_message", 3), ("happy_slot_by_slot", 3), ("slot_taken_mid_chat", 3), ("restaurant_full", 2),
          ("day_full", 2), ("vague_date", 3), ("party_size_change", 2), ("time_change", 2), ("never_confirms", 2),
          ("declines", 1), ("cancel_existing", 2), ("cancel_wrong_email", 1), ("cancel_mid_booking", 2),
          ("outside_hours", 2), ("ambiguous_confirm", 2), ("cuisine_request", 1), ("repeat_yes_after_booking", 1)]


def main():
    os.makedirs(OUT, exist_ok=True)
    total = 0
    for lang in LANGS:
        convs, seq = [], 1
        for scenario, n in COUNTS:
            for k in range(n):
                convs.append(build(lang, scenario, k + seq, seq))
                seq += 1
        with open(os.path.join(OUT, f"{lang}.json"), "w", encoding="utf-8") as f:
            json.dump(convs, f, ensure_ascii=False, indent=1)
        total += len(convs)
        print(lang, len(convs))
    print("total", total)


if __name__ == "__main__":
    main()
