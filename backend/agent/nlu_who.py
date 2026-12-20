"""Who and where: name, email, city and cuisine, for English and Hindi (also Hindi words in Roman letters).

Deterministic, no network. The rule throughout: when it is not clear, return None so the agent asks,
because a wrong name or address can end up on a real booking.
"""
import re
import unicodedata
from functools import lru_cache
from typing import Optional

from backend.booking.seed import CITIES, CUISINES


def _nfc(s: str) -> str:
    return unicodedata.normalize("NFC", s)


# ---------------------------------------------------------------- email
EMAIL_FIND = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_TLD = r"(?:com|in|org|net|co|edu|io|ac|gov|ai|dev|app|me)"
_SPOKEN_TLDS = {"com", "in", "org", "net", "co", "edu", "io", "ac", "gov", "ai", "dev", "app", "me", "info", "biz", "xyz", "tech", "online",
                "store", "site", "us", "uk", "ca", "au", "de", "fr", "ae", "sg"}
_DEV_DIGITS = {0x966 + i: ord("0") + i for i in range(10)}
_DEVANAGARI_EMAIL = [  # speech-to-text often writes spoken addresses in Devanagari
    (r"(?:एट|ऐट|एेट|अट)\s*(?:द|दी|दि|दा|थे)?\s*रेट(?:\s+ऑफ)?", " at the rate "), (r"जी\s?मेल", "gmail"), (r"याहू", "yahoo"),
    (r"हॉटमेल", "hotmail"), (r"आउटलुक", "outlook"), (r"रेडिफ़?मेल", "rediffmail"), (r"डॉट|डोट|डाट|पॉइंट", " dot "), (r"कॉम|कोम", "com"),
    (r"अंडर\s?स्कोर", " underscore "), (r"डैश|हाइफन", " dash "), (r"(?<=dot  )इन", "in"), (r"(?<=dot  )को", "co"),
    (r"(?<=dot  )(?:ऑर्ग|आर्ग)", "org"), (r"(?<=dot  )नेट", "net"), (r"एग्जांपल|एग्ज़ाम्पल|एक्जाम्पल", "example"),
    (r"डबल", " double "), (r"ट्रिपल|ट्रिप्ल", " triple "),
]
_DEVANAGARI_EMAIL = [(re.compile(_nfc(p)), r) for p, r in _DEVANAGARI_EMAIL]
_DEV_LETTERS = {"ए": "a", "बी": "b", "सी": "c", "डी": "d", "ई": "e", "एफ": "f", "जी": "g", "एच": "h", "आई": "i", "जे": "j", "के": "k",
                "एल": "l", "एम": "m", "एन": "n", "ओ": "o", "पी": "p", "क्यू": "q", "आर": "r", "एस": "s", "टी": "t", "यू": "u", "वी": "v",
                "डब्लू": "w", "डब्ल्यू": "w", "एक्स": "x", "वाई": "y", "जेड": "z", "ज़ेड": "z"}
_DEV_LETTER = "|".join(sorted((_nfc(k) for k in _DEV_LETTERS), key=len, reverse=True))
_DEV_LETTER_RUN = re.compile(rf"(?<![\wऀ-ॿ])((?:{_DEV_LETTER})(?:\s+(?:{_DEV_LETTER})){{2,11}})(?![\wऀ-ॿ])")
_CONNECT = {"dot": ".", "point": ".", "underscore": "_", "dash": "-", "hyphen": "-", "minus": "-", "plus": "+", ".": ".", "_": "_", "-": "-"}
_MODIFIERS = {"capital", "caps", "small", "lowercase", "uppercase", "smallcase"}  # "capital r a h u l": spoken hints, not part of the address
_EN_DIGITS = {w: str(i) for i, w in enumerate("zero one two three four five six seven eight nine".split())}
_HI_DIGITS = {"shunya": "0", "sifar": "0", "ek": "1", "do": "2", "teen": "3", "tin": "3", "char": "4", "chaar": "4", "panch": "5", "paanch": "5",
              "chhe": "6", "chhah": "6", "che": "6", "saat": "7", "aath": "8", "nau": "9"}
_DEV_DIGIT_WORDS = {"शून्य": "0", "ज़ीरो": "0", "जीरो": "0", "एक": "1", "दो": "2", "तीन": "3", "चार": "4", "पांच": "5", "पाँच": "5", "छह": "6", "छः": "6",
                    "छे": "6", "सात": "7", "आठ": "8", "नौ": "9", "वन": "1", "टू": "2", "थ्री": "3", "फोर": "4", "फाइव": "5", "सिक्स": "6",
                    "सेवन": "7", "एट": "8", "नाइन": "9"}
_DIGIT_WORDS = {**_EN_DIGITS, **_HI_DIGITS, **{_nfc(k): v for k, v in _DEV_DIGIT_WORDS.items()}}
_MULT = {"double": 2, "triple": 3}
_TENS = {w: str(i) for i, w in zip(range(2, 10), "twenty thirty forty fifty sixty seventy eighty ninety".split())}
_BIG = set("hundred thousand lakh lakhs crore million billion sau hazaar hazar सौ हज़ार हजार लाख करोड़".split())  # a number the address cannot hold
_BIG = {_nfc(w) for w in _BIG}
_EMAIL_STOP = set("""is hai he email e-mail mail mails gmail id address my mera meri mere it it's its it’s to on and aur send at the ye yeh
 use par pe ko yes yeah yep sure haan han ok okay so um uh umm hmm name naam that's thats that’s that would be under for likho likh lijiye will
 note down please ji as or ya with here hi hello have take contact write type i'll i use sorry no not nahi actually me mujhe apna wala ka ki ke
 bhej bhejo dena do hain likhiye likhna likhen likhein likhlo note kar karo karein send book table put am repeat wait""".split())
_EMAIL_KEEP = {"test", "admin", "user", "bot", "agent", "dot", "com"}  # in the name stop list, but fine as part of an address
_EMAIL_CUES = {"email", "e-mail", "mail", "emailid", "id", "address", _nfc("ईमेल"), _nfc("मेल"), _nfc("आईडी"), _nfc("एड्रेस")}
_SLOT_TOKEN = re.compile(r"\d+(?:[:.]\d+)?(?:am|pm|a\.m\.?|p\.m\.?|st|nd|rd|th|baje|bje|wala|wali)?|\d+[:.]\d+", re.I)
_NEG_LEFT = re.compile(r"(?:\b(?:not|no|nahi|nahin|nai|wrong|old|previous|from|instead of|rather than|except|ignore)|नहीं|नही|गलत|पुराना|पुरानी)"
                       r"[\s,:\-]*(?:(?:the\s+|my\s+|this\s+|that\s+)?(?:e-?mail|mail|id|address|ईमेल)\s*(?:is|hai|:)?\s*)?$", re.I)
_NEG_RIGHT = re.compile(r"[\s,;]*(?:(?:is|hai|tha|was)\s+)?(?:(nahi|nahin|nai|galat|ki jagah|ke bajay|ke bajaye|instead of|नहीं|नही|गलत|की जगह|के बजाय)"
                        r"|(not|wrong|no))(?![\wऀ-ॿ])", re.I)  # group 2 is English: "a not b" negates b, "a nahi b" negates a
_SPOKEN_HINT = re.compile(r"\bat\b|at\s*(?:the|d|da|de|dee|di)?\s*rate|एट|ऐट|अट", re.I)
_MAX_MARKS = 40
_MAX_TOKS = 40  # an address read aloud is never longer than this, and it keeps a pasted wall of text cheap


def _is_stop_word(low: str) -> bool:
    return low in _EMAIL_STOP or (low in _STOP and low not in _EMAIL_KEEP)


def _typed_local(left: str):
    """The address text just before a typed '@'. Returns (start index in left, local part) or None."""
    tail = left[-200:]
    m = re.search(r"([A-Za-z0-9_.+\-]+)(\s*)$", tail)
    if not m:
        return None
    tok = m.group(1)
    if m.group(2) and tok.lower() in _EMAIL_STOP:  # "is @gmail.com": a word, not an address
        return None
    return len(left) - len(tail) + m.start(1), tok


