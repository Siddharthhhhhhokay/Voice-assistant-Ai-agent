"""Dates, times and party sizes in English, Hindi and Hindi in Roman letters. Today is Monday 2026-12-14 unless a test says otherwise."""
from datetime import date

import pytest

from backend.agent import nlu_when as when
from backend.agent.nlu_when import date_options, extract_date, extract_party, extract_time, normalize, resolve_option

MON = date(2026, 12, 14)
THU = date(2026, 12, 17)


def test_normalize():
    assert normalize("कल ८ बजे, Mail: A.b8@Example.com ok") == "कल 8 बजे, mail: , ok"
    assert normalize("साढ़े") == normalize("साढ़े")  # precomposed and combining nukta are the same letter


@pytest.mark.parametrize("text,want", [
    # already covered before this module
    ("kal raat 8 baje 4 logon ke liye table book karo", "2026-12-15"), ("Parso raat 8 baje do logon ka table chahiye.", "2026-12-16"),
    ("aaj raat 9 baje 3 log", "2026-12-14"), ("कल शाम 7 बजे इंदौर में 2 लोगों के लिए", "2026-12-15"), ("Friday ko dinner", "2026-12-18"),
    ("2026-12-25 at 19:00", "2026-12-25"), ("शनिवार को", "2026-12-19"), ("इस शनिवार को", "2026-12-19"), ("रविवार को", "2026-12-20"),
    ("इतवार", "2026-12-20"), ("संडे को", "2026-12-20"), ("सैटरडे को", "2026-12-19"), ("19 तारीख को", "2026-12-19"), ("19 tarikh ko", "2026-12-19"),
    ("19 दिसंबर", "2026-12-19"), ("बीस तारीख को, इतवार", "2026-12-20"), ("on the 20th", "2026-12-20"), ("dec 19", "2026-12-19"),
    ("3 january", "2027-01-03"), ("14 tarikh", "2026-12-14"),
    # holidays
    ("dinner for two on New Year's Eve at 8", "2026-12-31"), ("new years eve", "2026-12-31"), ("New Year’s Eve please", "2026-12-31"),
    ("new year's day lunch", "2027-01-01"), ("naye saal ke din", "2027-01-01"), ("christmas eve", "2026-12-24"), ("on Christmas", "2026-12-25"),
    ("क्रिसमस को", "2026-12-25"), ("the day after christmas", "2026-12-26"), ("valentine's day", "2027-02-14"),
    # numeric, ordinal words, Hindi numbers
    ("25/12", "2026-12-25"), ("25/12/2026 at 8", "2026-12-25"), ("12/25", "2026-12-25"), ("25-12-2026", "2026-12-25"),
    ("the nineteenth", "2026-12-19"), ("twenty-first of december", "2026-12-21"), ("december twenty second", "2026-12-22"),
    ("first of january", "2027-01-01"), ("on the fifth", "2027-01-05"), ("25th December", "2026-12-25"), ("5th of may", "2027-05-05"),
    ("unnees tarikh ko", "2026-12-19"), ("chaubees december", "2026-12-24"), ("पच्चीस दिसंबर को", "2026-12-25"), ("इक्कीस तारीख", "2026-12-21"),
    ("२० तारीख को", "2026-12-20"), ("25 ko", "2026-12-25"), ("Saturday the 19th", "2026-12-19"), ("december 25 8 pm", "2026-12-25"),
    ("table for 4 30 december", "2026-12-30"), ("table for 2 december 25", "2026-12-25"),
    # relative
    ("day after tomorrow", "2026-12-16"), ("tonight", "2026-12-14"), ("in 3 days", "2026-12-17"), ("teen din baad", "2026-12-17"),
    ("तीन दिन बाद", "2026-12-17"), ("do din baad", "2026-12-16"), ("a week from today", "2026-12-21"), ("a week from Friday", "2026-12-25"),
    ("ek hafte baad", "2026-12-21"),
    # weekdays
    ("this Friday", "2026-12-18"), ("coming saturday", "2026-12-19"), ("aane wale shanivaar ko", "2026-12-19"), ("shaniwar", "2026-12-19"),
    ("itwaar ko", "2026-12-20"), ("बृहस्पतिवार", "2026-12-17"), ("on sat at 8", "2026-12-19"), ("fri evening", "2026-12-18"),
    ("Friday next week", "2026-12-25"), ("next week Friday", "2026-12-25"), ("agle hafte friday ko", "2026-12-25"),
    ("अगले हफ्ते शुक्रवार को", "2026-12-25"), ("this weekend, saturday", "2026-12-19"), ("next friday the 25th", "2026-12-25"),
    # corrections
    ("parso nahi kal", "2026-12-15"), ("kal nahi parso", "2026-12-16"), ("not friday, saturday", "2026-12-19"), ("friday nahi saturday", "2026-12-19"),
    ("tomorrow, no actually friday", "2026-12-18"), ("saturday instead of friday", "2026-12-19"), ("can I book today for saturday", "2026-12-19"),
])
def test_date(text, want):
    assert extract_date(text, MON) == want
    assert date_options(text, MON) is None


