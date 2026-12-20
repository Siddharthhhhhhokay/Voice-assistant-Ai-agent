"""Dates, times and party sizes in English and Hindi (also Hindi words in Roman letters). Deterministic, no network.

Principle: when a phrase is ambiguous ("next Friday", "the weekend", "7 or 8 baje", "Saturday or Sunday") or only half
understood ("8 pm or later", "last Friday", "7th December" a few days ago) return nothing (or `date_options` for two days) so the
agent asks. Every number is claimed once: dates are found first, then times, then people, each on the text with the earlier
claims blanked out. A correction in the same sentence ("for 3, no wait 4", "8 pm, actually 9") wins. A reply that is only a
number is accepted when the rest is filler words ("maybe 6", "9 works"), never when it has other words ("ek sawal hai").
Input is cut at 1500 characters and results are cached, so a long or hostile message cannot make the patterns run long.
"""
import re
import unicodedata
from datetime import date, timedelta
from functools import lru_cache
from typing import Optional

_nfc = lambda s: unicodedata.normalize("NFC", s)  # noqa: E731
_D = "ऀ-ॿ"
_B, _E = rf"(?<![\w{_D}])", rf"(?![\w{_D}])"  # word edges; \b breaks on Devanagari vowel signs


def _alt(words) -> str:
    return "|".join(re.escape(_nfc(w)) for w in sorted(words, key=len, reverse=True))


def _re(p: str):
    return re.compile(_nfc(p))


# ---- vocabulary ----
_CARD = {}
for _n, _ws in {
    1: "one ek एक", 2: "two do दो", 3: "three teen tin तीन थ्री", 4: "four char chaar चार फोर", 5: "five paanch panch paach पांच पाँच पाच फाइव",
    6: "six chhe che chhah chah chhai छह छः छे छ सिक्स", 7: "seven saat सात सेवन", 8: "eight aath aat आठ", 9: "nine nau नौ नाइन", 10: "ten das दस टेन",
    11: "eleven gyarah gyaarah gyara ग्यारह", 12: "twelve barah baarah baraah bara बारह", 13: "thirteen terah तेरह",
    14: "fourteen chaudah चौदह", 15: "fifteen pandrah pandra पंद्रह पन्द्रह", 16: "sixteen solah सोलह",
    17: "seventeen satrah सत्रह", 18: "eighteen atharah athaarah अठारह", 19: "nineteen unnees unnis उन्नीस", 20: "twenty bees बीस",
    21: "ikkees ikkis इक्कीस", 22: "baees bais baais बाईस बाइस", 23: "teis teyis तेईस तेइस", 24: "chaubees chaubis चौबीस",
    25: "pachees pachis pachchis pachchees पच्चीस", 26: "chhabbees chhabbis chabbis छब्बीस", 27: "sattais sattaees सत्ताईस सत्ताइस",
    28: "atthais athais atthaees अट्ठाईस अट्ठाइस अठाईस", 29: "untees unatis untis उनतीस उन्तीस", 30: "thirty tees तीस थर्टी", 31: "ikattees ikattis iktees इकतीस इकत्तीस",
}.items():
    for _w in _ws.split():
        _CARD[_nfc(_w)] = _n
_UNITS = ["one", "two", "three", "four", "five", "six", "seven", "eight", "nine"]
_ORD = dict(zip("first second third fourth fifth sixth seventh eighth ninth tenth eleventh twelfth thirteenth fourteenth "
                "fifteenth sixteenth seventeenth eighteenth nineteenth twentieth".split(), range(1, 21)))
for _i, _u in enumerate(_UNITS, 1):
    for _sep in (" ", "-"):
        _CARD[f"twenty{_sep}{_u}"] = 20 + _i
        _ORD[f"twenty{_sep}{list(_ORD)[_i - 1]}"] = 20 + _i
_CARD.update({"thirty one": 31, "thirty-one": 31})
_ORD.update({"thirtieth": 30, "thirty first": 31, "thirty-first": 31})
_DAYS = {**_CARD, **_ORD}

_N = rf"{_B}(?:\d{{1,2}}|{_alt(_CARD)}){_E}"
_DAYN = rf"{_B}(?:\d{{1,2}}(?:st|nd|rd|th)?|{_alt(_DAYS)}){_E}"


def _val(tok: str) -> Optional[int]:
    tok = re.sub(_nfc(r"(?<=\d)(?:st|nd|rd|th|\s?वीं|\s?वां|\s?वी|\s?वाँ)$"), "", tok.strip())
    return int(tok) if tok.isdigit() else _DAYS.get(tok) or _HI_ORD.get(tok)


_MONTHS = {
    "january": 1, "jan": 1, "janvari": 1, "janwari": 1, "february": 2, "feb": 2, "farvari": 2, "march": 3, "mar": 3, "april": 4, "apr": 4,
    "may": 5, "june": 6, "jun": 6, "july": 7, "jul": 7, "august": 8, "aug": 8, "september": 9, "sept": 9, "sep": 9, "october": 10,
    "oct": 10, "november": 11, "nov": 11, "december": 12, "dec": 12, "disambar": 12,
    "जनवरी": 1, "फरवरी": 2, "फ़रवरी": 2, "मार्च": 3, "अप्रैल": 4, "मई": 5, "जून": 6, "जुलाई": 7, "अगस्त": 8, "सितंबर": 9,
    "सितम्बर": 9, "अक्टूबर": 10, "अक्तूबर": 10, "नवंबर": 11, "नवम्बर": 11, "दिसंबर": 12, "दिसम्बर": 12,
}
_MONTHS = {_nfc(k): v for k, v in _MONTHS.items()}
_MON = rf"{_B}(?:{_alt(_MONTHS)}){_E}"

_WD = [
    r"mondays?|som[vw]aa?r|सोमवार|मंडे|मन्डे",
    r"tuesdays?|tues|mangal(?:[vw]aa?r)?|मंगलवार|मंगल|ट्यूज़डे|ट्यूजडे|ट्यूसडे",
    r"wednesdays?|wednsday|wensday|budh(?:[vw]aa?r)?|बुधवार|वेडनेसडे|वेन्सडे",
    r"thursdays?|thurs|gur[uo]o?[vw]aa?r|brihaspati(?:[vw]aa?r)?|veer[vw]aa?r|गुरुवार|गुरूवार|बृहस्पतिवार|वीरवार|थर्सडे",
    r"fridays?|fri|shukra?[vw]aa?r|शुक्रवार|फ्राइडे|फ्रायडे",
    r"saturdays?|saterday|satarday|shani[vw]aa?r|शनिवार|शनिचर|सैटरडे|सैटर्डे|सेटरडे",
    r"sundays?|ravi[vw]aa?r|[ae]?it[vw]aa?r|रविवार|इतवार|संडे|सन्डे",
]
_WD_SHORT = ["mon", "tue", "wed", "thu|thur", "fri", "sat", "sun"]  # only with a cue: "sat" and "sun" are ordinary words
_WDAY = rf"{_B}(?:{'|'.join(_WD)}){_E}"


def _wd(tok: str) -> Optional[int]:
    for i, p in enumerate(_WD):
        if re.fullmatch(_nfc(p), tok) or re.fullmatch(_WD_SHORT[i], tok):
            return i
    return None


_AMPM = rf"(?:[ap]\s?\.?\s?m{_E}\.?(?!\s+i\b)|एएम|पीएम|ए\.?\s?एम|पी\.?\s?एम)"
_BAJE = rf"(?:baje|bajey|bajkar|bajke|bajkr|baj|बजे|बजें|बजकर|बज\s?कर|बजके|o'?\s?clock|oclock){_E}"
_PEOPLE = (r"(?:logon?|logo|log|people|peoples|persons?|ppl|guests?|pax|heads?|diners?|folks|members?|adults?|seats?|seaters?|covers?|"
           r"jane|jano|bande|bando|vyakti|lo?gs|लोग|लोगों|लोगो|जन|जने|जनों|बंदे|मेहमान|मेहमानों|व्यक्ति|व्यक्तियों|पीपल|पर्सन|पर्सन्स|आदमी|आदमियों|गेस्ट|गेस्ट्स)")
_COMP = (r"(?:friends?|buddies|mates?|colleagues?|coworkers?|others?|more|kids?|child(?:ren)?|bab(?:y|ies)|adults?|men|women|ladies|gents|boys?|girls?|"
         r"cousins?|relatives?|dost|doston|bachch?[eoa]n?|bacche|bache|bacha|bade|दोस्त|दोस्तों|बच्चे|बच्चों|बच्चा|बड़े|एडल्ट|एडल्ट्स|किड्स|चिल्ड्रन)")
_KIDS = r"(?:kids?|child(?:ren)?|bab(?:y|ies)|bachch?[eoa]n?|bacche|bache|bacha|बच्चे|बच्चों|बच्चा|किड्स|चिल्ड्रन)"
_FORUS = r"(?:of\s+us|of\s+them)"
_KELIYE = r"(?:ke\s+li(?:ye|e|y)|k\s+liye|के\s+लिए|के\s+लिये)"
_NAHI = r"(?:nahin?|nahee|nai|नहीं|नही)"
_HALVES = r"(?:half\s+past|quarter\s+(?:past|to|after)|sa+d?dh?e|sa+rhe|sawa|savaa?|pau?ney?|pou?ney?|pone|साढ़े|साढे|साड़े|सवा|पौने)"