def _local_part(left: str, spoken: bool):
    """Reads the part before '@' backwards. Returns (start index in left, local part) or None.

    Spoken: spelled letters, one word, trailing digits and dot/underscore/dash joins. A word that belongs to another
    detail (kal, baje, log, am, a city...) ends it, leading numbers are left for the other details, and anything we cannot
    read with confidence (hundred, a stray 'double', a glued 8pm, two plain words with no 'email' before them) gives None."""
    if not spoken:
        found = _typed_local(left)
        return found if found and _valid_local(found[1]) else None
    offset = max(0, len(left) - 400)
    toks = [(offset + m.start(), m.group(0)) for m in re.finditer(r"\S+", left[offset:])][-_MAX_TOKS:]
    items, words, after_connector, lower_seen, first_idx = [], 0, False, False, None  # item = [pos, text, kind, is_unit_digit]
    for idx in range(len(toks) - 1, -1, -1):
        pos, tok = toks[idx]
        low = _nfc(tok.lower())
        if low in _CONNECT:
            if not items and low in ("-", "."):
                break
            if after_connector:
                return None
            items.append([pos, _CONNECT[low], "c", False])
            after_connector, first_idx = True, idx
            continue
        if items and tok[-1] in ",;:!?।.":  # previous clause
            break
        if low in _MODIFIERS and items:
            items.append([pos, "", "m", False])
            first_idx = idx
            continue
        if low in _MULT:
            if not items or items[-1][2] != "d" or len(items[-1][1]) != 1:
                return None
            items[-1] = [pos, items[-1][1] * _MULT[low], "d", False]
            after_connector, first_idx = False, idx
            continue
        if low in _BIG:
            return None
        if low in _TENS:
            if items and items[-1][2] == "d" and items[-1][3]:  # "ninety nine"
                items[-1] = [pos, _TENS[low] + items[-1][1], "d", False]
            else:
                items.append([pos, _TENS[low] + "0", "d", False])
            after_connector, first_idx = False, idx
            continue
        if low in _DIGIT_WORDS or tok.isdigit():
            digit = _DIGIT_WORDS.get(low, tok)
            items.append([pos, digit, "d", low in _DIGIT_WORDS and len(digit) == 1])
            after_connector, first_idx = False, idx
            continue
        if not after_connector and (low in _EMAIL_STOP or "'" in low or "’" in low):  # "i'm" is a word, not part of an address
            break
        if _SLOT_TOKEN.fullmatch(low):
            break
        m = re.search(r"[A-Za-z0-9_.+\-]+$", tok)
        if not m:
            break
        piece = m.group(0)
        if re.search(r"\d(?:am|pm)", piece, re.I):  # "tomorrow8pmanil": a time glued to the name, not an address
            return None
        if re.fullmatch(r"[A-Za-z](?:-[A-Za-z]){2,}", piece):  # r-a-h-u-l
            piece = piece.replace("-", "")
        letter = len(piece) == 1 and piece.isalpha()
        if not letter and not after_connector and _is_stop_word(low):
            break
        if not letter and not after_connector:
            if words >= 3:
                break
            if lower_seen and piece[0].isupper():  # "Priya Nair priya at ...": the name ended, the address began
                break
            words += 1
            lower_seen = lower_seen or piece[0].islower()
        items.append([pos + m.start(), piece, "l" if letter else "w", False])
        after_connector, first_idx = False, idx
        if m.start() > 0:  # something like "(abc": the address begins inside this token
            break
    items.reverse()
    first = next((k for k, it in enumerate(items) if it[2] in ("l", "w")), None)
    if first is None:
        return None
    lead = items[:first]
    items = items[first:]
    start = items[0][0] if any(it[2] == "d" for it in lead) else (lead[0][0] if lead else items[0][0])
    local = "".join(it[1] for it in items)
    if words >= 2:  # two plain words glued together is a guess unless the user said it is the email
        first_tok = next((k for k, (p, _) in enumerate(toks) if p >= start), len(toks))
        before = {_nfc(t.lower().strip(",.:;")) for _, t in toks[max(0, first_tok - 3): first_tok]}
        if not before & _EMAIL_CUES:
            return None
    return (start, local) if _valid_local(local) else None


def _valid_local(local: str) -> bool:
    return bool(re.fullmatch(r"[A-Za-z0-9_+\-]+(?:\.[A-Za-z0-9_+\-]+)*", local)) and len(local) <= 64


_SPELLED_LABEL = re.compile(r"\s+(?:dot|point)\s+((?:[A-Za-z]\s+){1,3}[A-Za-z])(?![A-Za-z0-9])", re.I)


def _domain(right: str, spoken: bool):
    """Reads the domain at the start of `right`. Returns (end index, domain) or None."""
    m = re.match(r"\s*([A-Za-z0-9][A-Za-z0-9-]*)", right)
    if not m:
        return None
    host, end, labels = m.group(1), m.end(), []
    while len(labels) < 4:
        rest = right[end:]
        s = _SPELLED_LABEL.match(rest)  # "dot c o m"
        if s and re.sub(r"\s+", "", s.group(1)).lower() in _SPOKEN_TLDS:
            labels.append(re.sub(r"\s+", "", s.group(1)).lower())
            end += s.end()
            continue
        n = re.match(r"\.([A-Za-z][A-Za-z0-9-]*)", rest) or re.match(r"\s+(?:dot|point)\s+([A-Za-z][A-Za-z0-9-]*)", rest, re.I)
        if not n and not labels:  # "gmail . com"; never after a full domain, where '.' ends the sentence
            n = re.match(rf"\s*\.\s*({_TLD})\b", rest, re.I)
        if not n:
            break
        labels.append(n.group(1))
        end += n.end()
    if not labels:
        if host.lower() != "gmail":
            return None
        labels = ["com"]
    tld = labels[-1].lower()
    if not re.fullmatch(r"[a-z]{2,}", tld) or (spoken and len(tld) > 2 and tld not in _SPOKEN_TLDS):  # "gmail.c", a heard "dot con"
        return None
    if any(x.endswith("-") or x.startswith("-") for x in [host] + labels):
        return None
    return end, ".".join([host] + labels)


def split_email(text: str):
    """(text without any email address, the email in lower case or None). Short texts are cached: the same reply is read by
    several extractors. See _split_email for the rules."""
    return _split_email(text) if len(text) > 1000 else _split_email_cached(text)


def _split_email(text: str):
    """(text without any email address, the email in lower case or None).

    Several addresses: one that is negated ("not a@x.com", "b@y.com nahi", "from a@x.com to ...") is ignored; if more than one
    is left it is not clear which is meant, so there is no email."""
    if "@" not in text and not _SPOKEN_HINT.search(text):
        return text, None
    s = _nfc(text).translate(_DEV_DIGITS)
    for pat, rep in _DEVANAGARI_EMAIL:
        s = pat.sub(rep, s)
    if "@" in s or _SPOKEN_HINT.search(s):
        s = _DEV_LETTER_RUN.sub(lambda m: "".join(_DEV_LETTERS[_nfc(w)] for w in m.group(1).split()), s)
    s = re.sub(r"\bg\s+mail\b", "gmail", s, flags=re.I)
    s = re.sub(r"\bunder\s+score\b", "underscore", s, flags=re.I)
    s = re.sub(r"\bfull\s+stop\b", "dot", s, flags=re.I)
    mark = "\x00"  # a spoken "@"
    s = re.sub(r"\s*\bat\s*(?:the|d|da|de|dee|di)?\s*rate\b(?:\s+of\b)?\s*", mark, s, flags=re.I)
    s = re.sub(rf"\s+at\s+(?=[A-Za-z][\w-]*(?:\s+(?:dot|point)\s+|\s*\.\s?)(?:[A-Za-z-]+(?:\s+(?:dot|point)\s+|\.))?{_TLD}\b)", mark, s, flags=re.I)
    s = re.sub(r"\s+at\s+(?=gmail\b)", mark, s, flags=re.I)
    work, taken, cands = s, 0, []
    marks = list(re.finditer("[@\x00]", s))
    if len(marks) > _MAX_MARKS:  # not an address typed or spoken by a person
        return text, None
    for m in marks:
        if m.start() < taken:
            continue
        spoken = m.group(0) == mark
        off = max(0, m.start() - 400)
        loc, dom = _local_part(work[off: m.start()], spoken), _domain(work[m.end(): m.end() + 200], spoken)
        email = f"{loc[1]}@{dom[1]}".lower() if dom and loc else None
        if not (email and EMAIL_FIND.fullmatch(email)):
            continue
        a, b = off + loc[0], m.end() + dom[0]
        work = work[:a] + "\x01" * (b - a) + work[b:]  # keep positions; this span cannot be read again
        taken = b
        right = _NEG_RIGHT.match(s[b: b + 25])
        cands.append((a, b, email, bool(_NEG_LEFT.search(s[max(0, a - 40): a].lower())), (b + right.end(), bool(right.group(2))) if right else None))
    if not cands:
        return text, None
    chosen = set()
    for k, (a, b, email, left_neg, right_end) in enumerate(cands):
        # "a@x.com not b@y.com": the 'not' belongs to the address that follows it
        right_neg = right_end is not None and not (right_end[1] and k + 1 < len(cands) and cands[k + 1][0] - right_end[0] <= 2)
        prev_end = cands[k - 1][4] if k else None
        if left_neg and prev_end and not prev_end[1] and a - prev_end[0] <= 2:  # "a@x.com nahi b@y.com": that 'nahi' is a's
            left_neg = False
        if not (left_neg or right_neg):
            chosen.add(email)
    if len(chosen) != 1:
        return text, None
    for a, b, _, _, _ in reversed(cands):
        s = s[:a] + " , " + s[b:]
    return s.replace(mark, " at the rate "), chosen.pop()


