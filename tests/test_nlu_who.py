"""Names, emails, cities and cuisines (backend/agent/nlu_who.py)."""
import pytest

from backend.agent.nlu_who import extract_city, extract_cuisine, extract_email, extract_name, plausible_name, split_email


@pytest.mark.parametrize("text,name", [
    ("Mera naam Rahul hai", "Rahul"),
    ("my name is Priya Sharma", "Priya Sharma"),
    ("my name is priya sharma and I need a table", "Priya Sharma"),
    ("Zoya Khan ke naam se", "Zoya Khan"),
    ("table book karo Rahul Shah ke naam se", "Rahul Shah"),
    ("table book karo rahul ke naam se", "Rahul"),
    ("अनीता राव के नाम से", "अनीता राव"),
    ("that's not my name, it's Sam Roy", "Sam Roy"),
    ("Table in Jaipur tomorrow at 7 pm for 2 please. Name Dev Patel", "Dev Patel"),
    ("table for 4 in Pune tomorrow 7pm, name Dev Rao, dev@example.com", "Dev Rao"),
    ("Karan Singh naam hai", "Karan Singh"),
    ("karan singh naam hai, karan at the rate gmail dot com", "Karan Singh"),
    ("naam Karan Verma rakhna", "Karan Verma"),
    ("naam hai Rahul", "Rahul"),
    ("mera naam Neha Gupta hai aur 4 log hain", "Neha Gupta"),
    ("Neha ke naam par kar do", "Neha"),
    ("मेरा नाम अनिता शर्मा है", "अनिता शर्मा"),
    ("नाम विक्रम सिंह लिख लीजिए", "विक्रम सिंह"),
    ("The name's Arjun Kapoor", "Arjun Kapoor"),
    ("name: Sam Roy", "Sam Roy"),
    ("the name would be Leena D'Souza", "Leena D'Souza"),
    ("put it under Farhan Ali", "Farhan Ali"),
    ("book it under the name of Anne-Marie Dias please", "Anne-Marie Dias"),
    ("in the name of Dr. Kavita Rao", "Kavita Rao"),
    ("Hi, this is Meera Nair, I need a table", "Meera Nair"),
    ("Hello, Siddharth here, table for two tomorrow", "Siddharth"),
    ("Hi I'm Priya, table for 4", "Priya"),
    ("main Rohan bol raha hoon", "Rohan"),
    ("मैं अनिता बोल रही हूँ", "अनिता"),
    ("main Rohan hoon", "Rohan"),
    ("call me Zed", "Zed"),
    ("Hey there, it's Nisha, can I get a table for 3", "Nisha"),
    ("मैं रोहित बात कर रहा हूँ", "रोहित"),
    ("Sujata Das is the name", "Sujata Das"),
    ("change the name from Rahul to Rohit", "Rohit"),
    ("the name is not Rahul, it's Rohit", "Rohit"),
    ("naam Rahul nahi Rohit hai", "Rohit"),
    ("naam change karke Rohit kar do", "Rohit"),
    ("my name is Ronan McDonald", "Ronan McDonald"),
    ("my name is Rahul we are four people", "Rahul"),
])
def test_name_with_a_cue_is_found_even_when_not_asked(text, name):
    assert extract_name(text) == name


@pytest.mark.parametrize("text,name", [
    ("Siddharth", "Siddharth"), ("siddharth", "Siddharth"), ("Priya Nair", "Priya Nair"), ("priya nair", "Priya Nair"),
    ("Rahul mehta", "Rahul Mehta"), ("it's Rahul Mehta", "Rahul Mehta"), ("its rahul mehta", "Rahul Mehta"),
    ("It's Mr. Arjun Rao", "Arjun Rao"), ("that's Rahul", "Rahul"), ("Sure, Priya Nair", "Priya Nair"),
    ("you can put Karan Mehta", "Karan Mehta"), ("you can put karan mehta", "Karan Mehta"), ("uh, Rahul", "Rahul"),
    ("Priya Nair please", "Priya Nair"), ("Karan Singh", "Karan Singh"), ("Karan likh lo", "Karan"), ("rahul rakh do", "Rahul"),
    ("under Rahul", "Rahul"), ("under rahul verma", "Rahul Verma"), ("for Meera", "Meera"), ("अनिता शर्मा", "अनिता शर्मा"),
    ("जी, विक्रम", "विक्रम"), ("विक्रम लिख दीजिए", "विक्रम"), ("April", "April"), ("June Roy", "June Roy"), ("Dev", "Dev"),
    ("Jai", "Jai"), ("Om Prakash", "Om Prakash"), ("aman", "Aman"), ("Sujata Das", "Sujata Das"), ("sujata das", "Sujata Das"),
    ("not Rahul, Rohit", "Rohit"), ("Rahul, sorry, Rohit", "Rohit"), ("Can you put it under Farhan", "Farhan"),
    ("Maria D'Souza, maria at the rate example dot com", "Maria D'Souza"), ("Ajay Kumar Verma", "Ajay Kumar Verma"),
    ("R. Kumar", "R Kumar"), ("main rohan bol raha hoon", "Rohan"),
])
def test_reply_to_what_name(text, name):
    assert extract_name(text, asking_name=True) == name


@pytest.mark.parametrize("text", [
    "yes", "Yes", "haan", "haan kar do", "Haan Kar Do", "sounds good", "Sounds good!", "go ahead", "okay thanks", "हाँ", "हाँ कर दो", "ठीक है",
    "actually make it 9 pm and 3 people", "Actually make it 9 pm", "Pune", "Mumbai", "new delhi", "tomorrow at 8", "Tomorrow", "Friday",
    "kal raat 8 baje", "कल शाम 7 बजे", "4 log", "four", "June 5", "5 june", "why do you need it?", "What name?", "kis naam se?",
    "can I change the time", "do you have parking", "rahul@example.com", "rahul at the rate gmail dot com", "no", "nahi", "cancel it",
    "italian", "wait a minute", "one second", "", "   ", "8", "I'm vegetarian", "what is your name", "whatever", "hello",
])
def test_not_a_name_even_when_asked(text):
    assert extract_name(text, asking_name=True) is None