# ---- normalising ----
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_GREET = _re(rf"{_B}(?:(?:good|gud)\s*(?:morning|afternoon|evening|night|noon)|गुड\s*(?:मॉर्निंग|इवनिंग|आफ्टरनून|नाइट)|शुभ\s+(?:संध्या|रात्रि|प्रभात)|shubh\s+\w+){_E}")
_VERB = r"(?:kar|karwa|karva|kara|rakh|bata|bataa|de|likh|laga|lagwa|hata|bana|banwa|dikha|bol|bhej|book|dila|rehne|jaane|jane|daal|dal|badal)"
_VERB_HI = r"(?:कर|करवा|करा|रख|बता|दे|लिख|लगा|लगवा|हटा|बना|दिखा|बोल|भेज|बुक|दिला|रहने|जाने|डाल|बदल)"
_MULTIPLIER = r"(?:hundred|thousand|lakh|lakhs|crore|million|sau|hazaar|hazar|सौ|हज़ार|हजार|लाख|करोड़)"
_NOT_NUMBERS = [
    _re(rf"{_B}{_VERB}\s+do{_E}(?!\s*(?:{_PEOPLE}|{_BAJE}|din))"),
    _re(rf"{_B}{_VERB_HI}\s+दो{_E}(?!\s*(?:{_PEOPLE}|{_BAJE}|दिन))"),
    _re(rf"{_B}(?:you|we|i|to|can|could|please|pls|they|will|would|don't)\s+do{_E}"),
    _re(rf"{_B}do\s+(?:you|we|i|it|that|this|the|have|not|they|me|let){_E}"),
    _re(rf"{_B}(?:ek|one|1|एक)\s+(?:table|booking|reservation|baar|bar|sec(?:ond)?|min(?:ute)?|moment|more\s+thing|thing|aur|टेबल|बुकिंग|रिज़र्वेशन|बार|मिनट|सेकंड|सेकेंड|और)s?{_E}"),
    _re(rf"{_B}(?:this|that|which|first|second|last|no|any|other|another|the|next|later|earlier|former|latter|nearer|nearest|sooner|closest)\s+one{_E}"),
    _re(rf"{_B}(?:a|just\s+a|wait\s+a|hold\s+a)\s+(?:second|sec|minute){_E}"),
    _re(rf"{_N}\s+{_MULTIPLIER}{_E}"),  # "one hundred" is not 1
]
_DURATION = _re(rf"{_N}\s*(?:tables|टेबल|minutes?|mins?|मिनट|hours?|hrs?|ghante?|घंटे)(?!\s*(?:to|past|before))(?:\s+for{_E})?{_E}")
_AFTER_BAJE = _re(rf"(?:{_BAJE})\s*(?:ko|को|kar|कर|ke|के)?\s*$")  # "7 baje 30 minute": the 30 is minutes of the clock
_TWO = _re(rf"{_B}टू(?=\s+{_PEOPLE}{_E})")  # Chrome hi-IN writes "two people" like this; a lone "टू" is not a number
_TWO_FOR = _re(rf"{_B}(?:फॉर|फोर)\s+टू{_E}")
_DAYWORD = r"(?:day\s+after\s+tomorrow|tomorrow|today|tonight|kal|parso|parson|aaj|कल|परसों|आज)"
_ITEM = (rf"(?:{_HALVES}\s+)?(?:{_B}\d{{1,2}}:\d\d|{_DAYN}|{_WDAY}|{_B}{_DAYWORD}{_E})"
         rf"(?:\s*(?:{_AMPM}|{_BAJE}|{_PEOPLE}{_E}|tarikh|तारीख))?")
_NEGATED = [
    _re(rf"{_B}(?:instead\s+of|rather\s+than|(?<!why )(?<!if )not)\s+(?:(?:for|at|on|the|next)\s+)*{_ITEM}"),
    _re(rf"{_ITEM}\s*(?:(?:ko|ka|ki|ke|को|का|के|{_KELIYE})\s+)?(?:{_NAHI}|ki\s+jagah|ke\s+badle|ke\s+bajaye?|की\s+जगह|के\s+बदले|के\s+बजाय){_E}"),
]
_FIX = _re(rf";;|{_B}(?:actually|sorry|wait|no|nope|rather|balki|change|make\s+it|make\s+that|i\s+mean|scratch\s+that|correction|oops|{_NAHI}|ab|"
           rf"बल्कि|सॉरी|अब|मेरा\s+मतलब){_E}")
_MAX_CHARS = 1500  # a booking message is a sentence or two; longer input is cut off so no pattern can be made to run long
_VIEWS = 2  # the last corrections are enough: "A, no B, no C, actually D"


def _norm(text: str) -> str:
    return _norm_cached((text or "")[:_MAX_CHARS])


@lru_cache(maxsize=1024)
def _norm_cached(text: str) -> str:
    t = unicodedata.normalize("NFC", text).translate({0x966 + i: str(i) for i in range(10)} | {0x964: " , ", 0x965: " , "})
    t = t.replace("’", "'").replace("‘", "'").replace("–", "-").replace("—", " , ").lower()
    t = _EMAIL.sub(" , ", t)
    return re.sub(r"\s+", " ", t).strip()


def normalize(text: str) -> str:
    return _norm(text)


def _prep(text: str) -> str:
    return _prep_cached((text or "")[:_MAX_CHARS])


@lru_cache(maxsize=1024)
def _prep_cached(text: str) -> str:
    t = _GREET.sub(" , ", _norm_cached(text))
    for p in _NEGATED:
        t = p.sub(" ;; ", t)  # ";;" also marks "a correction happened here"
    t = _DURATION.sub(lambda m: m.group(0) if _AFTER_BAJE.search(m.string[:m.start()]) else " , ", t)
    for p in _NOT_NUMBERS:
        t = p.sub(" , ", t)
    t = _TWO.sub("2", _TWO_FOR.sub("for 2", t))
    return re.sub(r"\s+", " ", t).strip()


def _tails(t: str):
    """[(text before a correction, text after it)], the last correction first."""
    return [(t[:m.start()], t[m.end():].strip()) for m in list(_FIX.finditer(t))[-_VIEWS:][::-1]]


def _cuts(t: str):
    """[(where the text before a correction ends, where the text after it starts)], the last correction first, then (None, 0) for everything."""
    return [(m.start(), m.end()) for m in list(_FIX.finditer(t))[-_VIEWS:][::-1]] + [(None, 0)]


def _views(t: str):
    """The text after the last correction word first, then the one before it, then everything: the correction wins."""
    for _, tail in _tails(t):
        yield tail
    yield t


def _blank(t: str, spans) -> str:
    for a, b in spans:
        t = t[:a] + "," * (b - a) + t[b:]  # same length, so positions stay valid
    return t


# ---- dates ----
_NEW_YEAR = r"new\s+year'?s?|naya\s+saal|naye\s+saal|नया\s+साल|नए\s+साल|नये\s+साल|न्यू\s+ईयर"
_EVE = r"(?:(?:की\s+)?(?:eve|ईव|इव|पूर्व\s?संध्या)|ki\s+raat|की\s+रात)"
_HOLIDAYS = [
    (_re(rf"{_B}(?:(?:{_NEW_YEAR})\s+{_EVE})(?:'s)?{_E}"), 12, 31),
    (_re(rf"{_B}(?:christmas|xmas|x-mas|क्रिसमस)\s+{_EVE}{_E}"), 12, 24),
    (_re(rf"{_B}boxing\s+day{_E}"), 12, 26),
    (_re(rf"{_B}(?:christmas|xmas|x-mas|क्रिसमस|bada\s+din|बड़ा\s+दिन|बड़े\s+दिन)(?:\s+day)?{_E}"), 12, 25),
    (_re(rf"{_B}(?:{_NEW_YEAR})(?:\s+day)?{_E}"), 1, 1),
    (_re(rf"{_B}valentine'?s?(?:\s+day)?{_E}"), 2, 14),
    (_re(rf"{_B}republic\s+day{_E}"), 1, 26),
    (_re(rf"{_B}independence\s+day{_E}"), 8, 15),
]
_WEEK = r"(?:hafte|hafta|haftey|week|हफ्ते|हफ़्ते|हफ्ता|सप्ताह)"
_NEXT = r"(?:next|nxt|following|agle|agla|agli|अगले|अगला|अगली)"
_NOT_A_DAY = rf"(?!\s*(?:{_AMPM}|{_BAJE}|{_PEOPLE}{_E}|{_COMP}{_E}|{_FORUS}|:\d|\.\d))"
_ISO = re.compile(r"(?<!\d)(\d{4})-(\d{2})-(\d{2})(?!\d)")
_SLASH = re.compile(r"(?<![\d/])(?!24/7)(\d{1,2})(?:/(\d{1,2})(?:/(\d{4}|\d{2}))?|[-.](\d{1,2})[-.](\d{4}|\d{2}))(?![\d/])")
_DM_PLAIN = _re(rf"(?<![\d/.-])(\d{{1,2}})([-.])(\d{{1,2}})(?![\d/-]|\.\d){_NOT_A_DAY}")  # "28-12", "20.12": only when it can be nothing else
# Hindi ordinals: पहली जनवरी, पाँचवीं तारीख
_HI_ORD = {}
for _n, _ws in {1: "पहला पहली पहले", 2: "दूसरा दूसरी दूसरे", 3: "तीसरा तीसरी तीसरे", 4: "चौथा चौथी चौथे", 6: "छठा छठी छठे छठवीं छठवां"}.items():
    for _w in _ws.split():
        _HI_ORD[_nfc(_w)] = _n