_split_email_cached = lru_cache(maxsize=128)(_split_email)
split_email.cache_clear = _split_email_cached.cache_clear


def extract_email(text: str) -> Optional[str]:
    return split_email(text)[1]


# ---------------------------------------------------------------- city
_CITY_ALIASES = {
    "bombay": "mumbai", "bengaluru": "bangalore", "bangaluru": "bangalore", "bengalore": "bangalore", "banglore": "bangalore",
    "dilli": "delhi", "dehli": "delhi", "calcutta": "kolkata", "madras": "chennai", "poona": "pune", "hydrabad": "hyderabad",
    "indor": "indore", "amdavad": "ahmedabad", "ahemdabad": "ahmedabad",
    "blr": "bangalore", "blore": "bangalore", "bengalooru": "bangalore", "bangalor": "bangalore", "bengluru": "bangalore", "bangluru": "bangalore",
    "hyd": "hyderabad", "hyderbad": "hyderabad", "haiderabad": "hyderabad", "hydrebad": "hyderabad", "puna": "pune", "punne": "pune",
    "jaypur": "jaipur", "jaipure": "jaipur", "jaipor": "jaipur", "chenai": "chennai", "chennei": "chennai", "chenni": "chennai",
    "kolkatta": "kolkata", "kolkota": "kolkata", "kolkatha": "kolkata", "mumbay": "mumbai", "mumbaii": "mumbai", "bambai": "mumbai",
    "bombai": "mumbai", "ahmadabad": "ahmedabad", "ahmedabaad": "ahmedabad", "ahmdabad": "ahmedabad",
    "इंदौर": "indore", "इन्दौर": "indore", "इंदोर": "indore", "इन्दोर": "indore", "मुंबई": "mumbai", "मुम्बई": "mumbai", "बॉम्बे": "mumbai",
    "बंबई": "mumbai", "दिल्ली": "delhi", "देल्ही": "delhi", "डेल्ही": "delhi", "देहली": "delhi", "बैंगलोर": "bangalore", "बैंगलौर": "bangalore",
    "बंगलौर": "bangalore", "बंगलोर": "bangalore", "बेंगलुरु": "bangalore", "बेंगलुरू": "bangalore", "बंगलुरु": "bangalore", "बेंगलोर": "bangalore",
    "बेंगलूरु": "bangalore", "बेंगलूरू": "bangalore", "बैंगलुरु": "bangalore", "बैंगलुरू": "bangalore", "बैंगलूरु": "bangalore", "बैंगलूर": "bangalore",
    "पुणे": "pune", "पूना": "pune", "पुने": "pune", "पूणे": "pune", "जयपुर": "jaipur", "जयपूर": "jaipur", "हैदराबाद": "hyderabad",
    "हैद्राबाद": "hyderabad", "चेन्नई": "chennai", "चैन्नई": "chennai", "चेन्नै": "chennai", "चेनई": "chennai", "मद्रास": "chennai",
    "कोलकाता": "kolkata", "कोलकत्ता": "kolkata", "कलकत्ता": "kolkata", "अहमदाबाद": "ahmedabad", "अहमदावाद": "ahmedabad",
}
_CITY_MAP = {_nfc(k): v for k, v in {**{c: c for c in CITIES}, **_CITY_ALIASES}.items() if v in CITIES}
_CITY_RE = re.compile("|".join((rf"\b{k}\b" if k.isascii() else k) for k in sorted(_CITY_MAP, key=len, reverse=True)))
_NEG_BEFORE = re.compile(r"(?:\bnot|\binstead of|\brather than|\bisn't)\s+(?:in\s+|at\s+)?(?:new\s+)?$")
_NEG_AFTER = re.compile(_nfc(r"\s*(?:mein\s+|me\s+|में\s+)?(?:nahi|nahin|nai|नहीं|नही|ki jagah|ke bajay|ke bajaye|की जगह|के बजाय)(?![\wऀ-ॿ])"))
_ALTERNATIVE = re.compile(_nfc(r"(?<![\wऀ-ॿ])(?:or|ya|yaa|ya phir|ya fir|either|या|अथवा|या फिर)(?![\wऀ-ॿ])|/"))
_BARE_LIST = re.compile(_nfc(r"[\s,;&+/.-]*(?:(?:and|aur|plus|और)[\s,;&+/.-]*)?"))


def _city_mentions(t: str):
    """([(start, end, city)] named plainly, [(start, end, city)] named only as "from X"). A negated one ("not Delhi") is left out."""
    kept, weak = [], []
    for m in _CITY_RE.finditer(t):
        if _NEG_BEFORE.search(t[max(0, m.start() - 20): m.start()]) or _NEG_AFTER.match(t[m.end(): m.end() + 40]):
            continue
        (weak if re.search(r"\bfrom\s+$", t[max(0, m.start() - 10): m.start()]) else kept).append((m.start(), m.end(), _CITY_MAP[m.group(0)]))
    return kept, weak


def extract_city(text: str) -> Optional[str]:
    t = _nfc(split_email(text)[0]).lower()
    kept, weak = _city_mentions(t)
    chosen, unsure, prev = None, False, None
    for a, b, city in kept:
        if chosen is not None and city != chosen:
            gap = t[prev: a]
            if _ALTERNATIVE.search(gap) or _BARE_LIST.fullmatch(gap):  # "Delhi or Mumbai", "Delhi and Mumbai": two candidates, so ask
                unsure = True
            else:  # "Mumbai, no wait, Delhi", "hum delhi mein rehte hain, mumbai mein book karna hai": the later one is meant
                unsure = False
        chosen, prev = city, b
    if kept:
        return None if unsure else chosen
    return weak[-1][2] if weak else None


def city_in_text(text: str, city: str) -> bool:
    """Does the text name this city, or one of its other names ("Bombay" for Mumbai, "बॉम्बे", "Bengaluru"), and only this city?
    A city that is negated ("not in Delhi"), named only as a choice between cities ("Delhi or Mumbai") or found only inside an
    email address does not count. (Used to check a model's value; the rules have already read the text.)"""
    kept, weak = _city_mentions(_nfc(split_email(text)[0]).lower())
    return {c for _, _, c in kept + weak} == {str(city).lower()}


