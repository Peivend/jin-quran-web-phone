from __future__ import annotations

import math
import re
import unicodedata
from collections import Counter


HEBREW_FINALS = str.maketrans({"ך": "כ", "ם": "מ", "ן": "נ", "ף": "פ", "ץ": "צ"})

NT_BOOK_ALIASES = {
    "matthew": "ΚΑΤΑ ΜΑΤΘΑΙΟΝ",
    "matt": "ΚΑΤΑ ΜΑΤΘΑΙΟΝ",
    "mark": "ΚΑΤΑ ΜΑΡΚΟΝ",
    "luke": "ΚΑΤΑ ΛΟΥΚΑΝ",
    "john": "ΚΑΤΑ ΙΩΑΝΝΗΝ",
    "acts": "ΠΡΑΞΕΙΣ",
    "romans": "ΠΡΟΣ ΡΩΜΑΙΟΥΣ",
    "galatians": "ΠΡΟΣ ΓΑΛΑΤΑΣ",
    "ephesians": "ΠΡΟΣ ΕΦΕΣΙΟΥΣ",
    "philippians": "ΠΡΟΣ ΦΙΛΙΠΠΗΣΙΟΥΣ",
    "colossians": "ΠΡΟΣ ΚΟΛΟΣΣΑΕΙΣ",
    "timothy": "ΠΡΟΣ ΤΙΜΟΘΕΟΝ",
    "titus": "ΠΡΟΣ ΤΙΤΟΝ",
    "philemon": "ΠΡΟΣ ΦΙΛΗΜΟΝΑ",
    "hebrews": "ΠΡΟΣ ΕΒΡΑΙΟΥΣ",
    "james": "ΙΑΚΩΒΟΥ",
    "peter": "ΠΕΤΡΟΥ",
    "jude": "ΙΟΥΔΑ",
    "revelation": "ΑΠΟΚ",
    "apocalypse": "ΑΠΟΚ",
}

TORAH_BOOK_ALIASES = {
    "genesis": "Genesis",
    "exodus": "Exodus",
    "leviticus": "Leviticus",
    "numbers": "Numbers",
    "deuteronomy": "Deuteronomy",
    "bereshit": "Genesis",
    "shemot": "Exodus",
    "vayikra": "Leviticus",
    "bamidbar": "Numbers",
    "devarim": "Deuteronomy",
}