for _w, _n in list(_CARD.items()):
    if _n >= 5 and re.fullmatch("[ऀ-ॿ]+", _w) and _w not in ("छ", "छे"):
        for _suf in ("वीं", "वां", "वी", "वाँ"):
            _HI_ORD.setdefault(_nfc(_w + _suf), _n)
_HORD = rf"(?:{_B}(?:{_alt(_HI_ORD)}){_E}|{_B}\d{{1,2}}\s?(?:वीं|वां|वी|वाँ){_E})"
_DAYX = rf"(?:{_DAYN}|{_HORD})"
_DAY_MONTH = _re(rf"({_DAYX})\s*(?:of\s+|ki\s+)?({_MON})(?!\s+(?:i|we|be|you|have){_E})(?:,?\s+(20\d\d)(?!\d))?")
_MONTH_DAY = _re(rf"({_MON})\s+(?:the\s+|ki\s+)?({_DAYN}){_NOT_A_DAY}(?:,?\s+(20\d\d)(?!\d))?")
_MONTH_GLUED = _re(rf"{_B}({_alt(_MONTHS)})(\d{{1,2}})(?!\d){_NOT_A_DAY}")  # "dec19"
_BIG_ORD = _alt([w for w, v in _ORD.items() if v >= 11])
_SMALL_ORD = _alt([w for w, v in _ORD.items() if v <= 10])
# a day number with no cue ("20th", "twentieth") is a date only when a date-like thing follows: "2nd floor" and "my 2nd booking" are not
_FOLLOW = rf"(?=\s*(?:$|[,.;!?-]|(?:ko|को|se|से|ke|के|ka|का|ki|की|of|at|for|in|on|around|about|to|till|until|through|evening|morning|afternoon|night|lunch|dinner|tonight|tak|then|and|please|pls|ok|okay|works|is|or|ya|shaam|sham|raat|subah|dopahar|शाम|रात|सुबह|दोपहर|\d){_E}|\s*(?:{_AMPM}|{_BAJE}|{_MON}|\d)))"
_DAY_ONLY = [
    _re(rf"({_DAYX})\s*(?:tarikh|tareekh|taarikh|tareek|tarik|तारीख|तारीख़|तारीक|तरीख){_E}"),
    _re(rf"({_HORD})\s*(?:ko|को){_E}"),
    _re(rf"{_B}(?:date|tarikh|तारीख)\s*(?:to|is|=|:|ko|को)\s+({_DAYN}){_NOT_A_DAY}"),
    _re(rf"({_B}\d{{1,2}}(?:st|nd|rd|th)){_E}{_FOLLOW}"),
    _re(rf"({_B}(?:{_BIG_ORD})){_E}{_FOLLOW}"),
    _re(rf"{_B}on\s+the\s+((?:{_SMALL_ORD})){_E}(?!\s+(?:one|floor|table))"),
    _re(rf"{_B}on\s+(?:the\s+)?({_B}\d{{1,2}}){_E}{_NOT_A_DAY}(?!/)"),
    _re(rf"({_B}(?:1[3-9]|2\d|3[01]))\s+(?:ko|को){_E}"),
]
_WD_NUM = _re(rf"({_WDAY})\s+(the\s+)?({_B}\d{{1,2}}(?:st|nd|rd|th)?|(?:{_BIG_ORD})){_E}{_NOT_A_DAY}(?!/)")
_PAST_WORD = r"(?:last|previous|pichle|pichhle|pichla|pichli|पिछले|पिछला|पिछली|बीते|बीता|बीती|गुज़रे|गुजरे|guzre|beete|beeta)"
_PAST_DAY = _re(rf"{_B}{_PAST_WORD}\s+(?:(?:hue|huye|hua)\s+)?(?:{_WEEK}\s+(?:(?:ke|ka|ko|mein|me|के|का|को|में)\s+)?)?"
                rf"(?:{_WDAY}|kal|कल|din|दिन|night|raat|रात|evening|शाम|{_WEEK}|weekend|वीकेंड){_E}")
_REL = [
    (_re(rf"{_B}(?:the\s+)?day\s+after\s+(?:tomorrow|tmrw|tmr){_E}|{_B}(?:parso|parson|parsoo?n?|परसों|परसो|(?:डे\s+)?आफ्टर\s+टुमारो){_E}"), 2),
    (_re(rf"{_B}(?:tomorrow|tomorow|tommorow|tommorrow|tmrw|tmr|2morrow|2moro|kal|कल|टुमारो){_E}"), 1),
    (_re(rf"{_B}(?:today|tonight|tonite|aaj|aj|आज|टुडे|this\s+(?:evening|afternoon)){_E}"), 0),
]
_IN_DAYS = _re(rf"{_B}(?:in|after)\s+({_N})\s+(days?|weeks?){_E}|({_N})\s+(days?|weeks?)\s+(?:from\s+(?:now|today)|later){_E}|"
               rf"({_N})\s*(din|दिन|{_WEEK})\s+(?:(?:ke|के)\s+)?(?:baad|bad|बाद|mein|में){_E}")
_DAYS_AFTER = _re(rf"{_B}({_N})\s+days?\s+after\s+(tomorrow|today|tmrw){_E}")
_WITHIN_DAYS = _re(rf"{_B}(?:within|inside|next)\s+({_N})\s+days?{_E}")
_A_WEEK = _re(rf"{_B}(?:in\s+a\s+week|a\s+week\s+from\s+(?:now|today)|a\s+week\s+later){_E}")
_A_FORTNIGHT = _re(rf"{_B}(?:in\s+a\s+fortnight|a\s+fortnight\s+from\s+(?:now|today)|a\s+fortnight\s+later){_E}")
_WEEK_FROM = _re(rf"{_B}a\s+week\s+from\s+(?:this\s+)?({_WDAY}|tomorrow)")
_CUE = r"(?:on|this|coming|upcoming|for|is|इस|aane\s+wale)"
_SHORT = r"(?:mon|tue|wed|thur?|sat|sun)"
_SHORT_WD = _re(rf"{_B}(?:{_CUE}|{_NEXT})\s+({_SHORT}){_E}|{_B}({_SHORT})(?=\s+(?:ko|night|evening|morning|afternoon|lunch|dinner|noon|\d))")
_WEEKEND = r"(?:week\s?-?end|वीकेंड|वीकएंड)"
_LATE_WINDOW = 60  # a day-and-month that went by less than this many days ago is a slip of the tongue, not "next year"


def _roll(month: int, day: int, today: date, year: Optional[int] = None) -> Optional[date]:
    try:
        if year:
            return date(year, month, day)
        d = date(today.year, month, day)
        if d >= today:
            return d
        return None if (today - d).days <= _LATE_WINDOW else date(today.year + 1, month, day)
    except ValueError:
        return None


def _roll_day(day: int, today: date) -> Optional[date]:
    if not 1 <= day <= 31:
        return None
    y, m = today.year, today.month
    while True:
        try:
            if (d := date(y, m, day)) >= today:
                return d
        except ValueError:
            pass
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)


def _nearest(wd: int, today: date) -> date:
    return today + timedelta(days=(wd - today.weekday()) % 7 or 7)


_BOUND_BEFORE = _re(rf"{_B}(?<!day )(?:before|after|until|till|by|not\s+before|not\s+after|no\s+later\s+than|earliest|latest)\s+(?:the\s+)?$")
_BOUND_AFTER = _re(rf"\s*(?:ke\s+baa?d|se\s+p[ae]h[ae]?le|ke\s+p[ae]h[ae]?le|tak|onwards|or\s+later|and\s+later|or\s+earlier|के\s+बाद|से\s+पहले|के\s+पहले|तक){_E}")
_OR = r"(?:or|ya|या|ya\s+phir|ya\s+fir|या\s+फिर)"
_GAP_OR = _re(rf"\s*(?:(?:ko|को|ke|के|at|on|the|in|evening|morning|afternoon|night|dinner|lunch|shaam|sham|raat|subah|dopahar|शाम|रात|सुबह|दोपहर)\s+){{0,3}},?\s*{_OR}\s*(?:the\s+)?")
_GAP_RANGE = _re(r"\s*(?:to|se|से|-|through|till|until|tak|तक|and|aur|और)\s*(?:the\s+)?")
_DAY_AFTER = _re(rf"(?:the\s+)?day\s+after{_E}[\s.!?,]*")


def _merge_alternatives(hits, t: str):
    """Two dates joined by "or" are a question for the user ([d1, d2]); a range or three of them is not understood (None)."""
    out = []
    for h in sorted(hits, key=lambda x: x[0]):
        if out:
            prev = out[-1]
            gap = t[prev[1]:h[0]]
            if prev[1] <= h[0] and len(gap) < 40:
                is_or, is_range = bool(_GAP_OR.fullmatch(gap)), bool(_GAP_RANGE.fullmatch(gap))
                if is_or or is_range:
                    a, b = prev[3], h[3]
                    if is_or and isinstance(a, date) and isinstance(b, date):
                        val = a if a == b else sorted([a, b])
                    else:
                        val = None
                    out[-1] = (prev[0], h[1], min(prev[2], h[2]), val)
                    continue
        out.append(h)
    return out