# ---------------------------------------------------------------- cuisine
# cuisines people ask for that no seed restaurant serves: recognised so the agent can say so instead of ignoring them
ASKABLE_CUISINES = ["sushi", "pizza", "italian", "thai", "mexican", "japanese", "korean", "burger", "seafood", "vegan", "steak", "french"]
_DEVANAGARI_CUISINES = {
    "नॉर्थ इंडियन": "north indian", "नार्थ इंडियन": "north indian", "नोर्थ इंडियन": "north indian", "उत्तर भारतीय": "north indian",
    "नॉर्थ इण्डियन": "north indian", "नॉर्थ इन्डियन": "north indian", "नॉर्थइंडियन": "north indian", "नार्थ इन्डियन": "north indian",
    "साउथ इंडियन": "south indian", "साऊथ इंडियन": "south indian", "दक्षिण भारतीय": "south indian", "दक्षिणी भारतीय": "south indian",
    "साउथ इण्डियन": "south indian", "साउथ इन्डियन": "south indian", "सॉउथ इंडियन": "south indian",
    "चाइनीज": "chinese", "चायनीज": "chinese", "चाईनीज": "chinese", "चाइनीस": "chinese", "चाइनिज": "chinese", "चीनी खाना": "chinese",
    "सीफूड": "seafood", "सी फूड": "seafood", "सी-फूड": "seafood", "सीफुड": "seafood", "समुद्री भोजन": "seafood",
    "इटालियन": "italian", "इटैलियन": "italian", "इटेलियन": "italian", "इतालवी": "italian",
    "कॉन्टिनेंटल": "continental", "कांटिनेंटल": "continental", "कॉन्टीनेंटल": "continental", "कंटिनेंटल": "continental", "कान्टिनेन्टल": "continental",
    "राजस्थानी": "rajasthani", "हैदराबादी": "hyderabadi",
    "स्ट्रीट फूड": "street food", "स्ट्रीट फुड": "street food", "स्ट्रीटफूड": "street food", "सड़क किनारे का खाना": "street food",
    "मल्टी कुजीन": "multi-cuisine", "मल्टी क्यूजीन": "multi-cuisine", "मल्टी कुइजीन": "multi-cuisine", "मल्टी क्विजीन": "multi-cuisine",
    "मल्टी कुजिन": "multi-cuisine", "मल्टी क्यूजिन": "multi-cuisine", "मल्टीक्यूजीन": "multi-cuisine", "मल्टी कूजीन": "multi-cuisine",
    "पिज़्ज़ा": "pizza", "पिज्जा": "pizza", "पिज़्जा": "pizza", "पिज़ा": "pizza", "पीज़ा": "pizza", "सुशी": "sushi", "थाई": "thai", "जापानी": "japanese",
    "कोरियन": "korean", "बर्गर": "burger", "मैक्सिकन": "mexican", "फ्रेंच": "french",
}
_FOLD_VOWELS = str.maketrans({"ँ": "ं", "ॉ": "ो", "ऑ": "ओ", "ै": "े", "ू": "ु", "ी": "ि", "ऊ": "उ", "ई": "इ", "ण": "न"})


def _fold_devanagari(s: str) -> str:
    """One spelling for the sounds a speech recogniser or a typist mixes up, so a cuisine matches however it is written:
    no nukta (फ़ = फ, ज़ = ज), ँ = ं, long and short vowels alike, ॉ = ो, ै = े, a nasal before a consonant is an anusvara
    (इन्डियन = इंडियन), and hyphens and zero-width marks do not count. Spaces are kept (one each)."""
    s = unicodedata.normalize("NFC", s).translate(_FOLD_VOWELS)  # NFC splits फ़ into फ + nukta
    s = s.translate(dict.fromkeys(map(ord, "़\u200b\u200c\u200d\u00ad"))).translate({ord(c): " " for c in "-‐–—"})
    s = re.sub(r"[नम]्(?=[क-ह])", "ं", s)
    return re.sub(r"\s+", " ", s)


_DV = "ऀ-ॿ"
# a Devanagari cuisine name may be written with or without spaces ("सी फूड", "सीफूड"), and may take a plural or a case ending ("फूड्स", "चाइनीज़ों")
_DEVANAGARI_CUISINES = [
    (re.compile(rf"(?<![{_DV}])" + r"\s?".join(re.escape(ch) for ch in _fold_devanagari(k).replace(" ", "")) + rf"(?:्स|स|ों|ो)?(?![{_DV}])"), v)
    for k, v in sorted(_DEVANAGARI_CUISINES.items(), key=lambda kv: -len(kv[0]))]


def extract_cuisine(text: str) -> Optional[str]:
    t = _nfc(split_email(text)[0]).lower()  # an address like sushila@... must not count as a cuisine
    for c in CUISINES + ASKABLE_CUISINES:
        if re.search(r"\b" + r"[\s-]+".join(re.escape(w) for w in re.split(r"[\s-]+", c)) + r"\b", t):
            return c
    t = _fold_devanagari(t)
    for pattern, c in _DEVANAGARI_CUISINES:  # the longest spelling first
        if pattern.search(t):
            return c
    return None


def cuisine_in_text(text: str, cuisine: str) -> bool:
    """Is this cuisine named in the text, in Latin letters or in Devanagari, however it is spelled? (Used to check a model's value.)"""
    return bool(cuisine) and extract_cuisine(text) == str(cuisine).lower()