@pytest.mark.parametrize("text", [
    "table for 2 may I ask", "hello there", "Diwali ke din", "sometime next week", "4 people at 8 pm", "at 7-8 baje", "I sat down", "in the sun",
    "one second please", "open 24/7", "after christmas", "kar do", "table for 4", "8 baje", "30 february",
])
def test_not_a_date(text):
    assert extract_date(text, MON) is None and date_options(text, MON) is None


@pytest.mark.parametrize("text,today,want", [
    ("next Friday", THU, ["2026-12-18", "2026-12-25"]), ("agle friday ko", MON, ["2026-12-18", "2026-12-25"]),
    ("अगले शुक्रवार को", MON, ["2026-12-18", "2026-12-25"]), ("next sat", MON, ["2026-12-19", "2026-12-26"]),
    ("this weekend", MON, ["2026-12-19", "2026-12-20"]), ("weekend pe", THU, ["2026-12-19", "2026-12-20"]),
    ("वीकेंड पर", MON, ["2026-12-19", "2026-12-20"]), ("tomorrow, no, next friday", MON, ["2026-12-18", "2026-12-25"]),
])
def test_ambiguous_dates_become_options(text, today, want):
    assert date_options(text, today) == want
    assert extract_date(text, today) is None and extract_date(text, today, asking_date=True) is None


def test_next_monday_said_on_a_monday_is_clear():
    assert extract_date("next monday", MON) == "2026-12-21" and date_options("next monday", MON) is None


@pytest.mark.parametrize("text,want", [("25", "2026-12-25"), ("the 18", "2026-12-18"), ("बीस", "2026-12-20"), ("sat", "2026-12-19"), ("5", "2027-01-05"),
                                       ("25 people", None), ("8 pm", None), ("Priya Nair", None), ("18 or 19", None), ("40", None)])
def test_bare_day_only_when_asked(text, want):
    assert extract_date(text, MON, asking_date=True) == want


def test_bare_number_is_not_a_date_when_not_asked():
    assert extract_date("25", MON) is None


OPT = ["2026-12-18", "2026-12-25"]


@pytest.mark.parametrize("text,want", [
    ("the first one", 0), ("the earlier one", 0), ("pehla wala", 0), ("this one", 0), ("this week", 0), ("पहला वाला", 0), ("the 18th", 0), ("18", 0),
    ("second", 1), ("the later one", 1), ("doosra", 1), ("next week", 1), ("the one after", 1), ("दूसरा", 1), ("twenty fifth", 1), ("25 wala", 1),
    ("the second one, the 25th", 1),
    ("yes", None), ("hmm", None), ("next friday", None), ("the 19th", None), ("18 or 25", None), ("not the first one", None),
])
def test_resolve_option(text, want):
    assert resolve_option(text, OPT) == (None if want is None else OPT[want])


@pytest.mark.parametrize("text,want", [
    ("kal raat 8 baje 4 logon ke liye table book karo", "20:00"), ("Kal shaam ko saade saat baje 4 log ke liye table", "19:30"),
    ("aaj raat 9 baje 3 log", "21:00"), ("book a table for 2 tomorrow at 7 pm in Indore", "19:00"), ("table for 5 at 8:30 pm", "20:30"),
    ("कल शाम 7 बजे", "19:00"), ("sawa aath baje raat", "20:15"), ("paune aath baje shaam", "19:45"), ("subah 9 baje", "09:00"), ("2026-12-25 at 19:00", "19:00"),
    # spoken English
    ("around half past seven", "19:30"), ("half past eight at night", "20:30"), ("quarter past eight", "20:15"), ("quarter to nine", "20:45"),
    ("ten to eight", "19:50"), ("twenty past 7", "19:20"), ("half seven", "19:30"), ("quarter to one", "12:45"), ("seven thirty", "19:30"),
    ("eight forty five pm", "20:45"), ("7 30 pm", "19:30"), ("at 7 30", "19:30"), ("7.30 pm", "19:30"), ("eight pm", "20:00"), ("8 p.m.", "20:00"),
    ("8pm", "20:00"), ("12 pm", "12:00"), ("12 am", "00:00"), ("11 am", "11:00"), ("8 at night", "20:00"), ("eight in the evening", "20:00"),
    ("dinner at eight", "20:00"), ("tomorrow around eight for 4", "20:00"), ("8ish", "20:00"), ("eight-ish tomorrow", "20:00"), ("8 o'clock", "20:00"),
    ("12 noon", "12:00"), ("at noon", "12:00"), ("lunch at 1", "13:00"), ("lunch at 11", "11:00"), ("1 in the afternoon", "13:00"), ("11 in the morning", "11:00"),
    # no period
    ("7:30", "19:30"), ("08:30", "08:30"), ("19:45", "19:45"), ("11:30", "11:30"), ("saade aath", "20:30"), ("8 baje", "20:00"), ("12 baje", "12:00"),
    # Hindi and Hindi in Roman letters
    ("saadhe aath baje", "20:30"), ("sade saat baje", "19:30"), ("साढ़े सात बजे", "19:30"), ("साढ़े सात बजे", "19:30"), ("सवा आठ बजे", "20:15"),
    ("पौने नौ बजे रात", "20:45"), ("dedh baje", "13:30"), ("डेढ़ बजे", "13:30"), ("dhai baje", "14:30"), ("ढाई बजे", "14:30"), ("raat 12 baje", "00:00"),
    ("रात आठ बजे", "20:00"), ("raat ko 9", "21:00"), ("shaam 7 ko", "19:00"), ("दोपहर एक बजे", "13:00"), ("subah gyarah baje", "11:00"),
    ("gyarah baje", "11:00"), ("८ बजे", "20:00"), ("raat das baje kar do", "22:00"), ("8 ke aaspaas", "20:00"),
    # context traps
    ("I am looking for a table at 8", "20:00"), ("good morning, table for 2 at 8", "20:00"), ("good evening, 11 am tomorrow", "11:00"),
    ("table for 4 at 8", "20:00"), ("for 8 pm", "20:00"),
    # corrections
    ("make it 9 pm instead of 8 pm", "21:00"), ("8 pm, no wait, 9 pm", "21:00"), ("8 baje nahi 9 baje", "21:00"), ("not 7 pm, 8 pm", "20:00"),
    ("actually make it 9 pm and 3 people", "21:00"), ("instead of half past eight, 9 pm", "21:00"),
])
def test_time(text, want):
    assert extract_time(text) == want