@lru_cache(maxsize=512)
def _date_hits(t: str, today: date):
    """((start, end, rank, date | [d1, d2] | None), ...). rank 0 = a calendar date, 1 = relative day or weekday, 2 = weekend."""
    hits, work = [], t

    def add(m, rank, value, g=0):
        nonlocal work
        a, b = m.span(g)
        hits.append((a, b, rank, value))
        work = _blank(work, [(a, b)])

    for m in _ISO.finditer(work):
        try:
            add(m, 0, date(*map(int, m.groups())))
        except ValueError:
            add(m, 0, None)
    for m in _SLASH.finditer(work):
        d, mo, y = int(m.group(1)), int(m.group(2) or m.group(4)), m.group(3) or m.group(5)
        if mo > 12 >= d:
            d, mo = mo, d
        val = _roll(mo, d, today, (int(y) + 2000 if len(y) == 2 else int(y)) if y else None)
        if val or (y is None and 1 <= d <= 31 and 1 <= mo <= 12):
            add(m, 0, val)
    for m in _DM_PLAIN.finditer(work):
        d, sep, mo = int(m.group(1)), m.group(2), int(m.group(3))
        if sep == "-" and mo > 12 >= d:
            d, mo = mo, d
        if d > 12 and 1 <= mo <= 12 and not re.search(r"\b(?:at|around|by|@)\s+$", work[:m.start()]):
            add(m, 0, _roll(mo, d, today))
    for p, mo, d in _HOLIDAYS:
        for m in p.finditer(work):
            before = re.search(r"(day\s+)?(after|before)\s+(?:the\s+)?$", work[:m.start()])
            val = _roll(mo, d, today)
            if before:
                val = val + timedelta(days=1 if before.group(2) == "after" else -1) if before.group(1) and val else None
            elif re.match(_nfc(r"\s*(?:ke|के|se|से)\s+(?:baad|pehle|बाद|पहले)"), work[m.end():]):
                val = None
            add(m, 0, val)
    for m in _DAY_MONTH.finditer(work):
        # "table for 2 december 25": the 2 is people, the 25 is the day
        if re.search(r"\b(?:for|of)\s+$", work[:m.start()]) and _re(rf"\s+{_DAYN}{_NOT_A_DAY}").match(work, m.end(2)) and not m.group(3):
            continue
        v = _val(m.group(1))
        add(m, 0, _roll(_MONTHS[m.group(2)], v, today, int(m.group(3)) if m.group(3) else None) if v else None)
    for m in _MONTH_DAY.finditer(work):
        add(m, 0, _roll(_MONTHS[m.group(1)], _val(m.group(2)), today, int(m.group(3)) if m.group(3) else None))
    for m in _MONTH_GLUED.finditer(work):
        add(m, 0, _roll(_MONTHS[m.group(1)], int(m.group(2)), today))
    for m in _DAYS_AFTER.finditer(work):
        add(m, 0, today + timedelta(days=_val(m.group(1)) + (1 if m.group(2) != "today" else 0)))
    for m in _WITHIN_DAYS.finditer(work):
        add(m, 0, None)  # "within 3 days" is a range
    for m in _IN_DAYS.finditer(work):
        n, unit = [g for g in m.groups() if g]
        add(m, 0, today + timedelta(days=_val(n) * (1 if re.match(_nfc("day|din|दिन"), unit) else 7)))
    for m in _WEEK_FROM.finditer(work):
        wd = _wd(m.group(1))
        add(m, 0, today + timedelta(days=8) if wd is None else _nearest(wd, today) + timedelta(days=7))
    for m in _A_WEEK.finditer(work):
        add(m, 0, today + timedelta(days=7))
    for m in _A_FORTNIGHT.finditer(work):
        add(m, 0, today + timedelta(days=14))
    for m in _WD_NUM.finditer(work):
        n = _val(m.group(3))
        if n and 1 <= n <= 31 and (n >= 13 or m.group(2) or not m.group(3).isdigit()) and not _re(rf"\s*(?:{_MON})").match(work, m.end()):
            d = _roll_day(n, today)  # "Friday 25": the day number and the weekday must agree
            add(m, 0, d if d and d.weekday() == _wd(m.group(1)) else None)
    for p in _DAY_ONLY:
        for m in p.finditer(work):
            v = _val(m.group(1))
            if v and 1 <= v <= 31:
                add(m, 0, _roll_day(v, today))

    for m in _PAST_DAY.finditer(work):
        add(m, 1, None)  # "last Friday", "pichle shanivar": the past is not a booking date
    monday_next = today + timedelta(days=7 - today.weekday())
    link = r"(?:'s)?\s+(?:(?:on|ke|ka|ki|mein|me|wale|के|में|की|का)\s+)*"
    for m in _re(rf"{_B}{_NEXT}\s+(?:{_WEEK}|{_WEEKEND}){link}({_WDAY})").finditer(work):
        add(m, 1, monday_next + timedelta(days=_wd(m.group(1))))
    for m in _re(rf"({_WDAY})\s+(?:(?:of|in|ko|को)\s+)?(?:the\s+)?{_NEXT}\s+{_WEEK}{_E}").finditer(work):
        add(m, 1, monday_next + timedelta(days=_wd(m.group(1))))
    for m in _re(rf"{_WDAY}\s+after\s+next|{_B}next\s+to\s+next\s+{_WDAY}").finditer(work):
        add(m, 1, None)
    for m in _re(rf"{_B}{_NEXT}\s+({_WDAY}|{_B}{_SHORT}{_E})").finditer(work):
        d = _nearest(_wd(m.group(1)), today)
        add(m, 1, d if (d - today).days == 7 else [d, d + timedelta(days=7)])
    for p, n in _REL:
        for m in p.finditer(work):
            add(m, 1, today + timedelta(days=n))
    for m in _re(_WDAY).finditer(work):
        add(m, 1, _nearest(_wd(m.group(0)), today))
    for m in _SHORT_WD.finditer(work):
        g = 1 if m.group(1) else 2
        add(m, 1, _nearest(_wd(m.group(g)), today), g)
    for m in _re(rf"({_B}{_NEXT}\s+)?{_B}{_WEEKEND}{_E}").finditer(work):
        sat = today if today.weekday() == 5 else _nearest(5, today)
        if m.group(1):
            sat = monday_next + timedelta(days=5)
        add(m, 2, [sat, sat + timedelta(days=1)])

    # "before Friday", "kal ke baad": a limit, not a day
    bounded = []
    for h in hits:
        if h[3] is not None and (_BOUND_BEFORE.search(t[max(0, h[0] - 30):h[0]]) or _BOUND_AFTER.match(t[h[1]:h[1] + 25])):
            h = (*h[:3], None)
        bounded.append(h)
    return tuple(_merge_alternatives(bounded, t))


_PICK_WORD = _re(r"(?:(?:on\s+)?the\s+)?(?:1st|2nd|first|second|one|two)[\s.!,]*")


def _pick_date(text: str, today: date):
    t = _prep(text)
    if _PICK_WORD.fullmatch(t):  # "the 2nd" alone, while two dates are on offer, is "the second one"
        return None
    last = list(_FIX.finditer(t))[-1:]
    if last and _DAY_AFTER.fullmatch(t[last[0].end():].strip()):  # "tomorrow, actually the day after"
        base = _pick_date_in(t[:last[0].start()], today)
        return base + timedelta(days=1) if isinstance(base, date) else None
    for v in _views(t):
        got = _best(_date_hits(v, today))
        if got is not _NONE:
            return got
    return None


_NONE = object()


def _pick_date_in(v: str, today: date):
    got = _best(_date_hits(v, today))
    return None if got is _NONE else got


def _best(hits):
    if not hits:
        return _NONE
    best = min(h[2] for h in hits)
    return max((h for h in hits if h[2] == best), key=lambda h: h[0])[3]


_DD_MM_LONE = _re(r"\s*(\d{1,2})\s*(?:([-./])|\s)\s*(\d{1,2})\s*[.!]?\s*")
_LONE_ORD = _re(rf"\s*(?:(?:on\s+)?the\s+)?({_SMALL_ORD}){_E}[\s.!]*")


def extract_date(text: str, today: date, asking_date: bool = False) -> Optional[str]:
    got = _pick_date(text, today)
    if isinstance(got, date):
        return got.isoformat()
    if got is None and asking_date:
        t = _prep(text)
        dated = _no_dates(t)
        for _, start in _cuts(t):
            v = t[start:]
            if _date_hits(v, today):
                return None
            for p_short in re.finditer(rf"{_B}{_SHORT}{_E}", v):
                return _nearest(_wd(p_short.group(0)), today).isoformat()
            if _DAY_AFTER.fullmatch(v):  # "day after"
                return (today + timedelta(days=2)).isoformat()
            if (m := _DD_MM_LONE.fullmatch(v)) and (m.group(2) or int(m.group(1)) > 12) and not _T_DOT_BARE.fullmatch(v.strip(" .")):  # "5-1": 5 January
                d = _roll(int(m.group(3)), int(m.group(1)), today)
                return d.isoformat() if d else None
            if (m := _LONE_ORD.fullmatch(v)) and (n := _val(m.group(1))) and n > 2:  # "the fifth"; "first" and "second" pick between two offered dates
                return _roll_day(n, today).isoformat()
            w = dated[start:]
            w = _blank(w, [h[:2] for h in _time_hits(w)])
            if _re(rf"{_N}\s*(?:{_PEOPLE}{_E}|{_FORUS})").search(v) or any(h[1] for h in _party_hits(w)):
                return None  # "for 4", "4 people": that is the party
            n = _lone_number(w)
            if n and 2 < n <= 31:  # a lone 1 or 2 is more likely "the first / second one" than the 1st or 2nd
                return _roll_day(n, today).isoformat()
    return None


def date_options(text: str, today: date) -> Optional[list]:
    got = _pick_date(text, today)
    return [d.isoformat() for d in got] if isinstance(got, list) else None