CONCEPTS = {
    "identity": {
        "aliases": ["identity", "who are you", "what are you", "name", "self"],
        "hebrew": ["אני", "אנכי", "אהיה", "שמי"],
        "greek": ["εγω", "ειμι", "ιησους", "χριστος"],
    },
    "god": {
        "aliases": ["god", "lord", "divine", "allah"],
        "hebrew": ["אלהים", "יהוה", "אדני", "אל"],
        "greek": ["θεος", "κυριος"],
    },
    "jesus": {
        "aliases": ["jesus", "isa", "yeshua"],
        "hebrew": [],
        "greek": ["ιησους", "χριστος"],
    },
    "messiah": {
        "aliases": ["messiah", "christ", "anointed"],
        "hebrew": ["משיח"],
        "greek": ["χριστος"],
    },
    "son": {
        "aliases": ["son", "child", "begotten"],
        "hebrew": ["בן", "בני"],
        "greek": ["υιος", "τεκνον"],
    },
    "father": {
        "aliases": ["father", "abba"],
        "hebrew": ["אב", "אביך", "אבינו"],
        "greek": ["πατηρ", "πατερα", "πατρος"],
    },
    "spirit": {
        "aliases": ["spirit", "holy spirit", "breath", "wind"],
        "hebrew": ["רוח"],
        "greek": ["πνευμα", "πνευματος", "αγιον"],
    },
    "law": {
        "aliases": ["law", "torah", "commandment", "commandments", "command"],
        "hebrew": ["תורה", "מצוה", "מצות", "חק", "משפט"],
        "greek": ["νομος", "εντολη", "εντολας"],
    },
    "love": {
        "aliases": ["love", "loves", "beloved", "charity"],
        "hebrew": ["אהב", "ואהבת", "אהבה", "אהבת"],
        "greek": ["αγαπα", "αγαπη", "ηγαπη", "αγαπησεις"],
    },
    "neighbor": {
        "aliases": ["neighbor", "neighbour", "friend", "near one"],
        "hebrew": ["רעך", "רע", "עמיתך"],
        "greek": ["πλησιον", "φιλος"],
    },
    "enemy": {
        "aliases": ["enemy", "enemies", "hate"],
        "hebrew": ["איב", "אויב", "שנא"],
        "greek": ["εχθρος", "εχθρους", "μισειτε"],
    },
    "mercy": {
        "aliases": ["mercy", "merciful", "compassion", "grace"],
        "hebrew": ["חסד", "רחם", "רחמים", "חנון"],
        "greek": ["ελεος", "ελεημων", "χαρις"],
    },
    "forgive": {
        "aliases": ["forgive", "forgiveness", "pardon"],
        "hebrew": ["סלח", "נשא"],
        "greek": ["αφιημι", "αφεσις", "αφες", "αφεωνται"],
    },
    "sin": {
        "aliases": ["sin", "sins", "transgression", "iniquity"],
        "hebrew": ["חטא", "עון", "פשע"],
        "greek": ["αμαρτια", "αμαρτιας", "παραπτωμα"],
    },
    "repent": {
        "aliases": ["repent", "repentance", "return"],
        "hebrew": ["שוב", "תשוב"],
        "greek": ["μετανοια", "μετανοειτε"],
    },
    "kingdom": {
        "aliases": ["kingdom", "reign", "king"],
        "hebrew": ["מלך", "מלכות", "ממלכה"],
        "greek": ["βασιλεια", "βασιλευς"],
    },
    "heaven": {
        "aliases": ["heaven", "heavens", "sky"],
        "hebrew": ["שמים", "השמים"],
        "greek": ["ουρανος", "ουρανων", "ουρανου"],
    },
    "earth": {
        "aliases": ["earth", "land", "ground"],
        "hebrew": ["ארץ", "האדמה", "אדמה"],
        "greek": ["γη", "γης"],
    },
    "light": {
        "aliases": ["light", "lamp", "shine"],
        "hebrew": ["אור", "מאור"],
        "greek": ["φως", "λυχνος"],
    },
    "truth": {
        "aliases": ["truth", "true", "faithful"],
        "hebrew": ["אמת", "אמונה"],
        "greek": ["αληθεια", "αληθινος", "πιστος"],
    },
    "life": {
        "aliases": ["life", "living", "alive"],
        "hebrew": ["חיים", "חי"],
        "greek": ["ζωη", "ζων", "ζηση"],
    },
    "death": {
        "aliases": ["death", "dead", "die"],
        "hebrew": ["מות", "מת"],
        "greek": ["θανατος", "νεκρος"],
    },
    "resurrection": {
        "aliases": ["resurrection", "raise", "raised", "rise again"],
        "hebrew": ["קום"],
        "greek": ["αναστασις", "ηγερθη", "εγειρω"],
    },
    "bread": {
        "aliases": ["bread", "loaf"],
        "hebrew": ["לחם"],
        "greek": ["αρτος", "αρτον"],
    },
    "water": {
        "aliases": ["water", "waters", "river"],
        "hebrew": ["מים", "נהר"],
        "greek": ["υδωρ", "ποταμος"],
    },
    "sabbath": {
        "aliases": ["sabbath", "rest", "seventh day"],
        "hebrew": ["שבת", "השבת", "שביעי"],
        "greek": ["σαββατον", "σαββασιν"],
    },
    "covenant": {
        "aliases": ["covenant", "testament"],
        "hebrew": ["ברית"],
        "greek": ["διαθηκη"],
    },
    "sacrifice": {
        "aliases": ["sacrifice", "offering", "altar", "blood"],
        "hebrew": ["זבח", "קרבן", "מזבח", "דם"],
        "greek": ["θυσια", "θυσιαστηριον", "αιμα"],
    },
    "temple": {
        "aliases": ["temple", "sanctuary", "house"],
        "hebrew": ["מקדש", "בית", "היכל"],
        "greek": ["ναος", "ιερον", "οικος"],
    },
    "poor": {
        "aliases": ["poor", "needy", "widow", "orphan"],
        "hebrew": ["עני", "אביון", "יתום", "אלמנה"],
        "greek": ["πτωχος", "χηρα", "ορφανος"],
    },
    "prayer": {
        "aliases": ["pray", "prayer", "ask"],
        "hebrew": ["פלל", "תפלה", "קרא"],
        "greek": ["προσευχη", "προσευχεσθε", "αιτειτε"],
    },
    "prophet": {
        "aliases": ["prophet", "prophets", "prophecy"],
        "hebrew": ["נביא", "נבאים"],
        "greek": ["προφητης", "προφητων", "προφητεια"],
    },
    "moses": {"aliases": ["moses", "musa"], "hebrew": ["משה"], "greek": ["μωυσης", "μωσης"]},
    "abraham": {"aliases": ["abraham", "ibrahim"], "hebrew": ["אברהם"], "greek": ["αβρααμ"]},
    "david": {"aliases": ["david", "dawud"], "hebrew": ["דוד"], "greek": ["δαυειδ"]},
    "israel": {"aliases": ["israel", "children of israel"], "hebrew": ["ישראל"], "greek": ["ισραηλ"]},
    "mary": {"aliases": ["mary", "maryam", "mariam"], "hebrew": ["מרים"], "greek": ["μαρια", "μαριαμ"]},
}