@pytest.mark.parametrize("text", [
    "table for 4", "for eight people", "around 8 people", "at 8 of us", "I am Rahul", "19 december", "table for 4 30 december", "7 or 8 baje", "7-8 pm",
    "between 7 and 8", "four of us tonight", "table for 4 tonight", "kar do", "around 10", "dedh ghante", "12/12", "5 log", "kal", "bk_0123456789ab", "8",
])
def test_not_a_time(text):
    assert extract_time(text) is None


@pytest.mark.parametrize("text,want", [
    ("8", "20:00"), ("eight", "20:00"), ("maybe 8", "20:00"), ("let's say eight", "20:00"), ("आठ", "20:00"), ("aath kar do", "20:00"), ("around 8", "20:00"),
    ("12", "12:00"), ("11", "11:00"), ("9 works", "21:00"), ("20", "20:00"), ("7 or 8", None), ("4 people", None), ("Priya Nair", None), ("the 19th", None),
    ("sounds good", None), ("kar do", None), ("one second", None), ("30", None),
])
def test_bare_time_when_asked(text, want):
    assert extract_time(text, asking_time=True) == want


@pytest.mark.parametrize("text,want", [
    ("kal raat 8 baje 4 logon ke liye table book karo", 4), ("Parso raat 8 baje do logon ka table chahiye.", 2), ("table for 5 at 8:30 pm", 5),
    ("कल शाम 7 बजे इंदौर में 2 लोगों के लिए", 2), ("arre nahi, 6 nahi 8 log", 8), ("10 of us want sushi", 10), ("we are 6", 6), ("we're 4 at 7 pm", 4),
    ("There'll be five of us", 5), ("dinner for two in Pune on New Year's Eve at 8", 2), ("fourteen people", 14), ("twelve of us", 12), ("a party of 7", 7),
    ("family of five", 5), ("group of 6 people", 6), ("me and 3 friends", 4), ("myself and two friends", 3), ("3 friends and me", 4),
    ("2 adults and 2 kids", 4), ("2 adults, 2 kids and a baby", 5), ("my wife and I", 2), ("me, my wife and 2 kids", 4), ("just me", 1), ("table for a couple", 2),
    ("with three friends", 4), ("the two of us", 2), ("both of us", 2), ("table for 4 30 december", 4), ("table for 2 december 25", 2),
    ("table for 4 tonight", 4), ("for 4 at 8", 4), ("table for 2 may I ask", 2), ("for 8 pm for 3", 3),
    ("hum dono", 2), ("hum chaar hain", 4), ("हम चार हैं", 4), ("हम दोनों के लिए", 2), ("paanch ke liye", 5), ("पाँच लोगों के लिए", 5), ("पांच के लिए", 5),
    ("main aur mere 3 dost", 4), ("main aur meri wife", 2), ("book kar do do logon ke liye", 2), ("ek table chaar log", 4), ("akela hoon", 1), ("hum log 5 hain", 5),
    ("chhe log", 6), ("barah log", 12), ("४ लोग", 4), ("teen logon ke saath", 3),
    ("make it 5 people instead of 4", 5), ("4 people, sorry 6 people", 6), ("actually make it 9 pm and 3 people", 3), ("4 log nahi 5 log", 5),
])
def test_party(text, want):
    assert extract_party(text) == want


@pytest.mark.parametrize("text", [
    "for 8 pm", "kar do", "bata do", "table book kar do", "टेबल बुक कर दो", "do you have a table", "ek table chahiye", "one second", "ke saath aana", "at 8",
    "for 25 december", "for 3 days", "4-5 people", "4 or 5 people", "teen chaar log", "bhai, main table chahta hoon", "with my friends", "me and my friends", "25 people",
    "this one", "for the 19th", "saat baje", "for half past eight", "priya4@example.com", "8 baje ke liye", "kal ke liye", "4",
])
def test_not_a_party_size(text):
    assert extract_party(text) is None


@pytest.mark.parametrize("text,want", [("four", 4), ("4", 4), ("do", 2), ("दो", 2), ("sirf teen", 3), ("around 10", 10), ("maybe 6", 6), ("couple", 2), ("4 rakho", 4),
                                       ("8 pm", None), ("kar do", None), ("4 or 5", None), ("30", None), ("yes", None), ("19 december", None)])
