from __future__ import annotations

import json
import re
import sqlite3
from dataclasses import dataclass
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"
QURAN_JSON = DATA_DIR / "quran_arabic.json"
QURAN_DB = DATA_DIR / "quran_index.sqlite"


ARABIC_DIACRITICS = re.compile(r"[\u0610-\u061A\u064B-\u065F\u0670\u06D6-\u06ED]")


@dataclass(frozen=True)
class Ayah:
    surah: int
    ayah: int
    text: str

    @property
    def ref(self) -> str:
        return f"{self.surah}:{self.ayah}"

    @property
    def surah_name(self) -> str:
        return surah_name(self.surah)


SURAH_NAMES = {
    1: "Al-Fatihah / الفاتحة",
    2: "Al-Baqarah / البقرة",
    3: "Ali 'Imran / آل عمران",
    4: "An-Nisa / النساء",
    5: "Al-Ma'idah / المائدة",
    6: "Al-An'am / الأنعام",
    7: "Al-A'raf / الأعراف",
    8: "Al-Anfal / الأنفال",
    9: "At-Tawbah / التوبة",
    10: "Yunus / يونس",
    11: "Hud / هود",
    12: "Yusuf / يوسف",
    13: "Ar-Ra'd / الرعد",
    14: "Ibrahim / إبراهيم",
    15: "Al-Hijr / الحجر",
    16: "An-Nahl / النحل",
    17: "Al-Isra / الإسراء",
    18: "Al-Kahf / الكهف",
    19: "Maryam / مريم",
    20: "Ta-Ha / طه",
    21: "Al-Anbiya / الأنبياء",
    22: "Al-Hajj / الحج",
    23: "Al-Mu'minun / المؤمنون",
    24: "An-Nur / النور",
    25: "Al-Furqan / الفرقان",
    26: "Ash-Shu'ara / الشعراء",
    27: "An-Naml / النمل",
    28: "Al-Qasas / القصص",
    29: "Al-'Ankabut / العنكبوت",
    30: "Ar-Rum / الروم",
    31: "Luqman / لقمان",
    32: "As-Sajdah / السجدة",
    33: "Al-Ahzab / الأحزاب",
    34: "Saba / سبأ",
    35: "Fatir / فاطر",
    36: "Ya-Sin / يس",
    37: "As-Saffat / الصافات",
    38: "Sad / ص",
    39: "Az-Zumar / الزمر",
    40: "Ghafir / غافر",
    41: "Fussilat / فصلت",
    42: "Ash-Shura / الشورى",
    43: "Az-Zukhruf / الزخرف",
    44: "Ad-Dukhan / الدخان",
    45: "Al-Jathiyah / الجاثية",
    46: "Al-Ahqaf / الأحقاف",
    47: "Muhammad / محمد",
    48: "Al-Fath / الفتح",
    49: "Al-Hujurat / الحجرات",
    50: "Qaf / ق",
    51: "Adh-Dhariyat / الذاريات",
    52: "At-Tur / الطور",
    53: "An-Najm / النجم",
    54: "Al-Qamar / القمر",
    55: "Ar-Rahman / الرحمن",
    56: "Al-Waqi'ah / الواقعة",
    57: "Al-Hadid / الحديد",
    58: "Al-Mujadilah / المجادلة",
    59: "Al-Hashr / الحشر",
    60: "Al-Mumtahanah / الممتحنة",
    61: "As-Saff / الصف",
    62: "Al-Jumu'ah / الجمعة",
    63: "Al-Munafiqun / المنافقون",
    64: "At-Taghabun / التغابن",
    65: "At-Talaq / الطلاق",
    66: "At-Tahrim / التحريم",
    67: "Al-Mulk / الملك",
    68: "Al-Qalam / القلم",
    69: "Al-Haqqah / الحاقة",
    70: "Al-Ma'arij / المعارج",
    71: "Nuh / نوح",
    72: "Al-Jinn / الجن",
    73: "Al-Muzzammil / المزمل",
    74: "Al-Muddaththir / المدثر",
    75: "Al-Qiyamah / القيامة",
    76: "Al-Insan / الإنسان",
    77: "Al-Mursalat / المرسلات",
    78: "An-Naba / النبأ",
    79: "An-Nazi'at / النازعات",
    80: "'Abasa / عبس",
    81: "At-Takwir / التكوير",
    82: "Al-Infitar / الانفطار",
    83: "Al-Mutaffifin / المطففين",
    84: "Al-Inshiqaq / الانشقاق",
    85: "Al-Buruj / البروج",
    86: "At-Tariq / الطارق",
    87: "Al-A'la / الأعلى",
    88: "Al-Ghashiyah / الغاشية",
    89: "Al-Fajr / الفجر",
    90: "Al-Balad / البلد",
    91: "Ash-Shams / الشمس",
    92: "Al-Layl / الليل",
    93: "Ad-Duha / الضحى",
    94: "Ash-Sharh / الشرح",
    95: "At-Tin / التين",
    96: "Al-'Alaq / العلق",
    97: "Al-Qadr / القدر",
    98: "Al-Bayyinah / البينة",
    99: "Az-Zalzalah / الزلزلة",
    100: "Al-'Adiyat / العاديات",
    101: "Al-Qari'ah / القارعة",
    102: "At-Takathur / التكاثر",
    103: "Al-'Asr / العصر",
    104: "Al-Humazah / الهمزة",
    105: "Al-Fil / الفيل",
    106: "Quraysh / قريش",
    107: "Al-Ma'un / الماعون",
    108: "Al-Kawthar / الكوثر",
    109: "Al-Kafirun / الكافرون",
    110: "An-Nasr / النصر",
    111: "Al-Masad / المسد",
    112: "Al-Ikhlas / الإخلاص",
    113: "Al-Falaq / الفلق",
    114: "An-Nas / الناس",
}