_OPT_FIRST = _re(rf"{_B}(?:first|1st|former|earlier|nearest|sooner|closest|this\s+(?:one|week|coming)|pehl[aei]|pahl[aei]|is\s+(?:wal[aei]|hafte)|isi|पहल[ाेी]|इस\s+(?:वाल[ाेी]|हफ्ते)|इसी){_E}")
_OPT_SECOND = _re(rf"{_B}(?:second|2nd|latter|later|last|the\s+(?:one\s+)?after|(?:the\s+)?week\s+after|following|next\s+(?:one|week)|doosr[aei]|dusr[aei]|"
                  rf"agl[aei](?:\s+(?:wal[aei]|hafte))?|baad\s+wal[aei]|दूसर[ाेी]|अगल[ाेी](?:\s+(?:वाल[ाेी]|हफ्ते))?|बाद\s+वाल[ाेी]){_E}")


_PICK_NUMBER = _re(r"\s*(?:option\s+|number\s+|no\.?\s*|#\s*)?(1|2|one|two|ek|do|एक|दो)\s*(?:wala|wali|वाला|वाली|please|pls|ji|जी)?\s*[.!]?\s*")
_PICK_INDEX = {"1": 0, "one": 0, "ek": 0, "एक": 0, "2": 1, "two": 1, "do": 1, "दो": 1}


def resolve_option(text: str, options) -> Optional[str]:
    """The user's pick between two offered dates, or None when it is not clear."""
    if not options:
        return None
    t = normalize(text)
    days = [int(o[8:10]) for o in options]
    if m := _PICK_NUMBER.fullmatch(t):  # "1" / "2" / "ek" / "do" pick the first or second offered date
        i = _PICK_INDEX[m.group(1)]
        return options[i] if i < len(options) and not any(d == i + 1 and j != i for j, d in enumerate(days)) else None
    said = {_val(m.group(0)) for m in re.finditer(_DAYN, _re(rf"{_B}(?:first|second|1st|2nd|(?:this|that)\s+one|one){_E}").sub(" ", t))}
    hit = [o for o, d in zip(options, days) if d in said]
    if len(hit) == 1:
        return hit[0]
    a, b = bool(_OPT_FIRST.search(t)), bool(_OPT_SECOND.search(t))
    if a == b or len(options) < 2 or re.search(_nfc(rf"{_B}(?:not|{_NAHI}){_E}"), t) or _re(rf"{_NEXT}\s+{_WDAY}").search(t):
        return None
    return options[0] if a else options[1]


# ---- times ----
_MIN = {"five": 5, "ten": 10, "10": 10, "5": 5, "quarter": 15, "a quarter": 15, "twenty": 20, "20": 20, "twenty five": 25, "twenty-five": 25, "25": 25,
        "fifteen": 15, "15": 15, "half": 30}
_MM = {"fifteen": 15, "thirty": 30, "forty five": 45, "forty-five": 45, "fortyfive": 45, "15": 15, "30": 30, "45": 45, "tees": 30, "pandrah": 15,
       "twenty": 20, "forty": 40, "bees": 20, "chalis": 40, "paintalis": 45, "paitalis": 45, "पंद्रह": 15, "पन्द्रह": 15, "तीस": 30, "थर्टी": 30,
       "बीस": 20, "चालीस": 40, "पैंतालीस": 45, "पैतालीस": 45, "फिफ्टीन": 15}
_MM = {_nfc(k): v for k, v in _MM.items()}
_MINWORDS = {**{w: v for w, v in _CARD.items() if v <= 31}, **_MM, **{_nfc(w): v for w, v in {"पैंतीस": 35, "paintees": 35, "पचास": 50, "pachaas": 50}.items()}}
_MINS = r"(?:minutes?|mins?|मिनट)"
_AMPM_O = rf"(?:\s*({_AMPM}))?"
_T_CLOCK = _re(rf"{_B}([01]?\d|2[0-3]):([0-5]\d)(?!\d){_AMPM_O}")
_T_DOT = _re(rf"{_B}(\d{{1,2}})\.([0-5]\d)\s*(?:({_AMPM})|{_BAJE})|(?:at|around)\s+(\d{{1,2}})\.([0-5]\d)(?!\d)")
_T_DOT_BARE = _re(rf"(?<![\d.$₹])(?<!rs )(?<!rs\. )(\d{{1,2}})\.([0-5][05])(?![\d.%]){_NOT_A_DAY}")  # "8.30" in a sentence
_T_COMPACT = _re(rf"{_B}(\d{{3,4}})\s*({_AMPM})")  # "730pm"
_T_HOURS = _re(rf"{_B}([01]\d|2[0-3])([0-5]\d)\s*(?:hours?|hrs?|h){_E}")  # "2000 hours"
_T_PAST = _re(rf"{_B}({_alt(_MIN)})\s*(?:minutes?\s+)?(past|after|to|till|before)\s+({_N})(?!\s*(?:{_PEOPLE}{_E}|{_FORUS}|:)){_AMPM_O}")
_T_HALF = _re(rf"{_B}half\s+({_N}){_AMPM_O}")
_T_ANDHALF = _re(rf"{_B}({_N})\s+and\s+a\s+half{_E}(?!\s*(?:hours?|hrs?|days?|{_PEOPLE}{_E}|{_COMP}{_E}|ghant|घंट)){_AMPM_O}")
_T_SAADE = _re(rf"{_B}(?:(sa+d?dh?ey?|sa+rhe|sade|साढ़े|साढे|साड़े|साड़े)|(sawa|savaa?|सवा)|(pau?ney?|pou?ney?|pone|पौने|पौन))\s+({_N})")
_T_DEDH = _re(rf"{_B}(?:(dedh|derh|ded|डेढ़|डेढ)|(dhai|dhaai|adhai|ढाई))(?!\s*(?:ghant|घंट|sau|सौ)){_E}(?:\s*{_BAJE})?")
_T_HM = _re(rf"({_N})\s+({_alt(_MM)}){_E}(?:\s*{_BAJE}|(?!\s*(?:{_PEOPLE}{_E}|{_FORUS}|{_MON}|{_KELIYE}|tarikh|तारीख))){_AMPM_O}")
_T_AMPM = _re(rf"({_N}|{_B}\d{{1,2}})\s*({_AMPM})")
_T_BAJE = _re(rf"({_N}|{_B}\d{{1,2}})\s*{_BAJE}"
              rf"(?:\s*(?:ko|को|kar|कर|ke|के)?\s*({_B}\d{{1,2}}|{_alt(_MINWORDS)})\s*{_MINS}{_E}"
              rf"|\s+({_alt(_MM)}){_E}(?!\s*(?:{_PEOPLE}{_E}|{_FORUS}|{_MON}|{_KELIYE}|tarikh|तारीख)))?")
_EN_PERIOD = r"(?:morning|afternoon|evening|night)"
_HI_PERIOD = r"(?:subah|savere|dopahar|dopeher|dupahar|sham|shaam|raat|rat|सुबह|दोपहर|शाम|रात)"
_NOT_PEOPLE = rf"(?!\s*(?:{_PEOPLE}{_E}|{_COMP}{_E}|{_FORUS}|{_KELIYE}|{_MON}|tarikh|तारीख|din{_E}|days?{_E}|[/:-]\s?\d))"
_T_PERIOD = _re(rf"({_N})\s+(?:in\s+the\s+|at\s+){_EN_PERIOD}{_E}|{_B}{_HI_PERIOD}\s+(?:(?:ko|ke|mein|me|को|के|में)\s+)?({_N}){_NOT_PEOPLE}")
_T_NOON = _re(rf"(?:12\s+|twelve\s+)?{_B}(noon|midday|midnight){_E}")
_T_AT = _re(rf"{_B}(at|by|around|about|approx(?:imately)?|@)\s+({_N}){_NOT_PEOPLE}")
_T_CUE = _re(rf"{_B}(?:time|samay|waqt|समय)\s*(?:to|is|=|:|ko|को)\s+({_N}|{_B}\d{{1,2}}){_NOT_PEOPLE}")
_T_ISH = _re(rf"({_N}|{_B}\d{{1,2}})\s*-?\s*(?:ish{_E}|(?:ke|के)\s+(?:aa?s\s*-?paa?s|kari?e?b|around|आसपास|आस-?पास|करीब){_E})")
_T_RANGE = _re(rf"({_N}|{_B}\d{{1,2}})\s*(?:-|{_B}(?:or|ya|to|and|या|se|से){_E})\s*({_N})")
_PERIODS = [
    (_re(rf"{_B}(?:morning|subah|savere|breakfast|सुबह|सवेरे){_E}"), "am"),
    (_re(rf"{_B}(?:afternoon|noon|lunch|dopahar|dopeher|dupahar|दोपहर|लंच){_E}"), "noon"),
    (_re(rf"{_B}(?:evening|tonight|dinner|shaam|sham|शाम|डिनर){_E}"), "eve"),
    (_re(rf"{_B}(?:night|raat|rat|रात){_E}"), "night"),
]
_TIME_BOUND_BEFORE = _re(rf"{_B}(?<!day )(?:before|after|until|till|not\s+before|not\s+after|no\s+later\s+than|earliest|latest)\s+(?:about\s+|around\s+)?$")
_TIME_BOUND_AFTER = _re(rf"\s*(?:ke\s+baa?d|se\s+p[ae]h[ae]?le|ke\s+p[ae]h[ae]?le|tak|onwards|or\s+later|and\s+later|or\s+earlier|and\s+earlier|के\s+बाद|से\s+पहले|के\s+पहले|तक){_E}")