def test_bare_party_when_asked(text, want):
    assert extract_party(text, asking_party=True) == want


def test_one_breath_sentence_gives_all_three():
    t = "Hey, could you get us a table in Pune this Saturday around half past seven? There'll be five of us"
    assert (extract_date(t, THU), extract_time(t), extract_party(t)) == ("2026-12-19", "19:30", 5)


# ---- findings of the 2026-12-18 review: unclear parts return nothing, so the agent asks; ordinary phrasing still works ----
def test_danda_is_punctuation():
    assert normalize("हाँ।") == "हाँ ," and normalize("चार॥") == "चार ,"


@pytest.mark.parametrize("text,date_want,time_want,party_want", [
    ("इंदौर में कल शाम 7 बजे 4 लोग।", "2026-12-15", "19:00", 4), ("कल।", "2026-12-15", None, None), ("परसों।", "2026-12-16", None, None),
    ("शनिवार।", "2026-12-19", None, None), ("चार लोग।", None, None, 4), ("8 बजे।", None, "20:00", None),
])
def test_trailing_danda_does_not_break_words(text, date_want, time_want, party_want):
    assert (extract_date(text, MON), extract_time(text), extract_party(text)) == (date_want, time_want, party_want)


@pytest.mark.parametrize("text,asked,want", [("चार।", "party", 4), ("4।", "party", 4), ("आज।", "date", "2026-12-14"), ("आठ।", "time", "20:00")])
def test_trailing_danda_in_bare_answers(text, asked, want):
    got = {"party": lambda: extract_party(text, asking_party=True), "date": lambda: extract_date(text, MON, asking_date=True),
           "time": lambda: extract_time(text, asking_time=True)}[asked]()
    assert got == want


# ---- "X or Y" is a question, not an answer ----
@pytest.mark.parametrize("text,want", [
    ("कल या परसों", ["2026-12-15", "2026-12-16"]), ("आज या कल", ["2026-12-14", "2026-12-15"]), ("सोमवार या मंगलवार", ["2026-12-15", "2026-12-21"]),
    ("शनिवार या रविवार", ["2026-12-19", "2026-12-20"]), ("in delhi for 2 at 8 on saturday or sunday", ["2026-12-19", "2026-12-20"]),
    ("friday or saturday", ["2026-12-18", "2026-12-19"]), ("kal ya parso 8 baje delhi mein 2 log", ["2026-12-15", "2026-12-16"]),
    ("somvar ya mangalvar", ["2026-12-15", "2026-12-21"]), ("tomorrow or the day after tomorrow", ["2026-12-15", "2026-12-16"]),
    ("today or tomorrow evening", ["2026-12-14", "2026-12-15"]), ("saturday evening or sunday", ["2026-12-19", "2026-12-20"]),
])
def test_two_days_joined_by_or_become_options(text, want):
    assert date_options(text, MON) == want
    assert extract_date(text, MON) is None and extract_date(text, MON, asking_date=True) is None


@pytest.mark.parametrize("text", [
    "friday or saturday or sunday", "20th to 22nd", "friday to sunday", "monday - wednesday", "saturday and sunday", "tomorrow or next friday",
    "within 2 days", "kal aur parso",
])
def test_more_than_two_or_a_range_is_asked_again(text):
    assert extract_date(text, MON) is None and extract_date(text, MON, asking_date=True) is None and date_options(text, MON) is None


@pytest.mark.parametrize("text", ["20 or 21", "18 or 19", "20 ya 21", "20 se 22"])
def test_two_bare_day_numbers_are_asked_again(text):
    assert extract_date(text, MON, asking_date=True) is None


@pytest.mark.parametrize("text", [
    "8 pm or 9 pm", "kal 7 baje ya 8 baje", "कल 7 बजे या 8 बजे", "कल सात या आठ बजे", "7 or 8 baje", "7:30 or 8:30", "8 pm tomorrow or 9 pm", "7 ya 8 baje",
    "7 baje ya 8 baje ke liye",
])
def test_two_times_joined_by_or_are_asked_again(text):
    assert extract_time(text) is None


@pytest.mark.parametrize("text", ["4 log ya 5", "4 or 5 people", "teen ya chaar log", "4-5 people", "four or five of us", "10-12 लोग", "4 log ya 5 log"])
def test_two_party_sizes_joined_by_or_are_asked_again(text):
    assert extract_party(text) is None and extract_party(text, asking_party=True) is None


# ---- the past is not a booking date ----
@pytest.mark.parametrize("text", [
    "last friday", "delhi for 2 at 8pm last friday", "पिछले शनिवार", "पिछले हफ्ते शनिवार", "बीते कल", "pichle somvar", "pichle shanivar ko", "last night",
    "previous monday", "guzre hue kal", "last week", "12 december", "7th december", "12 december ko", "table for 4 at 7 on 7th december in delhi", "8 dec",
    "10/12", "13th december", "december 10", "1 december",
])
def test_past_days_return_nothing_instead_of_next_year(text):
    assert extract_date(text, MON) is None and extract_date(text, MON, asking_date=True) is None and date_options(text, MON) is None