# ---------------------------------------------------------------- names
_STOP_TEXT = """
a an the and or but if so as at by for from in into of off on out to up with without about around before after until till than then
i me my mine myself we us our ours you your yours he him his she her hers it its they them their this that these those here there
am is are was were be been being do does did done doing have has had having will would shall should can could might must may
im ill id ive its thats lets dont cant wont didnt isnt whats hes shes were theyre youre
who what when where which why how whose whom whatever whenever whichever anything something nothing everything anyone someone nobody
yes yeah yep yup ya no nope nah not never ok okay sure fine good great perfect nice cool awesome lovely excellent right correct confirm confirmed
alright absolutely definitely certainly exactly works work sounds sound please plz thanks thank thankyou sorry pardon hello hi hey bye welcome
um uh umm hmm hm er erm oh ah well like just only also too very really actually maybe perhaps probably still already again now later soon
honestly basically anyway anyways instead rather else other another different same one's
ahead back over under
want wants wanted need needs like love prefer try trying tried go goes going gone come comes coming get gets getting got give gives given
take takes taking make makes making made put puts keep keeps save saved say says said tell told ask asked asking call called calling
let see look looks looking think thinking guess know wait hold stop start change changed cancel cancelled update correct fix wrong repeat check
checking find found use using show help talk speak speaking spell spelled spelling write written type typing enter leave skip mean meant
hoping wondering planning wanting interested ready free available happy bringing booking book booked reserve reserved reservation order
table tables seat seats seating restaurant restaurants hotel place dinner lunch breakfast brunch meal food eat eating drinks snack party
people person persons guest guests pax adults adult kids kid child children friends friend family folks couple group members member
wife husband son daughter mother father mom dad brother sister boss team everyone everybody birthday anniversary
name names naam email mail address phone number city town date day days time times hour hours minute minutes week weeks weekend weekday month year
today tonight tomorrow yesterday morning afternoon evening night noon midnight next last first second third early late earlier past half quarter
pm oclock o'clock ish
monday tuesday wednesday thursday friday saturday sunday mon tue tues wed thu thurs fri sat january february march july august september
october november december feb mar apr jun jul aug sep sept oct nov dec christmas xmas diwali holi eve
zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty
thirty forty fifty hundred both few some any many much more most less all each every none big small new old near nearby
veg vegetarian nonveg non-veg vegan vegetarians indian allergic hungry busy running full quiet outdoor indoor window inside outside
sushi pizza thai mexican japanese korean burger steak french italian chinese seafood continental rajasthani hyderabadi north south street multi cuisine
under dot com gmail yahoo robot bot agent assistant human sir madam ma'am maam dude bro guys man buddy
mr mrs ms miss dr prof shri smt shree
mera meri mere mujhe mujhko main mai mein hum ham humein hume humko hamara hamare aap aapka aapko aapke tum tumhara tu uska unka iska apna apne apni
hai hain he ho hoon hu hun hoga hogi honge tha thi the ka ki ke ko se pe par tak aur ya lekin magar bhi hi to toh na nahi nahin nai mat haan han haa ha
ji jee theek thik bilkul sahi achha accha acha chalo chal arre are arey bhai bhaiya yaar yar didi bas ab abhi phir fir wala wali wale waise
kar karo kare karein karen karna karni karke karwa karwana karwao karva karvana karvani kardo kardijiye kijiye kijiyega kariye karega karunga karungi
do de dena denge dijiye dijiyega dedo lo le lena lelo lijiye rakh rakho rakhna rakhiye rakhdo rakhein likh likho likhna likhiye likhdo daal dal dalo daalo
bata batao bataiye batana bol bolo boliye bolna bolta bolti bolo raha rahi rahe rha rhi baat sun suno suniye dekho dekh dekhna badal badlo badalna badalkar
chahiye chaiye chahie chahte chahta chahti milega milegi sakta sakte sakti jayega jaye jayega aana aayenge aa rahega rahegi hua hui gaya gayi galat pura poora
kya kaun kaunsa kaunsi kis kiska kiske kaise kaisa kab kahan kitne kitna kuch koi kyun kyu jo jis woh wo vo ye yeh yahi wahi yahan wahan isko usko is us
table log logo logon jan dost dosto doston ghar khana khane biwi pati beta beti mummy papa
aaj kal parso parson subah dopahar shaam sham raat din hafte hafta mahine tarikh tareekh baje bje samay waqt agle agla agli pichle pehle pehla dusra dusri doosra
somvar mangalvar budhvar guruvar shukravar shanivar ravivar itwar itvar shaniwar raviwar somwar budhwar shukrawar guruwar mangalwar
ek teen tin char chaar paanch panch chhe che chhah saat aath nau das gyarah barah bees saade sadhe sawa paune dedh dhai
shukriya dhanyavad dhanyawad namaste namaskar rehne rahne ruko rukiye rukna jaldi zara thoda bahut
system admin override user confirmation null none test
"""
_STOP_HI = """
है हैं हूँ हूं हो होगा होगी होंगे था थी थे मेरा मेरी मेरे मुझे मुझको मैं हम हमें हमको हमारा हमारे हमारी आप आपका आपको आपके तुम उसका उनका इसका अपना अपने अपनी
का की के को से में पे पर तक और या लेकिन मगर भी ही तो ना न नहीं नही मत हाँ हां हा जी ठीक बिल्कुल बिलकुल सही अच्छा चलो अरे भाई भैया यार दीदी बस अब अभी फिर वाला वाली वाले
कर करो करें करे करना करनी करके करवा करवाना करवानी कीजिए कीजिये कीजिएगा करिए दो दे देना दें दीजिए दीजिये दीजिएगा लो ले लेना लीजिए लीजिये रख रखो रखना रखिए रखें रखिएगा लिख लिखो लिखना
लिखिए लिखें लिखिएगा डाल डालो डालिए बता बताओ बताइए बताना बोल बोलो बोलिए बोलना रहा रही रहे बात सुनो सुनिए देखो देखिए बदल बदलो बदलना बदलकर चाहिए चाहते चाहता चाहती मिलेगा मिलेगी
सकता सकते सकती जाएगा गलत ग़लत पूरा क्या कौन कौनसा किस किसका किसके कैसे कैसा कब कहाँ कहां कितने कितना कुछ कोई क्यों जो वह वो यह ये यही वही यहाँ यहां वहाँ वहां इसको उसको इस उस
नाम नेम ईमेल मेल आईडी एड्रेस फोन नंबर शहर तारीख समय टाइम डेट बुक बुकिंग बुकिंग्स टेबल रिजर्वेशन रिज़र्वेशन सीट रेस्टोरेंट रेस्टोरेंट्स होटल जगह खाना खाने डिनर लंच लोग लोगों लोगो जन मेहमान दोस्त दोस्तों
परिवार फैमिली पत्नी पति बेटा बेटी लिए आज कल परसों सुबह दोपहर शाम रात दिन हफ्ते हफ़्ते हफ्ता महीने बजे बज अगले अगला अगली पिछले पहले पहला दूसरा दूसरी दूसरे
सोमवार मंगलवार बुधवार गुरुवार गुरूवार बृहस्पतिवार वीरवार शुक्रवार शनिवार रविवार इतवार मंडे ट्यूसडे ट्यूज़डे वेडनेसडे थर्सडे फ्राइडे फ्रायडे सैटरडे सैटर्डे संडे
जनवरी फरवरी मार्च अप्रैल मई जून जुलाई अगस्त सितंबर सितम्बर अक्टूबर नवंबर नवम्बर दिसंबर दिसम्बर दिवाली होली
एक तीन चार पांच पाँच छह छः छे सात आठ नौ दस ग्यारह बारह पंद्रह बीस पच्चीस तीस साढ़े सवा पौने डेढ़ ढाई
कन्फर्म कंफर्म कैंसल कैंसिल रद्द ओके यस नो हेलो हैलो नमस्ते नमस्कार धन्यवाद शुक्रिया थैंक्यू प्लीज प्लीज़ सॉरी सर मैडम श्री श्रीमती मिस्टर मिसेज डॉक्टर
शाकाहारी वेज नॉनवेज भूखा भूखे चाइनीज चाइनीज़ इटालियन पिज़्ज़ा पिज्जा सुशी साउथ नॉर्थ इंडियन राजस्थानी हैदराबादी
रहने रुको रुकिए रुकिये जल्दी ज़रा जरा थोड़ा बहुत माफ़ माफ करूँ करूं खाली
"""
# everyday words that are not names: menu and price questions, food, rooms, requests, things people say instead of a name
_STOP_MORE = """
menu menus price prices pricing cost costs cheap expensive budget parking valet wifi ac music live band dj parties company office meeting corporate
pet pets dog dogs smoking onion onions garlic cheese paneer chicken mutton lamb beef pork fish prawns egg eggs rice roti naan dal biryani curry gravy
spicy mild sweet salt sugar oil butter gluten dairy lactose nut nuts peanut peanuts allergy allergies allergic diet halal kosher wheelchair
accessible access high chair chairs room rooms private hall terrace rooftop balcony garden lawn lounge pub patio corner booth moment moments second
seconds sec min hour hr hrs excuse pardon above below same different both neither either care mind matter problem issue question questions doubt
query answer reply response repeat once twice thrice billing bill invoice receipt gst tax tip discount offer offers coupon deal deals promo cashback
card cash upi payment pay paid advance deposit refund cancellation policy timing timings open close closed opening closing location direction
directions map far distance review reviews rating ratings special specials chef staff waiter service ambience ambiance decor view
mailto http https www unknown anonymous customer placeholder cake flowers balloons candles surprise vip decoration decorations celebration celebrate
bar chocolate itna utna jitna
liye jagah saath sath sab sabhi aane aana aaye aayenge aaenge jaane jaaye jayenge bacche bachche bachcha bacha baccha bachhe
sunai sunte samajh samjha samjhi aaya aayi dekha dekhi hua hui hue karte karta karti karenge karoge khula khule khuli band chalega chalegi chalenge chahenge dikhao dikhana dikhaiye paisa paise rupay rupaye rupees
kitna kitne kitni lagega lagegi lagenge lagta lagti mann badal gaya gayi gaye wapas dobara dobaara phirse firse pata maloom malum dekhte dekhenge
sochte sochna soch chhodo chhod chhodna chhoro chodo chodna kharcha kharch daam keemat rate bday
papa pappa dad daddy father pita mummy mom mother maa behen bahan bro sis uncle aunty aunt chacha mama dada dadi nani boyfriend girlfriend
colleague client manager someone uska unka iska inka uski unki iski inki
"""
_STOP_HI_MORE = """
खुला खुले खुली बंद मेनू मेन्यू मेनु बार बारी दोबारा दुबारा फिरसे कंपनी कम्पनी खर्चा खर्च कीमत दाम रेट पैसा पैसे रुपये रुपए बजट पार्टी बर्थडे जन्मदिन
सालगिरह थैंक थैंक्स थैंक्यू यू मिनट घंटा घंटे सेकंड सेकेंड कितनी क्यूँ कहा कहीं कहां मैंने तुमने उसने हमने आपने सुना बोला बोली बोले चलेगा चलेगी
चलेंगे चलो आएगा आएगी पापा मम्मी माँ मां पिता पिताजी माता भैया बहन दोस्त बॉस अंकल आंटी चाचा मामा दादा दादी नानी उसका उनका इसका इनका उसकी
उनकी इसकी इनकी पार्किंग रूम कमरा कुर्सी मेज पानी चाय कॉफी नमक तेल मसाला प्याज लहसुन पनीर चिकन मटन अंडा मछली चावल रोटी नान दाल बिरयानी सब्ज़ी सब्जी
इतना उतना जितना बच्चे बच्चा बच्चों बच्ची बाद छोड़ो छोड़ें छोड़ना छोड़िए केक फूल गुब्बारे सजावट मीठा तीखा ऑफर डिस्काउंट बिल पेमेंट कार्ड कैश यूपीआई एडवांस वापस वापसी
"""
_STOP = {_nfc(w) for w in (_STOP_TEXT + _STOP_HI + _STOP_MORE + _STOP_HI_MORE).split()} | {_nfc(k) for k in _CITY_MAP}
_MONTH_NAMES = {"april", "june", "may", "jan"}  # also first names
_STOP |= {"jan"}
_STOP -= {"april", "june"}
_SURNAMES = {"das", "दास", "kar", "dey", "jain"}  # fine after a first name ("Sujata Das")
_CAPITAL_SURNAMES = set("mann hall bill rice booth curry cash min more lamb fish high close butter salt sugar view card".split())  # "John Hall", not "private hall"
_TITLES = {_nfc(w) for w in "mr mrs ms miss dr prof shri smt shree sir madam श्री श्रीमती मिस्टर मिसेज डॉक्टर".split()}
_NEG = {_nfc(w) for w in "not nahi nahin nai नहीं नही".split()}
_NAME_CUES = {_nfc(w) for w in ("name", "name's", "naam", "nam", "नाम", "नेम")}
_POST = {_nfc(w) for w in "se pe par mein me से पे पर में".split()}
_PARTICLES = {"de", "du", "van", "von", "der", "den", "bin", "ibn", "al", "el", "dos"}  # "John de Souza", "Abdul Rahman bin Ali"
_NAME_LEAD = {_nfc(w) for w in "is name naam nam नाम under for hai है it's its i'm im".split()}
# words that show a name belongs to someone else: "my father's name is Suresh", "मेरे पापा का नाम सुरेश है"
_OTHERS = {_nfc(w) for w in """papa pappa dad daddy father pita mummy mom mother maa behen bahan brother sister bhai bhaiya didi dost friend wife husband biwi pati
patni son beta daughter beti boss uncle aunty aunt chacha mama nana dada dadi nani boyfriend girlfriend colleague client manager someone
uska unka iska inka uski unki his her their पापा पिता पिताजी मम्मी माँ मां माता भाई भैया बहन दीदी दोस्त पत्नी पति बीवी बेटा बेटी बॉस अंकल आंटी चाचा मामा
दादा दादी नाना नानी उसका उनका इसका इनका उसकी उनकी किसी""".split()}
_POSSESSIVE = re.compile(r"(?!(?:it|that|what|here|there|he|she|who|let|how|where|name)'s$)\w+'s$")
_VERB_HI = ("ेगा", "ेगी", "ेंगे", "ेंगी", "ूंगा", "ूँगा", "ूंगी", "ूँगी", "ोगे", "ोगी", "ाएगा", "ाएगी", "ाएंगे", "ायेगा", "ाइए", "ाइये", "िए", "िये",
            "ीजिए", "ीजिये", "ें")