def _mm(tok: str) -> Optional[int]:
    mi = int(tok) if tok.isdigit() else _MINWORDS.get(tok)
    return mi if mi is not None and 0 <= mi <= 59 else None


def _clock(h: int, mi: int, t: str, span, ampm: Optional[str] = None) -> Optional[str]:
    if h > 23:
        return None
    if ampm:
        pm = ampm[0] in "pप"
        if h <= 12:
            h = h % 12 + (12 if pm else 0)
    elif 1 <= h <= 12:
        near = [(max(span[0] - m.end(), m.start() - span[1], 0), kind) for p, kind in _PERIODS for m in p.finditer(t)]
        kind = min(near)[1] if near else None
        if kind == "am":
            h %= 12
        elif kind == "night":
            h = 0 if h == 12 else (h + 12 if h >= 5 else h)
        elif kind == "eve":
            h = h if h == 12 else h + 12
        elif h <= 10:  # no period (or afternoon): nobody books a table for 7 in the morning; the summary shows it back
            h += 12
    return f"{h:02d}:{mi:02d}"


@lru_cache(maxsize=512)
def _time_hits(t: str):
    """((start, end, strong, value), ...), on text whose dates are already blanked. A value of None is a time that was not understood."""
    hits, work = [], t

    def add(m, h, mi, ampm=None, strong=True):
        nonlocal work
        if h is None:
            return
        hits.append((*m.span(), strong, _clock(h, mi, t, m.span(), ampm) if mi is not None else None))
        work = _blank(work, [m.span()])

    for m in _T_CLOCK.finditer(work):
        h = m.group(1)
        if h.startswith("0") and not m.group(3):  # 08:30 is already 24-hour
            hits.append((*m.span(), True, f"{h}:{m.group(2)}"))
            work = _blank(work, [m.span()])
        else:
            add(m, int(h), int(m.group(2)), m.group(3))
    for m in _T_DOT.finditer(work):
        add(m, int(m.group(1) or m.group(4)), int(m.group(2) or m.group(5)), m.group(3))
    for m in _T_COMPACT.finditer(work):
        h, mi = divmod(int(m.group(1)), 100)
        add(m, h if 1 <= h <= 12 else None, mi if mi < 60 else None, m.group(2))
    for m in _T_HOURS.finditer(work):
        hits.append((*m.span(), True, f"{m.group(1)}:{m.group(2)}"))
        work = _blank(work, [m.span()])
    for m in _T_PAST.finditer(work):
        mi, h = _MIN[m.group(1)], _val(m.group(3))
        if m.group(1) == "half" and m.group(2) not in ("past", "after"):
            continue
        if m.group(2) in ("past", "after"):
            add(m, h, mi, m.group(4))
        else:
            add(m, h - 1 or 12, 60 - mi, m.group(4))
    for m in _T_HALF.finditer(work):
        add(m, _val(m.group(1)), 30, m.group(2))
    for m in _T_ANDHALF.finditer(work):
        add(m, _val(m.group(1)), 30, m.group(2))
    for m in _T_SAADE.finditer(work):
        h = _val(m.group(4))
        add(m, (h - 1 or 12) if m.group(3) else h, 30 if m.group(1) else 15 if m.group(2) else 45)
    for m in _T_DEDH.finditer(work):
        hits.append((*m.span(), True, "13:30" if m.group(1) else "14:30"))
        work = _blank(work, [m.span()])
    for m in _T_HM.finditer(work):
        h = _val(m.group(1))
        digits = m.group(2).isdigit()
        if not 1 <= h <= 12 or (digits and not m.group(3) and (not m.group(1).isdigit() or re.search(r"\b(?:for|of)\s+$", work[:m.start()]))):
            continue
        add(m, h, _MM[m.group(2)], m.group(3))
    for m in _T_RANGE.finditer(work):  # "7 or 8 baje", "7-8 pm": two times, so ask
        if re.match(_nfc(rf"\s*(?:{_AMPM}|{_BAJE})"), work[m.end():]) or re.search(r"\b(?:at|around|between|about|by)\s+$", work[:m.start()]):
            tail = _re(rf"\s*(?:{_AMPM}|{_BAJE})").match(work, m.end())
            hits.append((m.start(), tail.end() if tail else m.end(), True, None))
            work = _blank(work, [(m.start(), tail.end() if tail else m.end())])
    for m in _T_AMPM.finditer(work):
        add(m, _val(m.group(1)), 0, m.group(2))
    for m in _T_BAJE.finditer(work):
        tok = m.group(2) or m.group(3)
        mi = _mm(tok) if tok else 0
        add(m, _val(m.group(1)), mi)
    for m in _T_CUE.finditer(work):
        add(m, _val(m.group(1)), 0)
    for m in _T_PERIOD.finditer(work):
        add(m, _val(m.group(1) or m.group(2)), 0)
    for m in _T_NOON.finditer(work):
        hits.append((*m.span(), True, "00:00" if m.group(1) == "midnight" else "12:00"))
        work = _blank(work, [m.span()])
    for m in _T_ISH.finditer(work):
        add(m, _val(m.group(1)), 0, strong=False)
    for m in _T_AT.finditer(work):
        if m.group(1) not in ("at", "by", "@") and not re.sub(r"[\W_]+|maybe|like|say|just|probably|we|are|we're", "", work[:m.start()] + work[m.end():]):
            continue  # a bare "around 8" is a time only if a time was asked for
        add(m, _val(m.group(2)), 0, strong=False)
    for m in _T_DOT_BARE.finditer(work):
        h = int(m.group(1))
        if 1 <= h <= 23:
            add(m, h, int(m.group(2)))
    # "before 8 pm", "8 baje ke baad": a limit, not a time
    out = []
    for h in sorted(hits):
        if h[3] and (_TIME_BOUND_BEFORE.search(t[max(0, h[0] - 30):h[0]]) or _TIME_BOUND_AFTER.match(t[h[1]:h[1] + 25])):
            h = (*h[:3], None)
        out.append(h)
    return tuple(out)


_ANY_DAY = date(2000, 1, 3)


@lru_cache(maxsize=512)
def _no_dates(v: str) -> str:
    return _blank(v, [h[:2] for h in _date_hits(v, _ANY_DAY)])


# words that may stand next to a number in an answer to "how many / what time / which day" without changing what the number is
_FILL = frozenset(_nfc(w) for w in """
sirf bas just only maybe around about approx approximately roughly say lets let's let s the a an on at for ko ke ka ki ho hi to so then ok okay please pls plz ji jee
sure make it instead is be will we are i our number of total kul hum ham humein hume mujhe works work fine good theek thik chalega perfect karna karni karo kar dena wala wali wale dijiye
dijiyega rakho rakh chahiye chaiye hain hai honge hoga hongi mein me main date tarikh tareekh day dinner lunch breakfast evening night morning afternoon tonight
shaam raat subah dopahar log people persons person guests ppl
बस सिर्फ सिर्फ़ केवल लगभग करीब तकरीबन को के का की ही तो जी कृपया प्लीज़ प्लीज कर करो दीजिए दीजिये रखो चाहिए हैं है होंगे हम हमलोग कुल ठीक चलेगा तारीख शाम रात सुबह दोपहर
लोग डिनर लंच में मैं वाला वाली वाले
""".split())
_WORD = re.compile(rf"[\w{_D}']+")
_LEFT_NUM = re.compile(r"[-/:.]\s?$|\d\s?$")
_RIGHT_NUM = re.compile(r"\s?[-/:.]\d|\s?[-/:]\s?\d")


def _lone(v: str):
    """(value, span) of the only number in a reply that is nothing but that number and filler words ("maybe 6", "9 works"), else None.
    "ek sawal hai", "do baar", "2nd floor" and "option 2" have words that are not filler, so they are not an answer."""
    found = list(_N_RE.finditer(v))
    if len(found) != 1:
        return None
    m = found[0]
    if _LEFT_NUM.search(v[max(0, m.start() - 2):m.start()]) or _RIGHT_NUM.match(v, m.end()):
        return None
    if any(w not in _FILL for w in _WORD.findall(v[:m.start()] + " " + v[m.end():])):
        return None
    return _val(m.group(0)), m.span()


_N_RE = re.compile(_N)


def _lone_number(v: str) -> Optional[int]:
    got = _lone(v)
    return got[0] if got else None


def _last_slot(head: str, raw: str):
    """What the sentence was saying before a correction like "no wait 4" (`head` has its dates blanked, `raw` is the same text):
    ("time", span, am/pm), ("party", None, None), ("both", None, None) when it named a time and a party, or None."""
    all_times = _time_hits(head)
    times = [h for h in all_times if h[3]]
    people = _party_hits(_blank(head, [h[:2] for h in all_times]))
    best_t = max(times, key=lambda h: h[1], default=None)
    if best_t and people:
        return "both", None, None
    if best_t:
        src = raw[best_t[0]:best_t[1]]
        return "time", best_t[:2], "p" if re.search(_nfc(r"p\s?\.?\s?m|पीएम"), src) else "a" if re.search(_nfc(r"a\s?\.?\s?m|एएम"), src) else None
    return ("party", None, None) if people else None


_UNDECIDED = object()


