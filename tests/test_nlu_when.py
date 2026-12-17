"""Dates, times and party sizes in English, Hindi and Hinglish. Today is Monday 2026-12-14 unless a test says otherwise."""
from datetime import date

import pytest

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
    # Hindi and Hinglish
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