def retrieve(
    user_prompt: str,
    torah_items: list[dict[str, object]],
    nt_items: list[dict[str, object]],
    limit_each: int = 5,
    expansion: dict[str, object] | None = None,
) -> dict[str, object]:
    query = build_query(user_prompt, expansion=expansion)
    return {
        "query": query,
        "torah": rank_items(torah_items, query, source="torah", limit=limit_each),
        "new_testament": rank_items(nt_items, query, source="new_testament", limit=limit_each),
    }


def build_query(user_prompt: str, expansion: dict[str, object] | None = None) -> dict[str, object]:
    normalized = normalize_text(user_prompt)
    tokens = tokenize(normalized)
    concepts = unique(active_concepts(normalized, tokens) + list_from_expansion(expansion, "concepts"))
    hebrew_terms: set[str] = set()
    greek_terms: set[str] = set()
    for concept in concepts:
        if concept in CONCEPTS:
            hebrew_terms.update(normalize_text(term) for term in CONCEPTS[concept]["hebrew"])
            greek_terms.update(normalize_text(term) for term in CONCEPTS[concept]["greek"])
    hebrew_terms.update(normalize_text(term) for term in list_from_expansion(expansion, "hebrew_terms"))
    greek_terms.update(normalize_text(term) for term in list_from_expansion(expansion, "greek_terms"))
    refs = reference_hints(normalized)
    return {
        "raw": user_prompt,
        "normalized": normalized,
        "tokens": tokens,
        "concepts": concepts,
        "hebrew_terms": sorted(term for term in hebrew_terms if term),
        "greek_terms": sorted(term for term in greek_terms if term),
        "refs": refs,
        "expansion": expansion or {},
    }


def list_from_expansion(expansion: dict[str, object] | None, key: str) -> list[str]:
    if not isinstance(expansion, dict):
        return []
    value = expansion.get(key, [])
    if not isinstance(value, list):
        return []
    if key == "concepts":
        return [normalize_text(str(item).strip()) for item in value if str(item).strip()]
    return [str(item).strip() for item in value if str(item).strip()]