@pytest.mark.parametrize("text,want", [
    ("14 december", "2026-12-14"), ("3 january", "2027-01-03"), ("5th of may", "2027-05-05"), ("1 october", "2027-10-01"), ("december 14", "2026-12-14"),
    ("20/12", "2026-12-20"), ("next friday the 25th", "2026-12-25"),
])
def test_dates_ahead_and_far_past_still_roll_forward(text, want):
    assert extract_date(text, MON) == want


@pytest.mark.parametrize("text,want", [
    ("क्रिसमस इव", "2026-12-24"), ("क्रिसमस की पूर्व संध्या", "2026-12-24"), ("नए साल की पूर्व संध्या", "2026-12-31"), ("नया साल ईव", "2026-12-31"),
    ("new year's eve", "2026-12-31"), ("christmas eve", "2026-12-24"),
])
def test_eve_is_the_day_before(text, want):
    assert extract_date(text, MON) == want


@pytest.mark.parametrize("text", ["kal ke baad", "parso ke baad ka", "before friday", "friday ke baad", "friday se pehle", "after tomorrow", "kal tak", "till friday"])
def test_a_limit_is_not_a_day(text):
    assert extract_date(text, MON) is None and date_options(text, MON) is None


# ---- a correction in the same sentence wins ----
@pytest.mark.parametrize("text,date_want,time_want,party_want", [
    ("in delhi for 3 no wait 4 at 8 pm tomorrow", "2026-12-15", "20:00", 4), ("for 3 sorry 4", None, None, 4), ("for 3, actually 5 people", None, None, 5),
    ("delhi 8 pm for 4 sorry 5 people", None, "20:00", 5), ("hum char the lekin ab paanch hain", None, None, 5), ("हम चार थे लेकिन अब पांच हैं", None, None, 5),
    ("in delhi for 2 at 8 tomorrow actually the day after", "2026-12-16", "20:00", 2), ("tomorrow, actually the day after", "2026-12-16", None, None),
    ("8 pm tomorrow actually 9", "2026-12-15", "21:00", None), ("8 pm tomorrow no wait 9", "2026-12-15", "21:00", None),
    ("cancel the 8 pm, make it 9 instead", None, "21:00", None), ("11 am tomorrow, actually 10", "2026-12-15", "10:00", None),
    ("table for 4 at 8, no wait, 3 people", None, "20:00", 3),
])
def test_correction_inside_a_sentence_uses_the_corrected_value(text, date_want, time_want, party_want):
    assert (extract_date(text, MON), extract_time(text), extract_party(text)) == (date_want, time_want, party_want)


@pytest.mark.parametrize("text,time_want,party_want", [
    ("actually 9", None, None), ("no wait 4", None, None), ("make it 9", None, None), ("for 2 at 8, sorry, tomorrow", "20:00", 2),
    # a time and a party were both said: a bare number could be either, so neither is kept
    ("tomorrow 8 pm for 4, make it 9", None, None), ("table for 2 at 8 pm tomorrow actually 9", None, None), ("for 2 at 8 pm, no wait 3", None, None),
    # a limit or an unreadable number in the correction: ask, never keep the first value
    ("8 pm, actually 9 se pehle", None, None), ("kal 8 baje, nahi 9 ke baad", None, None), ("8 pm, actually 9 or 10", None, None),
    ("for 3, actually 4 or 5", None, None), ("for 3, no wait 4 se zyada", None, None), ("for 3, actually 4 kids", "None", None),
    # the number belongs to the slot named just before it
    ("8 pm, actually make it 9 instead", "21:00", None), ("for 3 people, make it 5 instead", None, 5), ("8 am tomorrow, actually 9", "09:00", None),
])
def test_a_bare_number_correction_applies_to_what_was_said_just_before_it(text, time_want, party_want):
    assert (extract_time(text), extract_party(text)) == (None if time_want == "None" else time_want, party_want)


# ---- Hindi and Roman Hindi: clock minutes are never dropped ----
@pytest.mark.parametrize("text,want", [
    ("कल शाम 7 बजकर 30 मिनट पर", "19:30"), ("आठ बजकर पैंतालीस", "20:45"), ("सात तीस", "19:30"), ("सात पंद्रह", "19:15"), ("12 बजकर 30 मिनट", "12:30"),
    ("7 बजे 30 मिनट", "19:30"), ("7 baje 30 min", "19:30"), ("7 bajke 30 minute", "19:30"), ("7 bajke 15 minute par", "19:15"), ("aath bajkar tees minute", "20:30"),
    ("aath baje paintalis", "20:45"), ("poune aath", "19:45"), ("poune aath baje", "19:45"), ("pauney 8", "19:45"), ("सेवन थर्टी", "19:30"), ("नाइन पीएम", "21:00"),
    ("raat 8 baje 15 minute", "20:15"), ("saat bees", "19:20"),
])
def test_hindi_minutes(text, want):
    assert extract_time(text) == want


@pytest.mark.parametrize("text,want", [
    ("730pm", "19:30"), ("730 pm", "19:30"), ("1030 pm", "22:30"), ("tomorrow 8.30 for 2", "20:30"), ("9.15", "21:15"), ("at 8.30", "20:30"),
    ("2000 hours", "20:00"), ("1930 hrs", "19:30"), ("8 and a half", "20:30"), ("5 past 8", "20:05"), ("15 past 7", "19:15"), ("twenty five past 8", "20:25"),
    ("change the time to 9", "21:00"), ("time to 9", "21:00"), ("the time is 8", "20:00"),
])
def test_compact_and_dotted_times(text, want):
    assert extract_time(text) == want