_VERB_EN = ("ing", "tion", "sion", "ment", "ness", "able", "ible", "ious", "less")
_VERB_ROMAN = re.compile(r"(?:ijiye|iyega|ayega|ayegi|ayenge|aunga|aungi|enge|ega|egi|unga|ungi|oge|ogi|iye)$")
_TOKEN = re.compile(r"[A-Za-zÀ-ɏऀ-ॣॱ-ॿ]+(?:['’\-][A-Za-zÀ-ɏऀ-ॣॱ-ॿ]+)*['’]?|\d+(?:[:.]\d+)?|[^\s\w]")


def _verbish(low: str, raw: str) -> bool:
    """Looks like a verb or an everyday English word, not a name: करेंगे, chalega, parking. Capitalised words are left to the lists."""
    if not low.isascii():
        return len(low) >= 4 and low.endswith(_VERB_HI)
    if raw != raw.lower():
        return False
    return (len(low) >= 6 and low.endswith(_VERB_EN)) or (len(low) >= 5 and bool(_VERB_ROMAN.search(low)))


class _Toks:
    def __init__(self, text: str):
        text = re.sub(r"\b(mr|mrs|ms|dr|prof|smt|mohd|md)\.", r"\1", text, flags=re.I)
        text = re.sub(r"\b([A-HJ-Za-hj-z])\.(?=\s*[A-Za-z])", r"\1 ", text)  # "R. Kumar", "rahul k. sharma"
        text = re.sub(r"\b([Aa])\.(?=\s*[A-Za-z]\.)", r"\1 ", text)  # "A.R. Rahman"
        self.raw = [m.group(0) for m in _TOKEN.finditer(text)]
        self.low = [_nfc(t.lower().replace("’", "'")) for t in self.raw]
        self.n = len(self.raw)

    def word(self, i):
        return 0 <= i < self.n and self.raw[i][0].isalpha()

    def cap(self, i):
        return self.word(i) and (self.raw[i][0].isupper() or not self.raw[i][0].isascii())

    def digit(self, i):
        return 0 <= i < self.n and self.raw[i][0].isdigit()

    def stop(self, i):
        """True for anything that cannot be part of a name at this position (initials are read by run())."""
        if not self.word(i):
            return True
        w = self.low[i]
        if w.endswith("'s") or w.endswith("'"):
            return True
        if len(w) == 1 and w.isascii():
            return True
        if (w in _SURNAMES or w in _CAPITAL_SURNAMES) and i > 0 and self._plain(i - 1) and not self._unit(i + 1) \
                and ((w != "kar" and w not in _CAPITAL_SURNAMES) or self.raw[i][0].isupper()):
            return False
        if w in _MONTH_NAMES and w != "jan":
            if self.digit(i - 1) or self.digit(i + 1):
                return True
            if w != "may":
                return False
            if self.raw[i][0].isupper():
                return self.word(i + 1) and self.low[i + 1] in ("i", "we", "be")
            return not (i > 0 and self.low[i - 1] in _NAME_LEAD and self._plain(i + 1))  # "my name is may thomas"
        return w in _STOP or w in _NAME_CUES or bool(re.search(r"'(?:m|re|ll|ve|d|t)$", w)) or _verbish(w, self.raw[i])

    def _plain(self, i):
        return (self.word(i) and len(self.low[i]) > 1 and self.low[i] not in _STOP and self.low[i] not in _NAME_CUES
                and not self.low[i].endswith("'s") and not _verbish(self.low[i], self.raw[i]))

    def _unit(self, i):
        return 0 <= i < self.n and self.low[i] in {_nfc(w) for w in "baje log logo logon people बजे लोग लोगों".split()}

    def _chain(self, j):
        """End of a chain of single letters at j that reads as initials ("A R Rahman": a name word follows) or as a spelled-out
        word ("r a h u l": four or more). None if it is neither."""
        k = j
        while k < self.n and k - j < 12 and len(self.low[k]) == 1 and self.low[k].isalpha() and self.low[k].isascii():
            k += 1
        m = k - j
        if m == 0 or (m == 1 and self.low[j] in ("a", "i")):
            return None
        return k if m >= 4 or self._plain(k) else None

    def run(self, i, whole=False):
        """The name starting exactly at i, as (start, end), or None. Up to four words, with initials ("A R Rahman") and
        particles ("John de Souza") on the way; a name that starts with a capital ends where the capitals end, unless
        `whole`: the caller knows the words that follow are meant to be the name ("Rahul mehta")."""
        j, caps, words, end, free = i, self.cap(i) and not whole, 0, None, False
        while j < self.n:
            if j > i and end == j and self.low[j] in _PARTICLES and self._plain(j + 1):
                j, free = j + 1, True
                continue
            k = self._chain(j)
            if k:
                if k - j >= 4:
                    words, end = words + 1, k
                j, free = k, True
                continue
            if self.stop(j) or (caps and not free and not self.cap(j)):
                break
            j, words, end, free = j + 1, words + 1, j + 1, False
            if words > 4:
                return None
        if end and end < self.n and end == j and len(self.raw[end]) == 1 and self.raw[end].isupper() and self.raw[end] not in "AI" \
                and not self._plain(end + 1):  # "Rahul K": a last initial
            end += 1
        return (i, end) if end else None

    def run_back(self, i):
        """The name ending exactly at i."""
        for s in range(max(0, i - 7), i + 1):
            r = self.run(s)
            if r and r[1] == i + 1:
                return r
        return None

    def is_cap(self, r):
        return bool(r) and self.cap(r[0])

    def show(self, r):
        out, k, words = [], r[0], self.raw
        while k < r[1]:
            m = k
            while m < r[1] and len(words[m]) == 1 and words[m].isalpha() and words[m].isascii():
                m += 1
            if m - k >= 4:  # spelled out
                out.append("".join(words[k:m]).capitalize())
                k = m
                continue
            w = words[k]
            if len(w) == 1 and w.isascii():
                out.append(w.upper())
            elif w.lower() in _PARTICLES and k > r[0]:
                out.append(w.lower())
            else:
                out.append(self._title(w))
            k += 1
        return " ".join(out)

    @staticmethod
    def _title(w):
        if not w.isascii():
            return w
        if w.isupper() or (w[0].islower() and not w.islower()):
            w = w.lower()
        return re.sub(r"(^|['’\-])([a-z])", lambda m: m.group(1) + m.group(2).upper(), w) if w.islower() else w


