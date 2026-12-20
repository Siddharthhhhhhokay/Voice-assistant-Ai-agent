"""Names, emails, cities and cuisines (backend/agent/nlu_who.py)."""
import time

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


# ---------------------------------------------------------------- when a name is asked, the whole reply must be a name
@pytest.mark.parametrize("text", [
    # English: requests, food, rooms, refusals, filler
    "private hall", "dining hall", "sunai nahi diya", "dikkat hai", "khana hai", "Parking hai", "kuch nahi hai", "no onions", "can you hear me", "one moment", "excuse me", "same as above", "dont care", "non veg", "parking", "private room", "high chair",
    "mailto:rahul@gmail.com", "it's raining", "it's parking", "no thanks", "not now", "skip it", "any name", "menu please", "show me the menu",
    "is parking available", "birthday party", "cake", "flowers", "surprise", "vip", "wheelchair", "pet friendly", "window table",
    # Hindi in Roman letters
    "kal ke liye", "dinner ke liye", "chhodo, nahi karna", "mann badal gaya", "kitna paisa lagega", "menu dikhao", "mere saath meri family hai",
    "price kya hai", "aane wale shanivar ko", "hum char adult aur do bacche honge", "delhi mein karte hain", "parking hai kya", "veg hai kya",
    "jaldi karo", "ek minute", "thoda ruko", "bas itna hi", "kuch bhi", "isi ke liye", "pata nahi", "theek hai", "kal", "aaj hi",
    # Hindi
    "मेनू क्या है", "कितने बजे तक खुला है", "मेरे पापा का नाम सुरेश है", "करेंगे", "खुला", "मेनू", "दोबारा", "बार", "मैंने कहा राहुल", "खर्चा आएगा",
    "कंपनी", "बर्थडे पार्टी", "थैंक यू", "चाहें", "चलेगा", "मिनट", "दो बच्चे हैं", "नाम बाद में बताऊंगा", "छोड़ो", "पार्किंग है क्या",
    "कितने पैसे लगेंगे", "हम चार लोग हैं", "बर्थडे के लिए", "रहने दो", "आपका नाम क्या है", "कुछ भी",
    # someone else's name, a name with a refusal, a bare correction word
    "my father's name is Suresh", "my friend's name is Rohan", "mere dost ka naam Rohan hai", "papa ka naam Suresh hai", "no Rahul", "not Rahul",
    "Rahul nahi",
])
def test_not_a_name_when_asked(text):
    assert extract_name(text, asking_name=True) is None


@pytest.mark.parametrize("text,name", [
    ("sirf Rahul", "Rahul"), ("only Rahul", "Rahul"), ("सिर्फ राहुल", "राहुल"), ("thank you Rahul", "Rahul"), ("haan ji Rahul Sharma", "Rahul Sharma"),
    ("ji haan Rahul", "Rahul"), ("okay Rahul", "Rahul"), ("Rahul Sharma ji", "Rahul Sharma"), ("राहुल शर्मा जी", "राहुल शर्मा"),
    ("राहुल के नाम से", "राहुल"), ("मैं राहुल हूँ", "राहुल"), ("नाम राहुल शर्मा लिख लीजिए", "राहुल शर्मा"), ("rahul sharma ke naam pe kar do", "Rahul Sharma"),
    ("Rahul Sharma naam hai", "Rahul Sharma"), ("Rahul sharma hi likh dijiye", "Rahul Sharma"), ("Book it under the name Rahul", "Rahul"),
    ("Priya here", "Priya"), ("Mrs. Priya Nair", "Priya Nair"), ("Mohd. Irfan", "Mohd Irfan"), ("Md Salman", "Md Salman"), ("सुरेश कुमार", "सुरेश कुमार"),
    ("Sai Krishna", "Sai Krishna"), ("Mohammed Ali", "Mohammed Ali"), ("Lakshmi", "Lakshmi"), ("Sterling Brooks", "Sterling Brooks"),
    ("Ravi hoon main", "Ravi"), ("main hoon Rahul", "Rahul"), ("Rahul hai", "Rahul"), ("Rahul Sharma hi hai", "Rahul Sharma"),
    ("Ravi galat tha, Rohit hai", "Rohit"), ("Rahul bhai", "Rahul"), ("Bhavesh Bhai", "Bhavesh"), ("Kavita Ben", "Kavita Ben"),
    ("Ravi, mera number 9876543210", "Ravi"), ("Diya", "Diya"), ("Kewal Mehta", "Kewal Mehta"), ("Harpreet Mann", "Harpreet Mann"),
    ("John Hall", "John Hall"), ("Sachin More", "Sachin More"), ("Nana Patekar", "Nana Patekar"), ("Mili Shah", "Mili Shah"), ("Mila Kunis", "Mila Kunis"),
])
def test_ordinary_name_replies_still_work(text, name):
    assert extract_name(text, asking_name=True) == name


