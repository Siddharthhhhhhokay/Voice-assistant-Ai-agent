"""Reading a restaurant, or a pick from a short list, out of what the user says.

pick_index("the second one", 3) -> 1.  match_restaurant("saffron please", offered) -> the Saffron Courtyard row.
Both return None unless the user clearly named one: "yes", "ok" or "the one in Pune" never choose anything.
"""
import re
import unicodedata
from difflib import SequenceMatcher
from typing import Optional

_WORD = re.compile(r"[\wऀ-ॿ]+")


def _tokens(text: str) -> list:
    return _WORD.findall(unicodedata.normalize("NFC", text or "").lower())


# ---- picking from a list ----
_ORDINALS = {
    0: "first 1st earliest pehla pehli pehle pahla pahli pahle पहला पहली पहले",
    1: "second 2nd doosra doosri doosre dusra dusri dusre दूसरा दूसरी दूसरे",
    2: "third 3rd teesra teesri teesre tisra tisri तीसरा तीसरी तीसरे",
    3: "fourth 4th chautha chauthi chauthe चौथा चौथी चौथे",
    4: "fifth 5th paanchva panchva paanchwa panchwa पांचवां पाँचवा पांचवा पाँचवां पांचवाँ",
    5: "sixth 6th chhatha chhatwa छठा छठी",
    6: "seventh 7th satva satwa सातवां सातवा",
    7: "eighth 8th athva aathva आठवां आठवा",
    8: "ninth 9th nauva नौवां नौवा",
    9: "tenth 10th dasva दसवां दसवा",
    -1: "last latest aakhri akhri aakhiri आखिरी अंतिम",
}
ORDINAL = {w: i for i, words in _ORDINALS.items() for w in words.split()}
_NUMBER_WORDS = {w: i for i, w in enumerate("one two three four five six seven eight nine ten".split())}
_NUMBER_WORDS.update({w: i for i, w in enumerate("ek do teen char paanch chhe saat aath nau das".split())})
_NUMBER_WORDS.update({w: i for i, w in enumerate("एक दो तीन चार पांच पाँच छह सात आठ नौ दस".split())})
_NUMBER_CUES = set("number no num option nambar नंबर नम्बर".split())
_FILLER = set("""the one ones wala wale wali vala vali waala waali number no num option choice please pls plz choose pick take select
    i ill want will go with let lets us me my restaurant place yes ok okay haan han ji a an ka ki ke ko hi kijiye kariye karo chahiye
    chaiye lo le lijiye chuniye of that this thats it vo woh yeh ye bhai
    वाला वाले वाली नंबर नम्बर कृपया मुझे चाहिए चुनें चुनिए लो ले लीजिए को का की के ही वह यह वो ये रेस्टोरेंट जगह हाँ हां जी
""".split())


def pick_index(text: str, n: int, digits: bool = True) -> Optional[int]:
    """The place in a list of `n` that the user picked ("the second one", "number 2", "2", "doosra wala", "last"), else None.
    Only a plain pick counts: any other word in the message means it is something else ("table for 2").
    `digits=False` leaves out a bare "8", which in a list of times is a time."""
    picks, toks = set(), _tokens(text)
    for i, t in enumerate(toks):
        if t in ORDINAL:
            picks.add(ORDINAL[t])
        elif digits and t.isdigit() and int(t) >= 1:
            picks.add(int(t) - 1)
        elif t in _NUMBER_WORDS and i > 0 and toks[i - 1] in _NUMBER_CUES:
            picks.add(_NUMBER_WORDS[t])
        elif t not in _FILLER and not (t in _NUMBER_CUES):
            return None
    if len(picks) != 1:
        return None
    i = picks.pop()
    return i if i == -1 or 0 <= i < n else None


# ---- naming a restaurant ----
# words that many restaurants share or that people say in any booking ("a table for two"): never enough on their own
GENERIC = set("table house kitchen garden grill co coffee thali dosa pasta nights night city drive filter biryani street food".split())
NAMES_HI = {
    "r001": "सैफरन कोर्टयार्ड", "r002": "सराफा नाइट्स", "r003": "बैम्बू गार्डन", "r004": "मरीन ड्राइव ग्रिल",
    "r005": "बांद्रा पास्ता हाउस", "r006": "चांदनी तंदूर", "r007": "लुटियंस टेबल", "r008": "लालबाग डोसा",
    "r009": "कोरेगांव किचन", "r010": "पिंक सिटी थाली", "r011": "चारमीनार बिरयानी हाउस", "r012": "मरीना फिल्टर कॉफी",
}


def _names(r: dict) -> list:
    return [_tokens(r["name"])] + ([_tokens(NAMES_HI[r["id"]])] if r["id"] in NAMES_HI else [])


def _contains(toks: list, seq: list) -> bool:
    return any(toks[i:i + len(seq)] == seq for i in range(len(toks) - len(seq) + 1))


def _same_word(a: str, b: str) -> bool:
    return a == b or (len(a) >= 5 and len(b) >= 5 and SequenceMatcher(None, a, b).ratio() >= 0.8)


def match_restaurant(text: str, candidates: list, partial: bool = False) -> Optional[dict]:
    """The one restaurant of `candidates` the user named, or None.
    A full name counts anywhere in the message. With `partial` (the user is answering a list of restaurants) the
    first word of a name counts too, even misspelled ("saffron", "lutens"), unless it fits more than one."""
    toks = _tokens(text)
    full = [r for r in candidates if any(_contains(toks, n) for n in _names(r))]
    if len(full) == 1:
        return full[0]
    if full or not partial:
        return None
    hits = []
    for r in candidates:
        keys = [t for n in _names(r) for t in n if t not in GENERIC and len(t) >= 3]
        if any(_same_word(t, k) for t in toks for k in keys):
            hits.append(r)
    return hits[0] if len(hits) == 1 else None