def active_concepts(normalized: str, tokens: list[str]) -> list[str]:
    token_set = set(tokens)
    active = []
    for concept, data in CONCEPTS.items():
        aliases = data["aliases"] + [concept]
        if any(alias in normalized or normalize_text(alias) in token_set for alias in aliases):
            active.append(concept)
            continue
        source_terms = [*data["hebrew"], *data["greek"]]
        if any(normalize_text(term) in token_set for term in source_terms):
            active.append(concept)
    return active


def reference_hints(normalized: str) -> list[dict[str, object]]:
    hints: list[dict[str, object]] = []
    for alias, book in TORAH_BOOK_ALIASES.items():
        if alias in normalized:
            chapter = chapter_after(normalized, alias)
            hints.append({"source": "torah", "book": book, "chapter": chapter})
    for alias, book in NT_BOOK_ALIASES.items():
        if alias in normalized:
            chapter = chapter_after(normalized, alias)
            hints.append({"source": "new_testament", "book": book, "chapter": chapter})
    return hints


def chapter_after(text: str, alias: str) -> int | None:
    match = re.search(rf"\b{re.escape(alias)}\s+(\d{{1,3}})\b", text)
    return int(match.group(1)) if match else None


def rank_items(
    items: list[dict[str, object]],
    query: dict[str, object],
    source: str,
    limit: int,
) -> list[dict[str, object]]:
    if not items:
        return []
    avg_len = sum(max(1, len(tokenize_item(item))) for item in items) / max(1, len(items))
    document_frequency = build_document_frequency(items)
    scored: list[tuple[float, dict[str, object]]] = []
    for item in items:
        score, reasons = score_item(item, query, source, document_frequency, len(items), avg_len)
        if score > 0:
            enriched = dict(item)
            enriched["score"] = round(score, 3)
            enriched["reasons"] = reasons[:8]
            scored.append((score, enriched))
    scored.sort(key=lambda pair: pair[0], reverse=True)
    return [item for _, item in scored[:limit]]


def build_document_frequency(items: list[dict[str, object]]) -> Counter[str]:
    df: Counter[str] = Counter()
    for item in items:
        df.update(set(tokenize_item(item)))
    return df


def score_item(
    item: dict[str, object],
    query: dict[str, object],
    source: str,
    document_frequency: Counter[str],
    document_count: int,
    avg_len: float,
) -> tuple[float, list[str]]:
    tokens = tokenize_item(item)
    token_counts = Counter(tokens)
    text_norm = normalize_text(" ".join([str(item.get("ref", "")), str(item.get("book", "")), str(item.get("text", ""))]))
    query_terms = list(query["tokens"])
    source_terms = list(query["hebrew_terms"] if source == "torah" else query["greek_terms"])
    score = 0.0
    reasons: list[str] = []

    for term in query_terms:
        contribution = bm25(term, token_counts, document_frequency, document_count, len(tokens), avg_len)
        if contribution:
            score += contribution
            reasons.append(f"query:{term}")
    for term in source_terms:
        contribution = bm25(term, token_counts, document_frequency, document_count, len(tokens), avg_len)
        if contribution:
            score += contribution * 2.6
            reasons.append(f"source-term:{term}")

    for concept in query["concepts"]:
        data = CONCEPTS.get(concept)
        if not data:
            continue
        terms = data["hebrew"] if source == "torah" else data["greek"]
        token_set = set(tokens)
        if any(term_matches_source(normalize_text(term), token_set, text_norm) for term in terms):
            score += 4.0
            reasons.append(f"concept:{concept}")

    for hint in query["refs"]:
        if hint["source"] != source:
            continue
        if source == "torah" and str(item.get("book", "")) == hint["book"]:
            score += 6.0
            reasons.append(f"book:{hint['book']}")
            if hint.get("chapter") and int(item.get("chapter", 0) or 0) == hint["chapter"]:
                score += 10.0
                reasons.append(f"chapter:{hint['chapter']}")
        elif source == "new_testament" and str(hint["book"]) in text_norm:
            score += 6.0
            reasons.append(f"book:{hint['book']}")
            if hint.get("chapter") and re.search(rf"\b{hint['chapter']}[: ]", str(item.get("text", ""))):
                score += 10.0
                reasons.append(f"chapter:{hint['chapter']}")

    if exact_phrase_hit(str(query["raw"]), str(item.get("text", ""))):
        score += 8.0
        reasons.append("phrase")
    return score, unique(reasons)