_FILL = {_nfc(w) for w in """is was as be to would should will with hai he hain ye yeh it's its that's the of ka ki hoga hogi rakho rakhna rakh likho likhna likh
 to toh it i'm im this just simply under mera mere है हैं होगा ये यह तो का मेरा : - = " um uh umm changed change kar do
 galat बदल बदलकर कर दो करो गलत badal badalkar karke""".split()} | _TITLES
_CORRECTING = {_nfc(w) for w in "sorry wait actually mean meant rather tha thi सॉरी मतलब बल्कि माफ़ माफ".split()}
_NEGATING = {_nfc(w) for w in "not no nope nahi nahin nai galat नहीं नही गलत".split()} | {"no"}
_CORR_FILL = {_nfc(w) for w in "i sirf only just bas सिर्फ सिर्फ़ केवल बस".split()}


def _skip_correction(t: _Toks, j: int):
    """After a name: ", nahi nahi", ", sorry I mean". Returns (index after it, a marker was seen, it was a plain negation)."""
    k, real, negating = j, False, False
    while k < t.n and (t.low[k] in (",", ".", ";") or t.low[k] in _NEGATING or t.low[k] in _CORRECTING or (real and t.low[k] in _CORR_FILL)):
        if t.low[k] in _NEGATING or t.low[k] in _CORRECTING:
            real, negating = True, negating or t.low[k] in _NEGATING
        k += 1
    return (k, real, negating) if real else (j, False, False)


def _forward(t: _Toks, i: int, commas: bool = False):
    """First name after position i, skipping a few fillers and anything negated ("is not Rahul, it's Rohit")."""
    skipped = 0
    while i < t.n and skipped <= 5:
        if t.low[i] in _NEG:
            r = t.run(i + 1)
            if not r:
                return None
            i = r[1]
            if i < t.n and t.low[i] in (",", ".", ";"):
                i += 1
            skipped += 1
            continue
        if t.low[i] == "from":  # "change the name from Rahul to Rohit"
            r = t.run(i + 1)
            if r and r[1] < t.n and t.low[r[1]] == "to":
                return t.run(r[1] + 1)
            return None
        r = t.run(i)
        if r:
            j, real, negating = _skip_correction(t, r[1])
            if real and (negating or t.run(j)):  # "Rahul nahi Rohit", "Ravi, sorry I mean Rohit": the first name was withdrawn
                i = j
                skipped += 1
                continue
            return r
        if t.low[i] in _FILL or (commas and t.low[i] in (",", "...", "…")):
            i += 1
            skipped += 1
            continue
        return None
    return None


_NOT_MINE = {_nfc(w) for w in ("restaurant", "hotel", "रेस्टोरेंट", "होटल", "file", "domain")}
_LINKS = {_nfc(w) for w in "ke ki के की my the is hai है right".split()}
_LINKED = {_nfc(w) for w in "ke के is hai है".split()}


def _someone_elses(t: _Toks, i: int) -> bool:
    before = t.low[max(0, i - 3): i]
    return bool(_OTHERS & set(before)) or any(_POSSESSIVE.match(w) for w in before)


def _by_name_word(t: _Toks):
    """Names next to the word name / naam / नाम. The last one in the message wins."""
    best, other = None, False
    for i in range(t.n):
        if t.low[i] not in _NAME_CUES:
            continue
        if _NOT_MINE & set(t.low[max(0, i - 3): i]):
            continue
        if _someone_elses(t, i):
            other = True
            continue
        nxt = t.low[i + 1] if i + 1 < t.n else ""
        j, linked = i - 1, False
        while j >= 0 and t.low[j] in _LINKS:
            linked = linked or t.low[j] in _LINKED
            j -= 1
        back = t.run_back(j) if j >= 0 and (linked or j == i - 1) else None
        if back and back[0] > 0 and t.low[back[0] - 1] in _NEG and nxt not in _POST:
            back = None
        if nxt in _POST:
            hit = back
        else:
            fwd = _forward(t, i + 1)
            if not fwd:
                f2 = _forward(t, i + 1, commas=True)
                fwd = f2 if t.is_cap(f2) and not back else None
            if back and fwd:
                hit = back if t.is_cap(back) and not t.is_cap(fwd) else fwd
            else:
                hit = fwd or back
        best = hit or best
    return best, other


_HELLOS = ("hi", "hey", "hello", "namaste")
_HOON = {_nfc(w) for w in "hoon hu hun हूँ हूं".split()}


def _by_other_cue(t: _Toks, asking: bool):
    """Cues that do not contain the word 'name'. Latin names after "I'm", "this is", "it's" must be capitalised: a lower-case
    reply to a name question is read as a whole by _bare_answer."""
    def ok(r, lenient=False):
        return r and (t.is_cap(r) or (asking and lenient)) and not (not asking and r[1] - r[0] == 1 and t.low[r[0]] in _SURNAMES)

    latin = lambda r: r and t.raw[r[0]][0].isascii()  # noqa: E731
    for i in range(t.n):
        two = " ".join(t.low[i: i + 2])
        r = None
        if two in ("call me", "this is", "i am", "it is") and (two != "it is" or asking):
            r = t.run(_after_titles(t, i + 2))
        elif t.low[i] in ("i'm", "im", "under", "myself"):
            r = t.run(_after_titles(t, i + 1))
        elif t.low[i] in ("it's", "its", "that's") and (asking or t.low[0] in _HELLOS and i <= 3):
            r = t.run(_after_titles(t, i + 1))
        if r and two in ("this is", "i am", "it is") or r and t.low[i] in ("i'm", "im", "it's", "its"):
            if not latin(r) and not asking:
                r = None
        if ok(r, lenient=t.low[i] in ("under", "myself")):
            return r
        # "Rahul here", "Rahul this side", "Rahul bol raha hoon", "मैं अनिता बोल रही हूँ", "main Rahul hoon"
        if i > 0 and (t.low[i] == "speaking" or two in ("this side", "bol raha", "bol rahi", "bol rha", "bol rhi", "bol rahe", "baat kar", "बात कर", "बोल रहा", "बोल रही", "बोल रहे")
                      or (t.low[i] == "here" and (i + 1 == t.n or not t.word(i + 1)))):
            r = t.run_back(i - 1)
            if ok(r, lenient=True):
                return r
        if t.low[i] in (_nfc("मैं"), "main", "mai"):
            r = t.run(i + 1)
            if ok(r, lenient=True) and r[1] < t.n and t.low[r[1]] in _HOON and (asking or latin(r)):
                return r
    return None


def _after_titles(t, i):
    while i < t.n and t.low[i] in _TITLES:
        i += 1
    return i


_QUESTION = {"what", "which", "who", "why", "how", "when", "where", "do", "does", "can", "could", "is", "are", "kya", "kaun", "kaunsa", _nfc("क्या"), _nfc("कौन")}

# Carrier words around a bare name. Only these may surround it; any other word means the reply is not just a name.
_LEAD_FRAMES = """thank you|thanks|thankyou|sure|yes|yeah|yep|yup|ya|haan|han|haa|ha|hanji|haanji|ji|jee|ok|okay|kk|hi|hello|hey|namaste|namaskar|um|uh|umm|hmm|er|so|well|please|plz|pls
kindly|just|only|bas|sirf|it's|its|that's|thats|this is|it is|that is|i am|i'm|im|myself|call me|you can call me|my name is|name is|the name is|name's
my name|mera naam|mera nam|naam|nam|name|main|mai|you can put|can you put|could you put|can you please put|please put|put it under|put it as|put it for|put
book it under|book it for|book it as|book under|book for|book|write|note|note it|note down|save it as|keep it under|keep|under|for|by|as|in the name of
by the name of|the name of|name of|under the name of|under the name|the booking under|booking under|reservation under|table under|table in the name of
a table for|the table for|table for|a table|the table|table|booking for|reservation for|it|the|my|me|to|मैं|मेरा नाम|मेरा|नाम|जी|जी हाँ|जी हां|हाँ|हां|हा
ओके|ठीक है|अच्छा|सिर्फ|सिर्फ़|केवल|बस|कृपया|प्लीज|नमस्ते|नमस्कार|सर|मैडम|श्री|श्रीमती|मिस्टर|मिसेज|डॉक्टर|mr|mrs|ms|miss|dr|prof|shri|smt|shree|sir|madam
main hoon|mai hoon|मैं हूँ|मैं हूं"""
_TAIL_FRAMES = """bhai|bhaiya|bhaiyya|bhayya|didi|saab|sahab|sahib|bhabhi|hi|please|plz|pls|thanks|thank you|thankyou|thx|sir|madam|ji|jee|hoon|hu|hun|bas|ok|okay|kk|only|just|naam hai|name is|likh lo|likh do|likh dijiye
likh lijiye|likhiye|likhna|likh dena|likhdo|likhlo|rakh do|rakh lo|rakh dijiye|rakhiye|rakhna|rakh dena|rakhdo|rakhlo|kar do|kardo|kar dijiye|kardijiye
kar dena|karo|karna|karein|naam se|ke naam se|naam par|ke naam par|ke naam pe|naam pe|name|naam|nam|se|ko|here|this side|speaking|for me|for the booking
for booking|on it|dena|de do|de dijiye|dijiye|put|हूँ|हूं|जी|सर|मैडम|प्लीज|धन्यवाद|थैंक्स|थैंक यू|शुक्रिया|लिख दो|लिख लो|लिख दीजिए|लिख लीजिए|लिख दीजिये
लिख लीजिये|लिखिए|लिखिये|लिखना|लिख देना|रख दो|रख लो|रख दीजिए|रखिए|रखना|कर दो|कर दीजिए|कर दीजिये|कर देना|करो|करना|नाम से|के नाम से|के नाम पर|के नाम पे
नाम है|से|को|दीजिए|दो|देना|दे दो|दे दीजिए|hoon main|hu main|hun main|हूँ मैं|हूं मैं"""
# "hai" after a capitalised name ("Rahul hai", "Rahul Sharma hi hai"); after a lower-case word it is just as likely a statement ("dikkat hai")
_TAIL_AFTER_CAPITAL = {("hai",), ("hain",), ("hi", "hai"), ("hi", "hain")}