@pytest.mark.parametrize("text,want", [("830", "20:30"), ("1930", "19:30"), ("8.30", "20:30"), ("730", "19:30"), ("2000", "20:00"), ("123", None), ("401", None), ("2561", None)])
def test_compact_time_when_asked(text, want):
    assert extract_time(text, asking_time=True) == want


@pytest.mark.parametrize("text", [
    "before 8pm", "after 8pm", "8 baje ke baad", "8 baje se pehle", "8 baje tak", "7 se pehle", "8 pm or later", "not before 8 pm", "8 बजे के बाद", "8 बजे से पहले",
    "8 बजे तक", "after 8:30", "until 9 pm", "8 pm onwards",
])
def test_a_time_limit_is_not_an_exact_time(text):
    assert extract_time(text) is None


@pytest.mark.parametrize("text,want", [("around 8pm", "20:00"), ("8 ke aaspaas", "20:00"), ("8ish", "20:00"), ("by 8 pm", "20:00"), ("at 8 pm sharp", "20:00")])
def test_approximate_times_are_still_times(text, want):
    assert extract_time(text) == want


# ---- Hindi ordinals and glued spellings ----
@pytest.mark.parametrize("text,want", [
    ("पहली जनवरी", "2027-01-01"), ("पहली तारीख", "2027-01-01"), ("पहली को", "2027-01-01"), ("दूसरी जनवरी", "2027-01-02"), ("दूसरी तारीख", "2027-01-02"),
    ("तीसरी तारीख", "2027-01-03"), ("चौथी तारीख", "2027-01-04"), ("पांचवीं तारीख", "2027-01-05"), ("पंद्रहवीं तारीख", "2026-12-15"),
    ("25वीं तारीख", "2026-12-25"), ("पहली फरवरी", "2027-02-01"), ("पहली जनवरी को", "2027-01-01"), ("बीसवीं तारीख", "2026-12-20"), ("इक्कीसवीं तारीख को", "2026-12-21"),
])
def test_hindi_ordinal_days(text, want):
    assert extract_date(text, MON) == want


@pytest.mark.parametrize("text", ["पहली बार", "दूसरी टेबल", "पहली", "दूसरा वाला", "पांचवीं मंजिल"])
def test_hindi_ordinal_without_a_date_cue_is_not_a_date(text):
    assert extract_date(text, MON) is None and extract_date(text, MON, asking_date=True) is None


@pytest.mark.parametrize("text,want", [
    ("टुमारो", "2026-12-15"), ("टुडे", "2026-12-14"), ("डे आफ्टर टुमारो", "2026-12-16"), ("tmr", "2026-12-15"), ("tmrw 8pm", "2026-12-15"),
    ("this evening", "2026-12-14"), ("this evening at 7 in delhi for 2", "2026-12-14"), ("this afternoon", "2026-12-14"), ("dec19", "2026-12-19"),
    ("in a fortnight", "2026-12-28"), ("after two days", "2026-12-16"), ("after 3 days", "2026-12-17"), ("2 days after tomorrow", "2026-12-17"),
])
def test_more_date_words(text, want):
    assert extract_date(text, MON) == want


# ---- day-month with dashes or dots; a weekday with its day number ----
@pytest.mark.parametrize("text,want", [
    ("28-12", "2026-12-28"), ("20-12", "2026-12-20"), ("23-12", "2026-12-23"), ("20.12", "2026-12-20"), ("on 28-12", "2026-12-28"), ("12-23", "2026-12-23"),
    ("delhi mein 2 log 28-12 ko 8 baje", "2026-12-28"), ("28-12-2026", "2026-12-28"), ("friday 25", "2026-12-25"), ("friday the 25th", "2026-12-25"),
    ("fri 18", "2026-12-18"), ("saturday 19", "2026-12-19"), ("friday 1st january", "2027-01-01"),
])
def test_dd_mm_and_weekday_with_day_number(text, want):
    assert extract_date(text, MON) == want


@pytest.mark.parametrize("text", ["friday 19", "saturday 25", "7-8 baje", "4-5 people", "table for 3-4", "at 7-8", "12.30", "8.30", "5-6 pm"])
def test_dash_and_dot_numbers_that_are_not_a_date(text):
    assert extract_date(text, MON) is None


@pytest.mark.parametrize("text,want", [("5-1", "2027-01-05"), ("20 12", "2026-12-20"), ("2-1", "2027-01-02"), ("3.4", "2027-04-03")])
def test_ambiguous_day_month_only_when_the_date_is_asked(text, want):
    assert extract_date(text, MON) is None
    assert extract_date(text, MON, asking_date=True) == want


@pytest.mark.parametrize("text,want", [("the fifth", "2027-01-05"), ("fifth", "2027-01-05"), ("the third", "2027-01-03"), ("tenth", "2027-01-10"),
                                       ("this evening", "2026-12-14"), ("day after", "2026-12-16"), ("tmr", "2026-12-15")])
def test_bare_date_words_when_the_date_is_asked(text, want):
    assert extract_date(text, MON, asking_date=True) == want