@pytest.mark.parametrize("text", [
    "Siddharth", "I'm vegetarian", "I'm Vegetarian", "I'm looking at a table for 2 in Delhi tomorrow at 8 pm", "I am coming with Rahul's team",
    "this is for my birthday", "this is urgent", "it's raining", "hello there", "I'm hungry", "मैं शाकाहारी हूँ", "what name did you put?",
    "kis naam se booking hai", "under 500 rupees", "table for 2 in Mumbai", "main kal aaunga", "is there anything here", "Sunday at 8",
    "restaurant ka naam Saffron Courtyard hai", "I'm Indian", "yes please book it", "change the name", "is it under my name",
])
def test_no_name_without_a_clear_cue(text):
    assert extract_name(text) is None


@pytest.mark.parametrize("text,email", [
    ("email rahul at the rate gmail dot com", "rahul@gmail.com"), ("my mail is a.b@example.co.in", "a.b@example.co.in"),
    ("meera dot x at the rate example dot com", "meera.x@example.com"), ("priya.nair at gmail dot com", "priya.nair@gmail.com"),
    ("Priya dot Nair at gmail.com", "priya.nair@gmail.com"), ("karan at d rate gmail dot com", "karan@gmail.com"),
    ("karan at gmail", "karan@gmail.com"), ("my email is karan singh at the rate gmail dot com", "karansingh@gmail.com"),
    ("rahul 12 at the rate example dot com", "rahul12@example.com"), ("rahul dot shah 12 at example dot com", "rahul.shah12@example.com"),
    ("r a h u l at the rate example dot com", "rahul@example.com"), ("sam underscore roy at example dot com", "sam_roy@example.com"),
    ("sam dash roy at example dot co dot in", "sam-roy@example.co.in"), ("Priya Nair, priya at the rate example dot com", "priya@example.com"),
    ("Priya Nair priya at the rate example dot com", "priya@example.com"), ("mera email karan at the rate example dot com hai", "karan@example.com"),
    ("karan one two three at the rate example dot com", "karan123@example.com"), ("ANITA@Example.com", "anita@example.com"),
    ("anita@example.com.", "anita@example.com"), ("a@example.com. Rahul here", "a@example.com"), ("a@example.com. In Pune", "a@example.com"),
    ("priya एट द रेट जीमेल डॉट कॉम", "priya@gmail.com"), ("a @ example . com", "a@example.com"),
    ("email likhiye tanvi dot m at the rate example dot com", "tanvi.m@example.com"),
    ("not a@example.com, b@example.com", "b@example.com"), ("karan+vaiu@example.com", "karan+vaiu@example.com"),
])
def test_email(text, email):
    assert extract_email(text) == email


@pytest.mark.parametrize("text", ["table at 8 pm", "see you at the restaurant", "at the rate", "priya at marina", "a@b", "",
                                  "अनिता एट द रेट जीमेल डॉट कॉम"])
def test_no_email(text):
    assert split_email(text) == (text, None)


def test_split_email_leaves_the_rest_of_the_message():
    rest, email = split_email("Table for 2, Rahul12@example.com. Name Rahul Shah")
    assert email == "rahul12@example.com" and "@" not in rest and "12" not in rest and "Name Rahul Shah" in rest


@pytest.mark.parametrize("text,city", [
    ("book a table for 2 in Indore", "indore"), ("इंदौर में 2 लोग", "indore"), ("Bombay", "mumbai"), ("in Bengaluru", "bangalore"),
    ("dilli mein", "delhi"), ("New Delhi", "delhi"), ("Calcutta", "kolkata"), ("madras", "chennai"), ("Poona", "pune"), ("बेंगलुरु में", "bangalore"),
    ("not Mumbai, Pune", "pune"), ("Pune not Mumbai", "pune"), ("Mumbai nahi Pune", "pune"), ("मुंबई नहीं पुणे", "pune"),
    ("Pune instead of Mumbai", "pune"), ("Mumbai, no wait, Delhi", "delhi"), ("table in Pune, I'm visiting from Mumbai", "pune"),
    ("Surat", None), ("punetha", None), ("not Mumbai", None), ("jaipur@example.com", None),
])
def test_city(text, city):
    assert extract_city(text) == city


@pytest.mark.parametrize("text,cuisine", [
    ("we want sushi", "sushi"), ("sushila.p02a@example.com", None), ("chinesey weekend", None), ("South Indian in Chennai", "south indian"),
    ("multi cuisine", "multi-cuisine"), ("multi-cuisine", "multi-cuisine"), ("साउथ इंडियन खाना", "south indian"), ("चाइनीज़ खाना है", "chinese"),
    ("sushila at the rate example dot com", None), ("hello", None),
])
def test_cuisine(text, cuisine):
    assert extract_cuisine(text) == cuisine


@pytest.mark.parametrize("name,ok", [
    ("Rahul Mehta", True), ("अनिता शर्मा", True), ("Dr. Rao", True), ("April", True), ("Das", False), ("Sujata Das", True), ("rahul", True),
    ("Yes", False), ("Haan Kar Do", False), ("Looking At", False), ("Se", False), ("Pune", False), ("Tomorrow", False), ("8", False),
    ("Four", False), ("", False), (None, False), ("हाँ", False), ("a@example.com", False),
])
def test_plausible_name(name, ok):
    assert plausible_name(name) is ok