def _bare_correction(w: str, raw: str, cut: int, start: int, kind: str):
    """A correction that is only a number ("for 3, no wait 4", "8 pm, actually 9") belongs to the slot named just before it.
    `w` is the message with its dates blanked, `raw` the same text; the correction is w[start:], the text before it w[:cut].
    Returns that number (as the party, or as (hour, span, am/pm) for a time), None when the sentence cannot say which slot or
    what the number means (so the agent asks), or _UNDECIDED when the correction has no stray number and the earlier text stands."""
    tail = w[start:]
    other = _blank(tail, [h[:2] for h in _time_hits(tail)]) if kind == "party" else _blank(tail, [(h[0], h[2]) for h in _party_hits(tail) if h[1]])
    if not _N_RE.search(other):
        return _UNDECIDED
    last = _last_slot(w[:cut], raw[:cut])
    if last is None or (last[0] != kind and last[0] != "both"):
        return _UNDECIDED  # the number is about the other slot or about nothing we track
    got = _lone(other) if last[0] == kind else None
    return (got[0], last[1], last[2]) if got else None


def extract_time(text: str, asking_time: bool = False) -> Optional[str]:
    t = _prep(text)
    w = _no_dates(t)
    for cut, start in _cuts(t):
        hits = _time_hits(w[start:])
        if hits:
            strong = [h for h in hits if h[2]] or hits
            if len({h[3] for h in strong}) > 1:
                return None  # "7 baje ya 8 baje", "8 pm or 9 pm": two times, so ask
            return max(strong, key=lambda h: h[0])[3]
        if cut is not None and (fix := _bare_correction(w, t, cut, start, "time")) is not _UNDECIDED:
            return fix and _clock(fix[0], 0, w[:cut], fix[1], fix[2])  # "... 8 pm, actually 9": the bare number belongs to the time said before it
    if asking_time:
        for _, start in _cuts(t):
            v = w[start:]
            if re.search(_nfc(rf"{_N}\s*(?:{_PEOPLE}{_E}|{_FORUS})"), v) or any(h[1] for h in _party_hits(v)):
                continue  # "for 4", "4 people": that is the party
            if m := re.fullmatch(r"\s*(\d{1,2})(\d\d)\s*[.!]?\s*", v) or re.fullmatch(r"\s*(\d{1,2})\.(\d\d)\s*[.!]?\s*", v):  # "830", "1930", "8.30"
                h, mi = int(m.group(1)), int(m.group(2))
                return _clock(h, mi, v, m.span(1)) if 1 <= h <= 23 and mi < 60 and mi % 5 == 0 else None
            if got := _lone(v):
                return _clock(got[0], 0, v, got[1])
    return None


# ---- people ----
_SINGLE = (r"(?:wife|husband|hubby|spouse|partner|girlfriend|boyfriend|gf|bf|fiancee?|mom|mum|mother|dad|father|friend|son|daughter|brother|sister|boss|"
           r"colleague|kid|child|baby|cousin|date|patni|pati|biwi|dost|bhai|behen|behan|beti|beta|mummy|papa|"
           r"पत्नी|पति|बीवी|वाइफ|दोस्त|भाई|बहन|बेटी|बेटा|मम्मी|पापा)")
_SELF = r"(?:me|myself|i|main|mai|मैं|मै)"
_MY = r"(?:my|mere|mera|meri|apne|apni|our|hamare|hamari|humare|the|a|ek|मेरे|मेरा|मेरी|हमारे|हमारी|एक)"
_AND = r"(?:and|aur|&|plus|\+|with|और|एंड)"
_COMP_ADULT = rf"(?!{_KIDS}{_E}){_COMP}"
_P_ITEM = _re(
    rf"(?P<self>{_B}(?:me|myself|i){_E})|(?P<shi>{_B}(?:main|mai|मैं|मै){_E})"
    rf"|(?P<hum>{_B}(?:hum|ham|हम)\s+(?P<hn>{_N})(?:\s+(?:hain|hai|haan|the|honge|हैं|है|थे|होंगे|{_PEOPLE}))?{_E})"
    rf"|(?P<couples>{_B}(?P<cn>{_N})\s+couples{_E})"
    rf"|(?P<comp>{_B}(?:(?:{_MY})\s+){{0,2}}(?P<n>{_N})\s+(?P<c>{_COMP}){_E})"
    rf"|(?P<rev>{_B}(?P<rc>(?:{_KIDS}|adults?|बड़े|एडल्ट|एडल्ट्स))\s+(?P<rn>{_N}){_E})"
    rf"|(?P<single>{_B}(?:{_MY})\s+(?:(?:{_MY})\s+)?(?:(?P<one>{_SINGLE})|parents){_E})"
    rf"|(?P<people>(?P<pn>{_N})\s+{_PEOPLE}{_E})")
_JOIN = _re(rf"\s*(?:,\s*)?(?:{_AND}\s+)?")
_P_OPEN = _re(rf"\s*(?:,\s*)?{_AND}\s+(?:{_MY}\s+){{0,3}}[a-z{_D}]+")  # "... and my friends": how many is unknown
_P_RANGE = _re(rf"{_N}\s*(?:-|{_B}(?:or|to|ya|या|se|से){_E})\s*{_N}(?:\s*{_PEOPLE})?|{_N}\s+{_PEOPLE}\s+(?:or|ya|या)\s+{_N}{_E}")
_HWORD = _alt([w for w, v in _CARD.items() if v <= 20 and w not in _UNITS + ["ten", "ek", "एक", "eleven", "twelve", "thirteen", "fourteen", "fifteen", "sixteen",
                                                                          "seventeen", "eighteen", "nineteen", "twenty"]])
_P_PAIR = _re(rf"{_B}(?:{_HWORD})\s+(?:{_HWORD})\s+{_PEOPLE}{_E}")  # "teen chaar log" = three or four
_P_PLUS = _re(rf"{_B}{_SELF}\s*(?:plus|\+)\s*({_N})(?!\s*(?:{_PEOPLE}|{_COMP})){_E}")  # "me plus one"
_P_WITHME = _re(rf"{_B}(?:with\s+me|mere\s+(?:saath|sath)|मेरे\s+साथ)\s+({_N})(?:\s+(?:aur|और)\s+)?(?:\s*(?:{_PEOPLE}|{_COMP}|more|others?)(?:{_E}))?")
_P_FIXED = [
    (_re(rf"{_B}(?:just|only)\s+(?:me|myself|one)(?:\s+{_PEOPLE})?{_E}|{_B}(?:by\s+myself|solo|akel[aei]|अकेल[ाेी]|sirf\s+main|सिर्फ\s+मैं){_E}"), 1),
    (_re(rf"{_B}(?:hum|ham|हम)\s+(?:dono|donon|दोनों|दोनो){_E}|{_B}(?:dono|donon|दोनों|दोनो)\s+(?:{_PEOPLE}|{_KELIYE}|के)|{_B}both\s+of\s+us{_E}|{_B}couple\s+of\s+us{_E}|"
         rf"{_B}(?:for\s+a|we\s+are\s+a|we're\s+a|hum|ham)\s+couple{_E}(?!\s+of)|{_B}couple\s+{_KELIYE}"), 2),
    (_re(rf"{_B}half\s+a\s+dozen{_E}"), 6),
    (_re(rf"{_B}(?:a|one|ek|एक)\s+(?:dozen|darjan|दर्जन){_E}"), 12),
]
_P_COUPLES = _re(rf"{_B}({_N})\s+couples{_E}")
_P_KIDS = _re(rf"{_B}({_N})\s*-?\s*{_KIDS}{_E}")  # children alone are not the whole party
_P_WITH = _re(rf"{_B}with\s+(?:my\s+)?({_N})\s+(?:friends|colleagues|others|cousins|mates){_E}|({_N})\s+(?:dost|doston|दोस्त|दोस्तों)\s+(?:ke|के)\s+(?:saath|sath|साथ)")
_P_AFTER = rf"(?!\s*(?:days?|nights?|weeks?|din|दिन|hours?|th{_E}|{_MON}(?!\s+(?:i|we|be|you|have){_E})|{_AMPM}|{_BAJE}|[/:]\s?\d|%))"
_P_PATS = [_re(p) for p in (
    rf"({_N})\s*-?\s*(?:{_PEOPLE}|{_COMP_ADULT}|{_FORUS}){_E}",
    rf"({_B}\d{{1,2}})(?:{_PEOPLE}){_E}",
    rf"{_B}for\s+(?:about\s+|around\s+|the\s+|us\s+)?({_N}){_P_AFTER}",
    rf"{_B}(?:party|group|family|table|total|gang|bunch)\s+(?:of|for)\s+(?:about\s+|around\s+)?({_N}){_P_AFTER}",
    rf"{_B}(?:party|group)\s+size\s*(?:to|is|=|:)?\s*({_N}){_P_AFTER}",
    rf"{_B}(?:total|kul|कुल|टोटल)\s+({_N}){_P_AFTER}",
    rf"{_B}(?:hum|ham|हम)\s+(?:(?:log|लोग|total|sab|सब|kul|कुल|ab|abhi|bas|sirf|अब|अभी|बस|सिर्फ)\s+)*({_N}){_P_AFTER}",
    rf"{_B}(?:we\s+are|we're|we'll\s+be|we\s+will\s+be|we'd\s+be|we\s+would\s+be|we(?:'re|\s+are)\s+(?:going\s+to|gonna)\s+be|we\s+(?:going\s+to|gonna)\s+be|"
    rf"there\s+are|there're|there'll\s+be|there\s+will\s+be|there\s+would\s+be|there(?:'s|\s+is)\s+going\s+to\s+be|there\s+are\s+going\s+to\s+be)\s+"
    rf"(?:about\s+|around\s+|just\s+|only\s+|total\s+)*({_N}){_P_AFTER}",
    rf"{_B}(?:number\s+of\s+)?(?:guests|people|log|लोग)\s*(?::|=|to|are|is|hain|honge|हैं|होंगे)?\s*({_N}){_P_AFTER}(?!\s*{_PEOPLE})",
)]
_P_KELIYE = _re(rf"({_N})\s+{_KELIYE}")