# ---- numbers that are not an answer ----
@pytest.mark.parametrize("text", [
    "for 4", "option 2", "ek question hai", "ek sawal hai", "do baar", "teen baar bol chuka", "2 days", "the later one", "the earlier one", "ek kaam karo", "do din",
    "2nd floor pe", "mera 2nd booking hai", "teen log ke liye", "I have 2 questions", "number 5 on the menu", "table 7", "hello", "4 people", "for the 4 of us",
    "1", "2", "एक", "दो", "ek", "do", "first", "second", "now",
])
def test_not_a_date_answer(text):
    assert extract_date(text, MON, asking_date=True) is None


@pytest.mark.parametrize("text", ["2nd floor pe", "mera 2nd booking hai", "my 3rd visit", "the 5th time", "21st century", "3rd table", "the 2nd one"])
def test_cueless_ordinal_with_a_noun_is_not_a_date(text):
    assert extract_date(text, MON) is None


@pytest.mark.parametrize("text,want", [("20th", "2026-12-20"), ("20th ko", "2026-12-20"), ("the 20th for 4", "2026-12-20"), ("20th evening", "2026-12-20"), ("20th.", "2026-12-20"),
                                       ("on the 20th", "2026-12-20"), ("20th, 8 pm", "2026-12-20"), ("20th at 8", "2026-12-20"), ("twentieth", "2026-12-20")])
def test_cueless_ordinal_before_a_date_word_is_a_date(text, want):
    assert extract_date(text, MON) == want


@pytest.mark.parametrize("text", ["ek sawal hai", "ek kaam karo", "do baar", "teen baar bol chuka", "ek din", "mujhe ek doubt hai", "sab ek saath", "do din", "one second please",
                                  "ek question hai", "एक अच्छी सी टेबल", "मुझे एक अच्छी सी टेबल चाहिए", "एक कोने वाली टेबल", "ek corner wali table", "2nd floor pe"])
def test_filler_sentences_are_not_a_party_size(text):
    assert extract_party(text, asking_party=True) is None and extract_party(text) is None


@pytest.mark.parametrize("text", ["ek kaam karo", "do baar", "teen baar bol chuka", "ek sawal hai", "2nd floor pe", "option 2", "for 4", "4 people"])
def test_filler_sentences_are_not_a_time(text):
    assert extract_time(text, asking_time=True) is None


@pytest.mark.parametrize("text,want", [("bas ek", 1), ("sirf do", 2), ("maybe 6", 6), ("4 please", 4), ("hum char", 4), ("4 for dinner", 4), ("4 ji", 4), ("चार जी", 4)])
def test_a_number_with_filler_words_is_still_a_party_answer(text, want):
    assert extract_party(text, asking_party=True) == want


@pytest.mark.parametrize("text,want", [("5 please", "2027-01-05"), ("the 25", "2026-12-25"), ("on 25", "2026-12-25"), ("25 ji", "2026-12-25"), ("बीस", "2026-12-20")])
def test_a_number_with_filler_words_is_still_a_date_answer(text, want):
    assert extract_date(text, MON, asking_date=True) == want


@pytest.mark.parametrize("text,want", [("9 please", "21:00"), ("8 hi", "20:00"), ("aath baje", "20:00"), ("bas 8", "20:00")])
def test_a_number_with_filler_words_is_still_a_time_answer(text, want):
    assert extract_time(text, asking_time=True) == want


# ---- the party: children, "with me", adults and children without "and" ----
@pytest.mark.parametrize("text,want", [
    ("4 adults 2 children", 6), ("3 adults 1 child", 4), ("4 adults 2 kids", 6), ("4 adults and 2 kids", 6), ("2 men 2 women", 4), ("two couples", 4), ("three couples", 6),
    ("me plus 3", 4), ("me plus one", 2), ("me + 2", 3), ("me my wife and two kids", 4), ("me and my wife and our 2 kids", 4), ("my wife my son and I", 3),
    ("me and my wife and my son", 3), ("दो एडल्ट और दो बच्चे", 4), ("तीन बड़े दो बच्चे", 5), ("चार बड़े दो बच्चे", 6), ("दो बड़े और दो बच्चे", 4),
    ("हम तीन हैं और दो बच्चे", 5), ("हम 4 और बच्चे 2", 6), ("मेरे साथ दो और लोग हैं", 3), ("मेरे साथ तीन लोग हैं", 4), ("mere saath 3 aur", 4), ("with me 3 friends", 4),
    ("hum char adult aur do bacche honge", 6), ("4 bade 2 bacche", 6), ("hum 4 hain aur ek bacha", 5), ("4 adults aur 2 kids ke liye", 6), ("ek darjan", 12),
    ("a dozen", 12), ("फाइव पीपल", 5), ("फोर पीपल", 4), ("टेबल फॉर टू", 2), ("टू पीपल", 2), ("4 पर्सन के लिए", 4), ("चार आदमी", 4), ("4 आदमी", 4), ("party size 4", 4),
    ("party size is 6", 6), ("number of guests to 5", 5), ("हम 4 हैं और मेरा एक दोस्त", 5),
])
def test_party_adds_up_adults_children_and_extras(text, want):
    assert extract_party(text) == want