def surah_name(surah: int) -> str:
    return SURAH_NAMES.get(int(surah), f"Surah {surah}")


def normalize_arabic(text: str) -> str:
    text = ARABIC_DIACRITICS.sub("", text)
    text = text.replace("ـ", "")
    text = text.replace("أ", "ا").replace("إ", "ا").replace("آ", "ا")
    text = text.replace("ى", "ي").replace("ة", "ه")
    text = re.sub(r"[^\w\s\u0600-\u06FF]", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def connect(db_path: Path = QURAN_DB) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    return conn


def init_db(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS ayat (
            surah INTEGER NOT NULL,
            ayah INTEGER NOT NULL,
            text TEXT NOT NULL,
            normalized TEXT NOT NULL,
            PRIMARY KEY (surah, ayah)
        );

        CREATE VIRTUAL TABLE IF NOT EXISTS ayat_fts
        USING fts5(ref, text, normalized);
        """
    )
    conn.commit()


def load_json(path: Path = QURAN_JSON) -> list[Ayah]:
    # The canonical corpus is unnumbered Arabic text, paired by line with the
    # separate reference file. JSON remains a read-only upgrade fallback.
    corpus_path = DATA_DIR / "quran_arabic_plain.txt"
    references_path = DATA_DIR / "quran_arabic_references.txt"
    if corpus_path.exists() and references_path.exists():
        texts = [line.strip() for line in corpus_path.read_text(encoding="utf-8").splitlines() if line.strip()]
        refs = [line.strip() for line in references_path.read_text(encoding="utf-8").splitlines() if line.strip()]
        if len(texts) != len(refs):
            raise ValueError(f"Qur’an corpus/reference row mismatch: {len(texts)} verses and {len(refs)} references")
        ayat = []
        for ref, text in zip(refs, texts):
            parts = ref.split("|", 1)
            if len(parts) != 2 or not all(part.isdigit() for part in parts):
                raise ValueError(f"Invalid Qur’an reference row: {ref}")
            ayat.append(Ayah(int(parts[0]), int(parts[1]), text))
        return ayat
    if not path.exists():
        return []
    raw = json.loads(path.read_text(encoding="utf-8"))
    ayat: list[Ayah] = []
    for item in raw:
        ayat.append(Ayah(int(item["surah"]), int(item["ayah"]), str(item["text"])))
    return ayat


def build_index(json_path: Path = QURAN_JSON, db_path: Path = QURAN_DB) -> int:
    ayat = load_json(json_path)
    conn = connect(db_path)
    init_db(conn)
    with conn:
        conn.execute("DELETE FROM ayat")
        conn.execute("DELETE FROM ayat_fts")
        for verse in ayat:
            normalized = normalize_arabic(verse.text)
            conn.execute(
                "INSERT INTO ayat (surah, ayah, text, normalized) VALUES (?, ?, ?, ?)",
                (verse.surah, verse.ayah, verse.text, normalized),
            )
            conn.execute(
                "INSERT INTO ayat_fts (ref, text, normalized) VALUES (?, ?, ?)",
                (verse.ref, verse.text, normalized),
            )
    conn.close()
    return len(ayat)


def get_ayah(ref: str, db_path: Path = QURAN_DB) -> Ayah | None:
    surah_s, ayah_s = ref.split(":", 1)
    conn = connect(db_path)
    init_db(conn)
    row = conn.execute(
        "SELECT surah, ayah, text FROM ayat WHERE surah = ? AND ayah = ?",
        (int(surah_s), int(ayah_s)),
    ).fetchone()
    conn.close()
    if not row:
        return None
    return Ayah(row["surah"], row["ayah"], row["text"])


def list_all_ayat(db_path: Path = QURAN_DB) -> list[Ayah]:
    conn = connect(db_path)
    init_db(conn)
    rows = conn.execute(
        """
        SELECT surah, ayah, text
        FROM ayat
        ORDER BY surah, ayah
        """
    ).fetchall()
    conn.close()
    return [Ayah(row["surah"], row["ayah"], row["text"]) for row in rows]


def search_ayat(query: str, limit: int = 12, db_path: Path = QURAN_DB) -> list[Ayah]:
    # Resolve explicit citations before text search so `2:255` cannot be
    # interpreted as two unrelated FTS tokens and return an arbitrary ayah.
    refs = re.findall(r"(?<!\d)(\d{1,3})\s*[:.]\s*(\d{1,3})(?:\s*[-–]\s*(\d{1,3}))?(?!\d)", query)
    normalized_query = normalize_arabic(query)
    for surah, title in SURAH_NAMES.items():
        for alias in title.split("/"):
            name = normalize_arabic(alias)
            if not name:
                continue
            match = re.search(
                rf"(?<!\w){re.escape(name)}\s+(?:(\d{{1,3}})\s+)?(\d{{1,3}})(?:\s*[-–]\s*(\d{{1,3}}))?(?!\d)",
                normalized_query,
            )
            if match:
                first = match.group(2)
                last = match.group(3) or first
                refs.append((str(surah), first, last))
    if refs:
        conn = connect(db_path)
        init_db(conn)
        found: list[Ayah] = []
        for surah_s, first_s, last_s in refs:
            surah, first = int(surah_s), int(first_s)
            last = int(last_s or first_s)
            if not (1 <= surah <= 114 and 1 <= first <= last <= 286):
                continue
            rows = conn.execute(
                "SELECT surah, ayah, text FROM ayat WHERE surah = ? AND ayah BETWEEN ? AND ? ORDER BY ayah LIMIT 101",
                (surah, first, min(last, first + 100)),
            ).fetchall()
            found.extend(Ayah(row["surah"], row["ayah"], row["text"]) for row in rows)
        conn.close()
        if found:
            return found[:limit]

    normalized = normalize_arabic(query)
    if not normalized:
        return []

    # Citation words and numbers do not belong in the Arabic text index.
    terms = [term for term in normalized.split() if len(term) > 1 and re.search(r"[\u0600-\u06ff]", term)]
    if not terms:
        return []
    match_query = " OR ".join('"' + term.replace('"', '""') + '"' for term in terms)

    conn = connect(db_path)
    init_db(conn)
    try:
        rows = conn.execute(
            """
        SELECT a.surah, a.ayah, a.text
        FROM ayat_fts f
        JOIN ayat a ON f.ref = printf('%d:%d', a.surah, a.ayah)
        WHERE ayat_fts MATCH ?
        ORDER BY bm25(ayat_fts), a.surah, a.ayah
        LIMIT ?
        """,
            (match_query, limit),
        ).fetchall()
    except sqlite3.OperationalError:
        rows = []

    if not rows:
        like_term = "%" + terms[0] + "%"
        rows = conn.execute(
            """
            SELECT surah, ayah, text
            FROM ayat
            WHERE normalized LIKE ?
            ORDER BY surah, ayah
            LIMIT ?
            """,
            (like_term, limit),
        ).fetchall()
    conn.close()
    return [Ayah(row["surah"], row["ayah"], row["text"]) for row in rows]


def format_ayat(ayat: list[Ayah]) -> str:
    if not ayat:
        return "No relevant ayat found in the local index."
    return "\n".join(f"- {verse.ref} {verse.text}" for verse in ayat)