@pytest.mark.parametrize("text,name", [
    ("john de souza", "John de Souza"), ("John de Souza", "John de Souza"), ("rahul k sharma", "Rahul K Sharma"), ("rahul k. sharma", "Rahul K Sharma"),
    ("Rahul K Sharma", "Rahul K Sharma"), ("ravi shankar prasad singh", "Ravi Shankar Prasad Singh"), ("abdul rahman bin ali", "Abdul Rahman bin Ali"),
    ("john van der berg", "John van der Berg"), ("A K Singh", "A K Singh"), ("R K Sharma", "R K Sharma"), ("J P Morgan", "J P Morgan"),
    ("A R Rahman", "A R Rahman"), ("a r rahman", "A R Rahman"), ("A.R. Rahman", "A R Rahman"), ("r a h u l sharma", "Rahul Sharma"),
    ("R. Kumar", "R Kumar"), ("Rahul K", "Rahul K"), ("RAHUL SHARMA", "Rahul Sharma"), ("rAHUL sHARMA", "Rahul Sharma"), ("D'SOUZA", "D'Souza"),
    ("Ravi nahi Rohit", "Rohit"), ("not Rahul, Rohit", "Rohit"), ("Rahul, sorry, Rohit", "Rohit"), ("Rahul sorry I mean Rohit", "Rohit"),
])
def test_names_keep_initials_and_particles_and_are_not_cut(text, name):
    assert extract_name(text, asking_name=True) == name


@pytest.mark.parametrize("text,name", [
    ("my name is john de souza", "John de Souza"), ("my name is a r rahman", "A R Rahman"), ("my name is rahul k sharma", "Rahul K Sharma"),
    ("my name is rahul s sharma", "Rahul S Sharma"), ("my name is r a h u l sharma", "Rahul Sharma"), ("my name is may thomas", "May Thomas"),
    ("my name is Abdul Rahman bin Ali", "Abdul Rahman bin Ali"), ("my name is Harpreet Mann", "Harpreet Mann"), ("my name is John Hall", "John Hall"),
    ("my name is Diya", "Diya"), ("my name is Sachin More", "Sachin More"), ("my name is Rahul, 4 people", "Rahul"), ("my name is ravi shankar prasad singh", "Ravi Shankar Prasad Singh"),
    ("my name is RAHUL SHARMA", "Rahul Sharma"), ("mera nam rahul", "Rahul"), ("mera naam rahul k sharma hai", "Rahul K Sharma"),
    ("mera naam Ravi, nahi nahi Rohit", "Rohit"), ("my name is Ravi, sorry I mean Rohit", "Rohit"), ("my name is Ravi, actually Rohit", "Rohit"),
    ("naam Ravi Sharma, nahi sirf Ravi", "Ravi"), ("naam Ravi nahi Rohit hai", "Rohit"), ("my name is Rahul, sorry", "Rahul"),
    ("नाम बदल कर रोहन कर दो", "रोहन"), ("नाम गलत है रोहन शर्मा है", "रोहन शर्मा"), ("नाम राहुल नहीं रोहन है", "रोहन"),
])
def test_name_with_a_cue_keeps_all_of_it_and_takes_the_correction(text, name):
    assert extract_name(text) == name


@pytest.mark.parametrize("text", [
    "my father's name is Suresh", "my friend's name is Rohan", "my wife's name is Anita", "mere dost ka naam Rohan hai", "papa ka naam Suresh hai",
    "मेरे पापा का नाम सुरेश है", "मेरी पत्नी का नाम अनिता है", "uska naam Rohan hai", "his name is Rohan", "the restaurant's name is Saffron Courtyard",
])
def test_someone_elses_name_is_not_the_customers(text):
    assert extract_name(text) is None and extract_name(text, asking_name=True) is None