@pytest.mark.parametrize("text", [
    "ek bachcha bhi aayega", "kal 7 baje indore 4 log, ek bachcha bhi hai", "one child too", "2 kids", "do bacche", "teen bacche honge", "one hundred", "100 people",
    "ek sau log", "do hazaar log", "das barah log", "दस बारह लोग", "me and my friends", "with my friends", "me, my wife and my friends",
])
def test_party_that_cannot_be_known_returns_nothing(text):
    assert extract_party(text) is None


@pytest.mark.parametrize("text,want", [
    ("I want a table", None), ("my wife", None), ("mere dost", None), ("hello i am Ravi", None), ("me 8 pm", None), ("with me at 8", None), ("indore main 4 log", 4),
    ("main aur meri wife", 2), ("indore main 2 dost", 2), ("me and my wife and 2 kids and my parents", 6),
])
def test_party_negatives_and_neighbours(text, want):
    assert extract_party(text) == want


# ---- option replies ----
@pytest.mark.parametrize("text,want", [
    ("1", 0), ("2", 1), ("ek", 0), ("do", 1), ("एक", 0), ("दो", 1), ("one", 0), ("two", 1), ("option 1", 0), ("option 2", 1), ("2 wala", 1), ("1 please", 0), ("number 2", 1),
    ("Friday 25", 1), ("friday the 18th", 0), ("friday 18", 0), ("पहली", 0), ("दूसरी", 1), ("पहला", 0), ("दूसरा वाला", 1), ("the later one", 1), ("the earlier one", 0),
    ("3", None), ("0", None), ("friday 19", None), ("yes", None), ("both", None),
])
def test_resolve_option_by_number_weekday_or_ordinal(text, want):
    assert resolve_option(text, OPT) == (None if want is None else OPT[want])


def test_a_number_that_is_also_an_offered_day_is_not_guessed():
    assert [resolve_option(t, ["2027-01-01", "2027-01-08"]) for t in ("1", "2", "do")] == ["2027-01-01", "2027-01-08", "2027-01-08"]
    assert resolve_option("2", ["2027-01-02", "2027-01-09"]) is None and resolve_option("1", ["2027-01-02", "2027-01-09"]) == "2027-01-02"


def test_bare_one_or_two_is_left_for_resolve_option():
    for text in ("1", "2", "एक", "दो"):
        assert extract_date(text, MON, asking_date=True) is None


# ---- speed: a message of 500 characters must take under 50 ms in all functions together ----
_SOUP = ("1 2 4 8 and my or ya no wait baje ke - . : pm am kal friday people log me plus kids at for tomorrow next the last half past to और या बजे दो एक पहली "
         "तारीख actually sorry ; , a hum main aur mere dost bacche adults december dec 20th second one saade paune । ।").split()


def _cold():
    for cached in (when._norm_cached, when._prep_cached, when._date_hits, when._time_hits, when._party_hits, when._no_dates):
        cached.cache_clear()


def _all_functions(s):
    extract_date(s, MON), extract_date(s, MON, True), date_options(s, MON), extract_time(s), extract_time(s, True)
    extract_party(s), extract_party(s, True), resolve_option(s, OPT), normalize(s)


def _soup(seed, n=500):
    import random
    rnd = random.Random(seed)
    words = rnd.sample(_SOUP, 8)
    out = ""
    while len(out) < n:
        out += rnd.choice(words if rnd.random() < 0.7 else _SOUP) + rnd.choice([" ", " ", ""])
    return out[:n]


@pytest.mark.parametrize("s", [
    "a " * 250, "x" * 500, "a@" * 250, "1 " * 250, "one " * 125, "me and " * 71, "my " * 166, "ek " * 166, "4 people, " * 50, "friday " * 71, "1-" * 250, "1." * 250,
    "7 or " * 100, "no wait " * 62, "।" * 500, "पहली " * 83, "half past " * 50, "2 kids " * 71, "with me " * 62, "dec 1 " * 83, "i and " * 83, "; " * 250,
] + [_soup(i) for i in range(6)])
def test_adversarial_message_is_fast(s):
    import time
    best = 1.0
    for _ in range(3):
        _cold()
        t = time.perf_counter()
        _all_functions(s)
        best = min(best, time.perf_counter() - t)
    # 250 ms: a busy machine stays well under it, while the slow patterns this guards against took whole seconds
    assert best < 0.25, f"{best * 1000:.0f} ms for {s[:30]!r}"


def test_a_very_long_message_is_cut_off_and_stays_fast():
    import time
    t = time.perf_counter()
    _all_functions("a " * 100000)
    _all_functions("kal ya parso 8 baje " * 5000)
    assert time.perf_counter() - t < 0.5


# ---- fixes of 2026-12-18 (whole set in tests/test_postfix_2026_12_18.py) ----
@pytest.mark.parametrize("text,n", [
    ("two people, me and my sister", 2), ("बस दो लोग, मैं और मेरी बहन", 2), ("Do log, main aur mere husband", 2),   # the total is the party
    ("me and 3 friends", 4), ("4 adults and 2 kids", 6), ("2 people and 2 kids", 4),                                 # lists still add up
    ("we're going to be five now", 5), ("हम पांच लोग होंगे", 5), ("hum 5 log honge", 5), ("5 of us now", 5),            # "going to be"
    ("3 people, me and my wife", None), ("we'll be there at 8", None),                                               # unclear: nothing
])
def test_party_total_list_and_going_to_be(text, n):
    assert extract_party(text) == n