def bm25(
    term: str,
    token_counts: Counter[str],
    document_frequency: Counter[str],
    document_count: int,
    doc_len: int,
    avg_len: float,
) -> float:
    freq = token_counts.get(term, 0)
    if not freq:
        return 0.0
    k1 = 1.35
    b = 0.72
    df = document_frequency.get(term, 0)
    idf = math.log(1 + (document_count - df + 0.5) / (df + 0.5))
    denom = freq + k1 * (1 - b + b * doc_len / max(1.0, avg_len))
    return idf * (freq * (k1 + 1)) / denom


def tokenize_item(item: dict[str, object]) -> list[str]:
    fields = [
        str(item.get("ref", "")),
        str(item.get("book", "")),
        str(item.get("book_hebrew", "")),
        str(item.get("text", "")),
    ]
    return tokenize(normalize_text(" ".join(fields)))


def normalize_text(value: str) -> str:
    lowered = value.lower().translate(HEBREW_FINALS)
    decomposed = unicodedata.normalize("NFD", lowered)
    without_marks = "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")
    return unicodedata.normalize("NFC", without_marks)


def tokenize(value: str) -> list[str]:
    tokens: list[str] = []
    current: list[str] = []
    for char in value:
        category = unicodedata.category(char)
        if category[0] in {"L", "N"}:
            current.append(char)
        else:
            if len(current) > 1:
                tokens.append("".join(current))
            current = []
    if len(current) > 1:
        tokens.append("".join(current))
    return expand_source_token_variants(tokens)


def expand_source_token_variants(tokens: list[str]) -> list[str]:
    expanded: list[str] = []
    for token in tokens:
        variants = [token]
        if re.fullmatch(r"[\u0590-\u05ff]+", token):
            for prefix in ("ו", "ב", "כ", "ל", "מ", "ה"):
                if token.startswith(prefix) and len(token) > 3:
                    variants.append(token[1:])
            if token.startswith("וה") and len(token) > 4:
                variants.append(token[2:])
            for variant in list(variants):
                if re.fullmatch(r"[\u0590-\u05ff]+", variant) and len(variant) > 3:
                    dematres = re.sub(r"[יו]", "", variant[1:-1])
                    if dematres:
                        variants.append(variant[0] + dematres + variant[-1])
        if re.fullmatch(r"[\u0370-\u03ff]+", token) and token.endswith("ν") and len(token) > 4:
            variants.append(token[:-1])
        expanded.extend(variants)
    return unique(expanded)


def term_matches_source(term: str, token_set: set[str], text_norm: str) -> bool:
    if not term:
        return False
    if term in token_set:
        return True
    if re.fullmatch(r"[\u0590-\u05ff]+|[\u0370-\u03ff]+", term):
        return len(term) >= 4 and term in text_norm
    return len(term) >= 5 and term in text_norm


def exact_phrase_hit(query: str, text: str) -> bool:
    phrase = normalize_text(query).strip()
    if len(phrase) < 8:
        return False
    return phrase in normalize_text(text)


def unique(items: list[str]) -> list[str]:
    seen = set()
    result = []
    for item in items:
        if item not in seen:
            seen.add(item)
            result.append(item)
    return result