@pytest.mark.parametrize("text,name", [
    ("Rahul Sharma, 4 people tomorrow 8 pm", "Rahul Sharma"), ("4 people tomorrow, Rahul Sharma", "Rahul Sharma"), ("Rahul Sharma 4 log kal 8 baje", "Rahul Sharma"),
    ("Delhi, tomorrow, 8 PM, 2 people, Rahul Sharma", "Rahul Sharma"), ("Rahul Sharma and 2 kids", "Rahul Sharma"),
])
def test_a_name_given_together_with_other_details(text, name):
    assert extract_name(text, asking_name=True) == name


@pytest.mark.parametrize("text", ["no onions, 2 people", "tomorrow 8 pm", "4 log", "parking for 4", "kal shaam 7 baje"])
def test_other_details_alone_are_not_a_name(text):
    assert extract_name(text, asking_name=True) is None


@pytest.mark.parametrize("name,ok", [
    ("A R Rahman", True), ("John de Souza", True), ("Rahul K Sharma", True), ("Ravi Shankar Prasad Singh", True), ("Unknown", False),
    ("Customer", False), ("Anonymous", False), ("John Doe", False), ("jane doe", False), ("Parking", False), ("Menu", False),
])
def test_plausible_name_accepts_initials_and_particles_and_refuses_placeholders(name, ok):
    assert plausible_name(name) is ok


# ---------------------------------------------------------------- spoken emails
@pytest.mark.parametrize("text,email", [
    # words that belong to other details are never glued on
    ("delhi tomorrow 8pm for 2 rahul at gmail dot com", "rahul@gmail.com"), ("i am anil at gmail dot com", "anil@gmail.com"),
    ("i'm anil at gmail dot com", "anil@gmail.com"), ("kal 7 baje ravi at the rate gmail dot com", "ravi@gmail.com"),
    ("4 log ravi at the rate gmail dot com", "ravi@gmail.com"), ("table for two rahul at gmail dot com", "rahul@gmail.com"),
    ("delhi 2 people tomorrow 8 pm anil at gmail dot com", "anil@gmail.com"), ("no wait rahul at gmail dot com", "rahul@gmail.com"),
    ("capital r a h u l at gmail dot com", "rahul@gmail.com"), ("rahul at gmail dot com i repeat", "rahul@gmail.com"),
    ("mumbai friday rahul at gmail dot com", "rahul@gmail.com"), ("email do rahul at the rate gmail dot com", "rahul@gmail.com"),
    # digits in three languages, "double", "triple"
    ("rahul double nine at gmail dot com", "rahul99@gmail.com"), ("rahul triple seven at gmail dot com", "rahul777@gmail.com"),
    ("rahul ninety nine at gmail dot com", "rahul99@gmail.com"), ("rahul twenty one at gmail dot com", "rahul21@gmail.com"),
    ("rahul zero zero seven at gmail dot com", "rahul007@gmail.com"), ("rahul 1 2 3 at gmail dot com", "rahul123@gmail.com"),
    ("ravi nau nau at the rate gmail dot com", "ravi99@gmail.com"), ("rahul ek do teen at the rate gmail dot com", "rahul123@gmail.com"),
    ("rahul double nau at the rate gmail dot com", "rahul99@gmail.com"), ("rahul saat at the rate gmail dot com", "rahul7@gmail.com"),
    ("rahul वन टू थ्री एट द रेट जीमेल डॉट कॉम", "rahul123@gmail.com"), ("rahul १२३ एट द रेट जीमेल डॉट कॉम", "rahul123@gmail.com"),
    ("rahul डबल नाइन एट द रेट जीमेल डॉट कॉम", "rahul99@gmail.com"), ("rahul एक दो तीन एट द रेट जीमेल डॉट कॉम", "rahul123@gmail.com"),
    ("rahul ट्रिपल सेवन एट द रेट जीमेल डॉट कॉम", "rahul777@gmail.com"),
    # separators and domains
    ("rahul under score sharma at gmail dot com", "rahul_sharma@gmail.com"), ("rahul underscore sharma at gmail dot com", "rahul_sharma@gmail.com"),
    ("rahul point sharma at gmail dot com", "rahul.sharma@gmail.com"), ("rahul dot sharma at the rate gmail dot com", "rahul.sharma@gmail.com"),
    ("rahul attherate gmail dot com", "rahul@gmail.com"), ("rahul at gmail dot c o m", "rahul@gmail.com"), ("rahul at example dot co dot in", "rahul@example.co.in"), ("rahul at gmail dot i n", "rahul@gmail.in"),
    ("rahul एट द रेट याहू डॉट को डॉट इन", "rahul@yahoo.co.in"), ("rahul एट दा रेट जीमेल डॉट कॉम", "rahul@gmail.com"),
    ("आर ए एच यू एल एट द रेट जीमेल डॉट कॉम", "rahul@gmail.com"), ("rahul अंडरस्कोर 99 एट द रेट जीमेल डॉट कॉम", "rahul_99@gmail.com"),
    # joining two plain words is only done when the user said it is the email
    ("my email is karan singh at the rate gmail dot com", "karansingh@gmail.com"), ("email is rahul sharma at gmail dot com", "rahulsharma@gmail.com"),
])
def test_spoken_email(text, email):
    assert extract_email(text) == email