def _frames(text):
    table = {}
    for fr in sorted(({tuple(_nfc(p.strip()).split()) for p in text.replace("\n", "|").split("|") if p.strip()}), key=len, reverse=True):
        table.setdefault(fr[0], []).append(fr)
    return table


_LEAD, _TAIL = _frames(_LEAD_FRAMES), _frames(_TAIL_FRAMES)
_TAIL_LAST = {}
for _frs in _TAIL.values():
    for _fr in _frs:
        _TAIL_LAST.setdefault(_fr[-1], []).append(_fr)
_MARKERS = _NEGATING | _CORRECTING | {"i"}


def _punct(t: _Toks, i: int) -> bool:
    return not t.raw[i][0].isalnum()


def _strip_frames(t: _Toks, lo: int, hi: int):
    while True:
        moved = False
        while lo < hi and _punct(t, lo):
            lo, moved = lo + 1, True
        while hi > lo and _punct(t, hi - 1):
            hi, moved = hi - 1, True
        for fr in _LEAD.get(t.low[lo] if lo < hi else "", ()):
            if lo + len(fr) <= hi and tuple(t.low[lo: lo + len(fr)]) == fr:
                lo, moved = lo + len(fr), True
                break
        for fr in _TAIL_LAST.get(t.low[hi - 1] if lo < hi else "", ()):
            if hi - len(fr) >= lo and tuple(t.low[hi - len(fr): hi]) == fr:
                hi, moved = hi - len(fr), True
                break
        else:
            for fr in _TAIL_AFTER_CAPITAL:
                if hi - len(fr) > lo and tuple(t.low[hi - len(fr): hi]) == fr and t.raw[hi - len(fr) - 1][0].isupper():
                    hi, moved = hi - len(fr), True
                    break
        if not moved:
            return lo, hi


def _bare_core(t: _Toks, lo: int, hi: int):
    """The reply in t[lo:hi] must be a name and nothing else, give or take carrier words, commas and a correction
    ("not Rahul, Rohit", "Rahul, sorry, Rohit"). Returns (start, end) or None."""
    lo, hi = _strip_frames(t, lo, hi)
    segs, start, marker, negating = [], None, False, False
    for k in range(lo, hi + 1):
        sep = k == hi or t.low[k] == "," or t.low[k] in _MARKERS
        if not sep:
            if t.digit(k) or not t.raw[k][0].isalpha():  # a number, an '@' or other leftovers: not a plain name
                return None
            if start is None:
                start = k
            continue
        if start is not None:
            segs.append((start, k))
            start = None
        if k < hi and t.low[k] in _MARKERS:
            marker, negating = True, negating or t.low[k] in _NEGATING
    names = []
    for a, b in segs:
        a, b = _strip_frames(t, a, b)
        if a >= b:
            continue
        r = t.run(a, whole=True)
        if not r or r[1] != b:
            return None
        names.append(r)
    if len(names) == 1 and not negating:
        return names[0]
    if len(names) >= 2 and marker:
        return names[-1]
    return None


_GLUE = {_nfc(w) for w in "for in at on of the an and aur ke liye mein me pe par ko hai hain is with to from के लिए में पर को है हैं और".split()}
_SLOTTY = {_nfc(w) for w in """today tomorrow tonight yesterday morning afternoon evening night noon midnight monday tuesday wednesday thursday friday saturday
sunday january february march april may june july august september october november december people person persons guests guest pax adults adult kids
kid children child friends friend am pm next this coming week weekend one two three four five six seven eight nine ten eleven twelve kal aaj parso parson
subah dopahar shaam sham raat baje bje log logon logo din aane wale wala agle agla number phone mobile contact my mera mere meri ek do teen char chaar paanch saat aath nau das कल आज परसों सुबह दोपहर शाम रात
बजे बज लोग लोगों जन नंबर फोन मोबाइल मेरा मेरे मेरी सोमवार मंगलवार बुधवार गुरुवार शुक्रवार शनिवार रविवार जनवरी फरवरी मार्च अप्रैल मई जून जुलाई अगस्त सितंबर अक्टूबर नवंबर दिसंबर एक दो तीन चार पांच
पाँच छह सात आठ नौ दस""".split()} | {_nfc(k) for k in _CITY_MAP}


def _bare_with_slots(t: _Toks):
    """A name given together with other booking details ("Rahul Sharma, 4 people tomorrow 8 pm"): the name is whatever is left
    when numbers, dates, cities and joining words are taken away, and it must be capitalised."""
    groups, cur, saw_slot = [], None, False
    for k in range(t.n):
        w = t.low[k]
        if t.digit(k) or w in _SLOTTY:
            saw_slot = True
        elif not (w in _GLUE and len(w) > 1) and t.raw[k][0].isalpha():
            cur = (k, k + 1) if cur is None else (cur[0], k + 1)
            continue
        elif not t.raw[k][0].isalpha() and w != ",":
            return None
        if cur:
            groups.append(cur)
            cur = None
    if cur:
        groups.append(cur)
    if not saw_slot or len(groups) != 1:
        return None
    r = _bare_core(t, *groups[0])
    return r if t.is_cap(r) else None


def _bare_answer(t: _Toks):
    """A reply to 'what name?' that has no cue word. The whole reply must be a name, give or take carrier words such as
    'please', 'ji' or 'it's'; any other word (liye, menu, kya, hai ...) means it is not a name and the agent asks again."""
    if not t.n or "?" in t.raw:
        return None
    return _bare_core(t, 0, t.n) or _bare_with_slots(t)


def extract_name(text: str, asking_name: bool = False) -> Optional[str]:
    t = _Toks(split_email(text)[0])
    r, other = _by_name_word(t)
    r = r or _by_other_cue(t, asking_name)
    if not r and asking_name:
        r = _bare_answer(t)
    if not r and not other and any(w in ("name", "naam", _nfc("नाम")) for w in t.low) and "?" not in t.raw \
            and not {"restaurant", "hotel", _nfc("रेस्टोरेंट"), _nfc("होटल")} & set(t.low):
        # "naam change karke Rohit kar do", "that's not my name, it's Sam Roy"
        runs = [t.run(i) for i in range(1, t.n) if t.raw[i][0].isupper() and (t.stop(i - 1) or not t.cap(i - 1))]
        runs = [x for x in runs if x and not (x[1] < t.n and t.low[x[1]] in _NEG)]
        r = runs[-1] if runs and t.low[0] not in _QUESTION else None
    return t.show(r) if r else None


_PLACEHOLDERS = {"john doe", "jane doe", "test user"}


def plausible_name(name: Optional[str]) -> bool:
    """Could this be a person's name? Used to check names that come from an LLM extractor."""
    if not name or not name.strip() or name.strip().lower() in _PLACEHOLDERS:
        return False
    t = _Toks(name.strip())
    i = _after_titles(t, 0)
    r = t.run(i, whole=True)
    return bool(r) and r[1] == t.n