def _item_value(m) -> int:
    kind = next(k for k in ("self", "shi", "hum", "couples", "comp", "rev", "single", "people") if m.group(k) is not None)
    if kind in ("self", "shi"):
        return 1
    if kind == "single":
        return 1 if m.group("one") else 2
    key = {"hum": "hn", "couples": "cn", "comp": "n", "rev": "rn", "people": "pn"}[kind]
    n = _val(m.group(key))
    return n * 2 if kind == "couples" else n


def _stated_total(cur, gaps):
    """"2 people, me and my sister": a total ("2 people") set off by a comma from a list of who is coming. When the list adds up
    to the total, the total is the party (counting both would make 4). When it does not ("3 people, me and my wife") the
    sentence does not say, so the answer is None and the agent asks. Returns (True, total or None) when this is that shape."""
    totals = [i for i, it in enumerate(cur) if it[4] == "people"]
    if len(totals) != 1 or len(cur) < 2:
        return False, None
    k = totals[0]
    near = [gaps[j] for j in (k - 1, k) if 0 <= j < len(gaps)]
    if not all(re.search(r",", g) and not re.search(_nfc(rf"{_B}{_AND}{_E}|&|\+"), g) for g in near):
        return False, None  # joined by "and" ("2 people and 2 kids"): the parts add up
    listed = sum(it[3] for j, it in enumerate(cur) if j != k)
    return True, cur[k][3] if listed == cur[k][3] else None


def _party_sums(work: str):
    """[(start, end, total or None)] for lists such as "me and my wife and two kids" or "4 adults 2 kids"."""
    # "main" is also "in" (typed for "mein"), so it and "N people" items are only added up across an explicit "and"
    items = [(m.start(), m.end(), "people" if m.group("people") or m.group("hum") or m.group("shi") else "other", _item_value(m),
              next(k for k in ("self", "shi", "hum", "couples", "comp", "rev", "single", "people") if m.group(k) is not None))
             for m in _P_ITEM.finditer(work)]
    groups, cur, gaps = [], [], []
    for it in items + [None]:
        if it and cur:
            gap = work[cur[-1][1]:it[0]]
            if _JOIN.fullmatch(gap) and (gap.strip() or (cur[-1][2] != "people" and it[2] != "people")):
                gaps.append(gap)
                cur.append(it)
                continue
        if len(cur) > 1 and any(re.search(_nfc(rf"{_B}{_AND}{_E}|&|\+"), g) for g in gaps) or len(cur) > 1 and all(not g.strip() for g in gaps):
            stated, total = _stated_total(cur, gaps)
            groups.append((cur[0][0], cur[-1][1], total if stated else sum(i[3] for i in cur)))
        cur, gaps = ([it] if it else []), []
    out = []
    for a, b, total in groups:
        tail = _P_OPEN.match(work, b)
        out.append((a, b, None if tail and not _re(r"\s*,").match(work, b) else total))
    return out


_TOTAL_GAP = _re(rf"(?:[\s,:;\-–—]|{_B}(?:hain|hai|honge|hongi|hoga|are|is|will\s+be|हैं|है|होंगे){_E})*")  # dates and times are blanked to commas, so they may sit in between


def _total_gap(gap: str) -> bool:
    return bool(re.search(r"[,:;\-–—]", gap)) and bool(_TOTAL_GAP.fullmatch(gap))


@lru_cache(maxsize=512)
def _party_hits(t: str):
    """((start, value or None, end), ...), on text whose dates and times are already blanked."""
    hits, work = [], t
    lists, totals = [], []

    def add(m, n, bucket=None):
        nonlocal work
        hits.append((m.start(), n, m.end()))
        if bucket is not None:
            bucket.append(hits[-1])
        work = _blank(work, [m.span()])

    for p in (_P_RANGE, _P_PAIR):
        for m in p.finditer(work):
            add(m, None)
    for m in _P_PLUS.finditer(work):
        add(m, _val(m.group(1)) + 1)
    for m in _P_WITHME.finditer(work):
        add(m, _val(m.group(1)) + 1)
    for a, b, total in _party_sums(work):
        hits.append((a, total, b))
        lists.append(hits[-1])
        work = _blank(work, [(a, b)])
    for m in _P_COUPLES.finditer(work):
        add(m, _val(m.group(1)) * 2)
    for m in _P_KIDS.finditer(work):
        add(m, None)
    for m in _P_WITH.finditer(work):
        add(m, _val(m.group(1) or m.group(2)) + 1)
    for p, n in _P_FIXED:
        for m in p.finditer(work):
            add(m, n)
    for p in _P_PATS:
        for m in p.finditer(work):
            add(m, _val(m.group(1)), totals)
    for m in _P_KELIYE.finditer(work):
        if _val(m.group(1)) <= 12:
            add(m, _val(m.group(1)), totals)
    # "3 log hain, main aur meri wife", "for 4, me and my wife": a stated total set off by a comma from a list of who is coming.
    # One party, not two: the total stands when the list adds up to it (or does not say how many), otherwise the sentence
    # contradicts itself and the answer is nothing, so the agent asks.
    for lst in lists:
        for tot in totals:
            first, second = (tot, lst) if tot[0] < lst[0] else (lst, tot)
            if tot in hits and lst in hits and _total_gap(t[first[2]:second[0]]):
                value = tot[1] if lst[1] is None or lst[1] == tot[1] else None
                hits = [h for h in hits if h is not tot and h is not lst] + [(first[0], value, second[2])]
    return tuple(hits)


def extract_party(text: str, asking_party: bool = False) -> Optional[int]:
    ok = lambda n: n if n and 1 <= n <= 20 else None  # noqa: E731
    t = _prep(text)
    dated = _no_dates(t)
    cleaned = []
    for cut, start in _cuts(t):
        v = dated[start:]
        times = [h for h in _time_hits(v) if h[2] or not (asking_party and re.match(r"around|about|approx", v[h[0]:]))]
        w = _blank(v, [h[:2] for h in times])
        cleaned.append(w)
        hits = _party_hits(w)
        if hits:
            return ok(max(hits, key=lambda h: h[0])[1])
        if cut is not None and (fix := _bare_correction(dated, t, cut, start, "party")) is not _UNDECIDED:
            return fix and ok(fix[0])  # "for 3, no wait 4": the bare number belongs to the party said before it
    if asking_party:
        for w in cleaned:
            if re.search(rf"{_B}couple{_E}(?!\s+of)", w):
                return 2
            n = _lone_number(w)
            if n:
                return ok(n)
    return None


# ---- a bare number at the summary: guests or time? ----
def bare_number(text: str) -> Optional[int]:
    """The one number that a reply consists of, whatever it could mean ("no, make it five" -> 5, "make it 25" -> 25), else None."""
    t = _prep(text)
    dated = _no_dates(t)
    for _, start in _cuts(t):
        if got := _lone(dated[start:]):
            return got[0]
    return None


def number_reading(text: str, on_grid):
    """What a correction made of a bare number says ("no, make it five", "make it 6", "5"), or None when it is not one.
    A number that cannot be a time on the restaurant's grid (`on_grid(hhmm)` is False) is guests; one that cannot be guests
    (above 20) is a time; one that can be both is a question for the user. Returns
      ("party", n)       guests only
      ("time", "HH:MM")  a time only
      ("ask", n, "HH:MM") both readings are possible: ask which
      ("range", n)       a number that is neither (25, 99): not a head count we can book, not a time
    A sentence that names people ("make it five people") or a time ("5 pm") is read by extract_party / extract_time as always."""
    n = bare_number(text)
    # "asking" mode, which takes a bare number as the answer, only when the reply is a bare number: "give me a couple minutes" is not 2
    party, clock = (extract_party(text, True), extract_time(text, True)) if n is not None else (extract_party(text), extract_time(text))
    if clock is not None and not on_grid(clock):
        clock = None
    if party is not None and clock is not None:
        return "ask", party, clock
    if party is not None:
        return "party", party
    if clock is not None:
        return "time", clock
    return ("range", n) if n is not None else None


_KIND_PARTY = frozenset(_nfc(w) for w in """guest guests people person persons pax log logon lok mehmaan mehmano bande aadmi diners members
head heads गेस्ट गेस्ट्स लोग लोगों मेहमान मेहमानों आदमी बंदे व्यक्ति""".split())
_KIND_TIME = frozenset(_nfc(w) for w in """time timing samay waqt baje bajey pm am clock oclock hour hours टाइम समय वक्त बजे घंटे""".split())
_FIRST = frozenset(_nfc(w) for w in "first 1st former pehla pehli pehle pahla pahli पहला पहली पहले".split())
_SECOND = frozenset(_nfc(w) for w in "second 2nd latter doosra doosri dusra dusri दूसरा दूसरी".split())


def number_kind(text: str) -> Optional[str]:
    """The answer to "5 guests or 5:00 pm?": "party" ("guests", "people", "the first one"), "time" ("the time", "pm", "the second") or None."""
    words = set(_WORD.findall(_nfc((text or "")[:200]).lower()))
    party, clock = bool(words & _KIND_PARTY), bool(words & _KIND_TIME)
    first, second = bool(words & _FIRST), bool(words & _SECOND)
    if (party or first) and not (clock or second):
        return "party"
    if (clock or second) and not (party or first):
        return "time"
    return None