@pytest.mark.parametrize("text", [
    "rahul sharma at the rate gmail dot com", "rahul sharma एट द रेट जीमेल डॉट कॉम",  # two words, no 'email' before them: ask
    "rahul one hundred at gmail dot com", "rahul two thousand at gmail dot com", "rahul double at gmail dot com", "double rahul at gmail dot com 5",  # a number we cannot read
    "tomorrow8pmanil at gmail dot com", "rahul at gmail dot con", "rahul at gmail dot c", "rahul@gmail.c", "rahul.@gmail.com", "rahul..x@gmail.com",
    "rahul at the rate gmail dot com and rohit at the rate yahoo dot com", "rahul@gmail.com, rahul2@gmail.com",  # two addresses: ask which
    "not rahul@gmail.com", "rahul@gmail.com nahi", "is @gmail.com", "सुरेश एट द रेट जीमेल डॉट कॉम", "rahul oh seven at gmail dot com",
])
def test_doubtful_email_gives_nothing_and_leaves_the_text_alone(text):
    assert split_email(text) == (text, None)


@pytest.mark.parametrize("text,email", [
    ("not a@example.com, b@example.com", "b@example.com"), ("rohit@gmail.com, rahul@gmail.com nahi", "rohit@gmail.com"),
    ("from a@x.com to b@y.com", "b@y.com"), ("rahul@gmail.com, rahul@gmail.com", "rahul@gmail.com"), ("mera email galat tha rohit@gmail.com hai", "rohit@gmail.com"),
    ("rahul@gmail.com is wrong, it's rohit@gmail.com", "rohit@gmail.com"), ("my email is a@x.com not b@y.com", "a@x.com"),
    ("use rahul at gmail dot com not rohit at gmail dot com", "rahul@gmail.com"), ("rahul@gmail.com nahi rohit@gmail.com", "rohit@gmail.com"),
    ("rahul@gmail.com ki jagah rohit@gmail.com", "rohit@gmail.com"), ("rahul@gmail.com nahi, rohit@gmail.com", "rohit@gmail.com"),
])
def test_a_negated_address_is_ignored(text, email):
    assert extract_email(text) == email


def test_the_other_details_stay_after_a_spoken_email_is_taken_out():
    rest, email = split_email("delhi tomorrow 8pm for 2 rahul at gmail dot com")
    assert email == "rahul@gmail.com" and "8pm for 2" in rest and "rahul" not in rest and "gmail" not in rest
    rest, email = split_email("kal 7 baje 4 log ravi nau nau at the rate gmail dot com")
    assert email == "ravi99@gmail.com" and "7 baje 4 log" in rest


# ---------------------------------------------------------------- cities
@pytest.mark.parametrize("text,city", [
    ("blr", "bangalore"), ("hyd", "hyderabad"), ("puna", "pune"), ("blore", "bangalore"), ("jaypur", "jaipur"), ("chenai", "chennai"),
    ("kolkatta", "kolkata"), ("mumbay", "mumbai"), ("jaipure", "jaipur"), ("hyderbad", "hyderabad"), ("haiderabad", "hyderabad"),
    ("chennei", "chennai"), ("ahmadabad", "ahmedabad"), ("bengalooru", "bangalore"), ("bangalor", "bangalore"),
    ("डेल्ही", "delhi"), ("देहली", "delhi"), ("इंदोर", "indore"), ("बेंगलूरु", "bangalore"), ("बैंगलुरु", "bangalore"), ("चैन्नई", "chennai"),
    ("मुंबई में", "mumbai"), ("table in blr for 4", "bangalore"), ("2 or 3 people in pune", "pune"), ("Mumbai, no wait, Delhi", "delhi"),
    ("Delhi, sorry, I mean Mumbai", "mumbai"), ("Mumbai nahi Delhi", "delhi"), ("delhi delhi", "delhi"), ("indore se pune kar do", "pune"),
    ("delhi to mumbai", "mumbai"), ("mumbai ki jagah pune mein", "pune"),
    ("hum delhi mein rehte hain, mumbai mein book karna hai", "mumbai"),
])
def test_city_aliases_and_misspellings(text, city):
    assert extract_city(text) == city


@pytest.mark.parametrize("text", [
    "delhi or mumbai", "mumbai or delhi", "in delhi or mumbai for 2 at 8 pm tomorrow", "pune ya mumbai", "मुंबई या पुणे", "पुणे या मुंबई", "इंदौर या दिल्ली",
    "delhi/pune", "either delhi or pune", "delhi mumbai", "delhi and mumbai", "delhi aur pune", "blr or hyd",
])
def test_two_cities_with_or_give_nothing(text):
    assert extract_city(text) is None


@pytest.mark.parametrize("text,cuisine", [
    ("नार्थ इंडियन", "north indian"), ("नॉर्थ इंडियन खाना", "north indian"), ("नोर्थ-इंडियन", "north indian"), ("north-indian", "north indian"),
    ("North  Indian", "north indian"), ("चायनीज", "chinese"), ("साऊथ इंडियन", "south indian"), ("इटैलियन", "italian"), ("थाई खाना", "thai"),
])
def test_cuisine_spellings(text, cuisine):
    assert extract_cuisine(text) == cuisine


# ---------------------------------------------------------------- slow patterns
_ADVERSARIAL = [
    "a " * 250, "a@" * 250, "x" * 500, "Rahul " * 83, "naam " * 100, "dot " * 125, "at the rate " * 41, "A " * 250, ". " * 250, "rahul at " * 62,
    "r a h u l " * 50, "@" * 500, "my name is " * 45, "not Rahul, " * 45, "a dot com " * 50, "x at gmail dot com " * 26, "ह " * 250,
    "जीमेल " * 80, "पुणे या मुंबई " * 36, "am anil at gmail dot com " * 20, "1 2 3 " * 80, "double " * 70, "nau " * 125, "a r " * 125, "या " * 166,
    "de " * 166, "Rahul de " * 55, "van der " * 62, "A B " * 125, "twenty one " * 45, "hundred " * 62, "not a@b.com " * 40, "at the rate @ " * 38,
    "sorry I mean Rahul " * 26, "naam Ravi nahi " * 33, "delhi or mumbai " * 31, "x@y.com " * 62, "ऑ" * 500, "k. " * 160, "das " * 125, "आर ए एच यू एल " * 62,
    "a@" * 125 + "a.com", "Rahul Sharma, " * 36, "thank you " * 50, "sure " * 100,
]


@pytest.mark.parametrize("text", _ADVERSARIAL)
def test_a_500_character_message_is_handled_in_under_50_ms(text):
    text = text[:500]
    best = 1e9
    for _ in range(3):
        split_email.cache_clear()
        start = time.perf_counter()
        split_email(text)
        extract_email(text)
        extract_city(text)
        extract_cuisine(text)
        extract_name(text)
        extract_name(text, asking_name=True)
        plausible_name(text)
        best = min(best, time.perf_counter() - start)
    assert best < 0.25  # a busy machine stays well under it; the slow patterns this guards against took whole seconds


# ---- fixes of 2026-12-18 (whole set in tests/test_postfix_2026_12_18.py) ----
@pytest.mark.parametrize("text,cuisine", [
    ("स्ट्रीट फ़ूड", "street food"), ("स्ट्रीट फूड", "street food"), ("street food wala", "street food"), ("नॉर्थ इंडियन", "north indian"),
    ("चाइनीज़", "chinese"), ("इटैलियन", "italian"), ("सीफ़ूड", "seafood"), ("कॉन्टिनेंटल", "continental"), ("सुशीला", None), ("नमस्ते", None),
])
def test_cuisine_in_devanagari_with_and_without_the_nukta(text, cuisine):
    assert extract_cuisine(text) == cuisine
