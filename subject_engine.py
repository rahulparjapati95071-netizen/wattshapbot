"""Automatic CBSE Class 10 subject detection, question profiling, and subject-specific prompt templates."""

from __future__ import annotations

from dataclasses import dataclass
import re

from coach_formatter import days_until_board_exam


@dataclass(frozen=True)
class QuestionClassification:
    """Structured classification of a CBSE Class 10 student query."""

    subject: str
    sub_discipline: str = ""
    chapter: str = ""
    topic: str = ""
    question_type: str = "explanation"
    marks: int | None = None
    estimated_marks: int = 3
    language: str = "English"
    confidence: str = "high"
    needs_clarification: bool = False
    clarification_message: str = ""


_DEVANAGARI_RE = re.compile(r"[\u0900-\u097F]")
_MARKS_RE = re.compile(r"\b([1-5])\s*(?:m|mark|marks)\b", re.IGNORECASE)

_HINDI_MEDIUM_REQUEST_RE = re.compile(
    r"\b(?:in\s+hindi|hindi\s+(?:mein|me|medium)|explain\s+in\s+hindi|translate\s+(?:into|to)\s+hindi)\b"
    r"|हिंदी\s*में",
    re.IGNORECASE,
)
_ENGLISH_MEDIUM_REQUEST_RE = re.compile(
    r"\b(?:in\s+english|english\s+(?:mein|me|medium)|translate\s+(?:into|to)\s+english)\b",
    re.IGNORECASE,
)

# Weighted keyword profiles: (subject, sub_discipline, keywords)
_DISCIPLINE_PROFILES: list[tuple[str, str, tuple[str, ...]]] = [
    (
        "Mathematics Standard",
        "Geometry",
        (
            "parallelogram", "triangle", "triangles", "bpt", "thales", "congruent",
            "congruence", "similar", "similarity", "circle", "tangent", "chord",
            "secant", "quadrilateral", "bisector", "perpendicular", "collinear",
            "prove that", "given figure", "∠", "△", "∥", "⊥", "≅",
        ),
    ),
    (
        "Mathematics Standard",
        "Trigonometry",
        (
            "trigonometry", "trigonometric", "sin", "cos", "tan", "cosec", "sec", "cot",
            "angle of elevation", "angle of depression", "heights and distances",
            "sin²", "cos²", "tan²", "sin^2", "cos^2",
        ),
    ),
    (
        "Mathematics Standard",
        "Coordinate Geometry",
        (
            "distance formula", "section formula", "midpoint", "coordinates", "collinear points",
            "cartesian", "x-axis", "y-axis", "equidistant",
        ),
    ),
    (
        "Mathematics Standard",
        "Mensuration",
        (
            "surface area", "volume", "frustum", "hemisphere", "cylinder", "cone", "sphere",
            "sector", "segment of a circle", "arc length", "area related to circles",
            "tsa", "csa", "lsa",
        ),
    ),
    (
        "Mathematics Standard",
        "Statistics & Probability",
        (
            "mean", "median", "mode", "frequency", "cumulative frequency", "modal class",
            "probability", "dice", "deck of cards", "coin tossed", "outcomes",
        ),
    ),
    (
        "Mathematics Standard",
        "Algebra & Number Systems",
        (
            "quadratic", "discriminant", "roots", "polynomial", "zeros", "zeroes",
            "arithmetic progression", "ap ", "nth term", "common difference",
            "linear equations", "pair of linear", "elimination", "substitution",
            "cross multiplication", "hcf", "lcm", "euclid", "irrational", "prime factor",
            "fundamental theorem of arithmetic", "factorise", "factorize", "solve for x",
        ),
    ),
    (
        "Science",
        "Physics",
        (
            "ohm", "ohms", "resistance", "resistivity", "current", "voltage", "potential difference",
            "volt", "ampere", "watt", "kilowatt", "kwh", "joule", "heating effect",
            "series", "parallel circuit", "magnetic field", "solenoid", "electromagnet",
            "fleming", "mirror", "lens", "focal length", "concave", "convex", "refraction",
            "reflection", "refractive index", "snell", "dioptre", "prism", "dispersion",
            "myopia", "hypermetropia", "presbyopia", "human eye", "power of lens",
            "velocity", "acceleration", "circuit",
        ),
    ),
    (
        "Science",
        "Chemistry",
        (
            "chemical reaction", "chemical equation", "balanced equation", "balancing",
            "oxidation", "reduction", "redox", "displacement", "double displacement",
            "decomposition", "combination", "precipitation", "endothermic", "exothermic",
            "acid", "base", "alkali", "salt", "ph ", "litmus", "neutralisation",
            "neutralization", "bleaching powder", "baking soda", "washing soda",
            "plaster of paris", "chlor-alkali", "metal", "non-metal", "reactivity series",
            "ionic", "alloy", "corrosion", "rusting", "carbon", "covalent", "homologous",
            "isomer", "functional group", "alkane", "alkene", "alkyne", "ethanol",
            "ethanoic", "esterification", "saponification", "micelle", "soaps",
            "mg", "hcl", "naoh", "h2so4", "caco3", "fe2o3", "cuo", "nacl", "co2", "h2o",
        ),
    ),
    (
        "Science",
        "Biology",
        (
            "photosynthesis", "nutrition", "autotrophic", "heterotrophic", "digestion",
            "salivary amylase", "pepsin", "trypsin", "bile", "villi", "respiration",
            "aerobic", "anaerobic", "pyruvate", "alveoli", "atp", "transportation",
            "human heart", "double circulation", "xylem", "phloem", "transpiration",
            "excretion", "nephron", "kidney", "urine", "control and coordination",
            "neuron", "reflex arc", "synapse", "auxin", "gibberellin", "hormone",
            "insulin", "adrenaline", "thyroxine", "reproduction", "fission", "budding",
            "pollination", "fertilisation", "fertilization", "placenta", "menstruation",
            "heredity", "mendel", "dominant", "recessive", "dihybrid", "monohybrid",
            "sex determination", "ecosystem", "food chain", "trophic level", "ozone",
            "biological magnification", "chlorophyll", "stomata",
        ),
    ),
    (
        "Social Science",
        "History",
        (
            "nationalism in europe", "nationalism in india", "french revolution",
            "treaty of vienna", "napoleon", "giuseppe mazzini", "garibaldi", "cavour",
            "bismarck", "german unification", "unification of italy", "balkan",
            "marianne", "germania", "non-cooperation", "civil disobedience",
            "khilafat", "rowlatt", "jallianwala", "dandi", "salt march", "gandhi",
            "poona pact", "simon commission", "swaraj", "print culture", "gutenberg",
            "making of a global world", "silk route", "bretton woods", "corn laws",
            "world war", "1848", "1919", "1930", "1942",
        ),
    ),
    (
        "Social Science",
        "Geography",
        (
            "alluvial soil", "black soil", "regur", "laterite", "arid soil", "soil erosion",
            "resource", "resources and development", "agenda 21", "rio de janeiro",
            "forest and wildlife", "biodiversity", "project tiger", "water resources",
            "multi-purpose", "dam", "rainwater harvesting", "agriculture", "kharif",
            "rabi", "zaid", "cropping", "green revolution", "minerals", "ferrous",
            "bauxite", "iron ore", "coal", "petroleum", "manufacturing industries",
            "lifelines of national economy", "golden quadrilateral", "map", "locate and label",
        ),
    ),
    (
        "Social Science",
        "Political Science",
        (
            "power sharing", "belgium", "sri lanka", "majoritarianism", "federalism",
            "decentralisation", "decentralization", "panchayati raj", "union list",
            "state list", "concurrent list", "gender", "religion and caste",
            "secularism", "communalism", "political parties", "national party",
            "regional party", "outcomes of democracy", "accountable", "transparency",
            "coalition", "constitution", "lok sabha", "rajya sabha",
        ),
    ),
    (
        "Social Science",
        "Economics",
        (
            "development", "per capita income", "hdi", "human development index",
            "bmi", "infant mortality", "sustainability", "sectors of the indian economy",
            "primary sector", "secondary sector", "tertiary sector", "gdp",
            "mgnrega", "disguised unemployment", "organised", "unorganised",
            "money and credit", "double coincidence of wants", "barter", "cheque",
            "collateral", "terms of credit", "formal sector", "informal sector",
            "shg", "self help group", "rbi", "globalisation", "mnc", "wto",
            "liberalisation", "foreign trade", "investment",
        ),
    ),
    (
        "English",
        "Literature",
        (
            "first flight", "footprints without feet", "lencho", "a letter to god",
            "nelson mandela", "long walk to freedom", "his first flight", "black aeroplane",
            "anne frank", "glimpses of india", "mijbil", "valli", "madam rides the bus",
            "sermon at benares", "kisa gotami", "the proposal", "lomov", "natalya",
            "dust of snow", "fire and ice", "tiger in the zoo", "amanda", "ball poem",
            "the trees", "fog", "custard the dragon", "for anne gregory",
            "triumph of surgery", "tricki", "thief's story", "hari singh", "anil",
            "ausable", "horace danby", "griffin", "ebright", "matilda", "the necklace",
            "bholi", "book that saved the earth",
        ),
    ),
    (
        "English",
        "Grammar",
        (
            "tense", "tenses", "modal", "modals", "determiner", "determiners",
            "reported speech", "indirect speech", "direct speech", "subject-verb concord",
            "subject verb agreement", "error correction", "editing", "omission",
            "gap filling", "passive voice", "clause",
        ),
    ),
    (
        "English",
        "Writing Skills",
        (
            "formal letter", "letter to the editor", "complaint letter", "enquiry letter",
            "placing an order", "analytical paragraph", "unseen passage", "comprehension",
        ),
    ),
    (
        "Hindi",
        "साहित्य (Literature)",
        (
            "क्षितिज", "कृतिका", "स्पर्श", "संचयन", "kshitij", "kritika", "sparsh", "sanchayan",
            "सूरदास", "तुलसीदास", "राम-लक्ष्मण-परशुराम", "देव", "जयशंकर प्रसाद", "आत्मकथ्य",
            "निराला", "उत्साह", "अट नहीं रही", "नागार्जुन", "फसल", "मंगलेश डबराल",
            "संगतकार", "नेताजी का चश्मा", "बालगोबिन भगत", "लखनवी अंदाज़", "एक कहानी यह भी",
            "नौबतखाने में इबादत", "संस्कृति", "माता का अँचल", "साना-साना हाथ जोड़ि",
            "मैं क्यों लिखता हूँ", "कबीर", "मीरा", "मैथिलीशरण गुप्त", "पंत", "प्रेमचंद",
            "बड़े भाई साहब", "डायरी का एक पन्ना", "तताँरा-वामीरो", "हरिहर काका",
            "सपनों के-से दिन", "टोपी शुक्ला", "गद्यांश", "पद्यांश",
        ),
    ),
    (
        "Hindi",
        "व्याकरण (Grammar)",
        (
            "रचना के आधार पर वाक्य", "वाक्य भेद", "वाच्य", "पद परिचय", "अलंकार",
            "समास", "मुहावरे", "पदबंध", "रस", "संधि", "उपसर्ग", "प्रत्यय",
            "ras", "samas", "alankar", "pad parichay", "vakya bhed", "vachya", "padbandh",
        ),
    ),
    (
        "Hindi",
        "लेखन (Writing Skills)",
        (
            "अनुच्छेद लेखन", "पत्र लेखन", "औपचारिक पत्र", "अनौपचारिक पत्र",
            "स्ववृत्त लेखन", "ई-मेल लेखन", "विज्ञापन लेखन", "संदेश लेखन",
            "सूचना लेखन", "लघुकथा लेखन", "अपठित गद्यांश", "अपठित पद्यांश",
        ),
    ),
    (
        "Information Technology",
        "IT 402",
        (
            "it 402", "information technology", "digital documentation", "libreoffice writer",
            "electronic spreadsheet", "libreoffice calc", "goal seek", "macros",
            "database management", "libreoffice base", "primary key", "foreign key",
            "sql", "select query", "employability skills", "self-management",
            "entrepreneurial skills", "green skills",
        ),
    ),
    (
        "Computer Applications",
        "Code 165",
        (
            "computer applications", "html", "css", "cyber ethics", "netiquette",
            "plagiarism", "software license", "open source", "networking", "tcp/ip",
            "http", "ftp", "e-commerce", "digital divide",
        ),
    ),
    (
        "Sanskrit",
        "शेमुषी / व्याकरण",
        (
            "sanskrit", "संस्कृत", "शेमुषी", "shemushi", "सन्धि", "श्लोक", "अन्वय", "प्रत्ययः",
        ),
    ),
]

_CHAPTER_HINTS: list[tuple[str, tuple[str, ...]]] = [
    ("Real Numbers", ("euclid", "hcf", "lcm", "irrational", "fundamental theorem of arithmetic")),
    ("Polynomials", ("polynomial", "zeros", "zeroes", "alpha + beta")),
    ("Pair of Linear Equations in Two Variables", ("linear equation", "pair of linear", "consistent", "inconsistent")),
    ("Quadratic Equations", ("quadratic", "discriminant", "nature of roots", "b^2 - 4ac", "b² - 4ac")),
    ("Arithmetic Progressions", ("arithmetic progression", "nth term", "common difference", "sum of first n")),
    ("Triangles", ("bpt", "thales", "similar", "parallelogram", "△", "triangle")),
    ("Coordinate Geometry", ("distance formula", "section formula", "midpoint", "equidistant")),
    ("Introduction to Trigonometry", ("sin", "cos", "tan", "cosec", "sec", "cot", "trigonometric")),
    ("Some Applications of Trigonometry", ("angle of elevation", "angle of depression", "heights and distances")),
    ("Circles", ("tangent", "secant", "chord", "circle")),
    ("Areas Related to Circles", ("sector", "segment of a circle", "arc length")),
    ("Surface Areas and Volumes", ("surface area", "volume", "frustum", "cylinder", "cone", "hemisphere")),
    ("Statistics", ("mean", "median", "mode", "modal class", "cumulative frequency")),
    ("Probability", ("probability", "dice", "deck of cards", "coin")),
    ("Chemical Reactions and Equations", ("chemical reaction", "balanced equation", "redox", "displacement", "corrosion")),
    ("Acids, Bases and Salts", ("acid", "base", "salt", "ph ", "baking soda", "bleaching powder", "plaster of paris")),
    ("Metals and Non-metals", ("metal", "non-metal", "reactivity series", "ionic", "alloy")),
    ("Carbon and its Compounds", ("carbon", "covalent", "homologous", "ethanol", "ethanoic", "esterification", "soap")),
    ("Life Processes", ("life process", "photosynthesis", "nutrition", "respiration", "pyruvate", "heart", "nephron", "excretion")),
    ("Control and Coordination", ("neuron", "reflex", "synapse", "hormone", "auxin", "insulin", "adrenaline")),
    ("How do Organisms Reproduce?", ("reproduction", "fission", "budding", "pollination", "placenta")),
    ("Heredity", ("heredity", "mendel", "dominant", "recessive", "sex determination")),
    ("Light - Reflection and Refraction", ("mirror", "lens", "focal length", "refractive index", "snell", "dioptre")),
    ("The Human Eye and the Colourful World", ("human eye", "myopia", "hypermetropia", "prism", "dispersion")),
    ("Electricity", ("ohm", "resistance", "resistivity", "current", "voltage", "watt", "kwh", "circuit")),
    ("Magnetic Effects of Electric Current", ("magnetic field", "solenoid", "fleming", "electromagnet")),
    ("Our Environment", ("ecosystem", "food chain", "trophic", "ozone", "biological magnification")),
    ("The Rise of Nationalism in Europe", ("nationalism in europe", "treaty of vienna", "mazzini", "bismarck", "marianne", "germania")),
    ("Nationalism in India", ("nationalism in india", "non-cooperation", "civil disobedience", "jallianwala", "dandi", "poona pact")),
]

_MISSING_FIGURE_PHRASES = (
    "in the given figure",
    "in the adjoining figure",
    "in the figure",
    "from the figure",
    "from the given figure",
    "refer to the figure",
    "shown in the figure",
    "given diagram",
    "adjoining diagram",
)

_AMBIGUOUS_TEXT_ONLY = {
    "solve", "solve it", "solve this", "explain", "explain this", "explain it",
    "answer", "answer this", "help me", "do this", "check this", "what is this",
    "important questions", "notes", "summary",
}


def _word_match(text_low: str, kw: str) -> bool:
    if len(kw) <= 3 and kw.isalpha():
        return bool(re.search(rf"\b{re.escape(kw)}\b", text_low))
    return kw in text_low


def detect_language(question: str, reply_context: str = "") -> str:
    """Detect whether the response should be in Hindi or English."""
    q = (question or "").strip()
    if _HINDI_MEDIUM_REQUEST_RE.search(q):
        return "Hindi"
    if _ENGLISH_MEDIUM_REQUEST_RE.search(q):
        return "English"
    dev_count = len(_DEVANAGARI_RE.findall(q))
    if dev_count >= 4 or (dev_count >= 2 and dev_count >= len(q) * 0.15):
        return "Hindi"
    # If student asks a follow-up in Hindi or replied to a Hindi message with a Hindi cue
    if reply_context and len(_DEVANAGARI_RE.findall(reply_context)) >= 12 and dev_count >= 1:
        return "Hindi"
    return "English"


def detect_marks(question: str) -> int | None:
    """Extract explicit CBSE mark allocation (1..5) if present in the question."""
    m = _MARKS_RE.search(question or "")
    if m:
        return int(m.group(1))
    return None


def detect_question_type(question: str, subject: str, sub_discipline: str) -> str:
    """Classify the CBSE question format/type."""
    q_low = (question or "").lower()
    if "assertion" in q_low and "reason" in q_low:
        return "assertion_reason"
    if "case study" in q_low or "case-based" in q_low or "case based" in q_low:
        return "case_based"
    if re.search(r"\b(mcq|multiple choice|choose the correct|which of the following)\b", q_low) or (
        "(a)" in q_low and "(b)" in q_low and "(c)" in q_low
    ):
        return "mcq"
    if "translate" in q_low or "अनुवाद" in q_low:
        return "translation"
    if "map" in q_low or "locate and label" in q_low:
        return "map"
    if "diagram" in q_low or "ray diagram" in q_low or "draw a labelled" in q_low or "draw labeled" in q_low:
        return "diagram"
    if sub_discipline in {"Grammar", "व्याकरण (Grammar)"} or any(
        w in q_low for w in ("correct the sentence", "change into indirect", "reported speech", "pad parichay", "अलंकार", "समास", "वाच्य")
    ):
        return "grammar"
    if sub_discipline in {"Writing Skills", "लेखन (Writing Skills)"} or (
        sub_discipline not in {"Literature", "साहित्य (Literature)"}
        and any(w in q_low for w in ("write a formal letter", "write a letter to", "analytical paragraph", "पत्र लिख", "अनुच्छेद लिख", "विज्ञापन", "संदेश"))
    ):
        return "writing"
    if any(w in q_low for w in ("prove that", "show that", "verify that", "सिद्ध कीजिए", "hence prove")):
        return "proof"
    if any(
        w in q_low
        for w in (
            "calculate", "find the value", "find the", "find ", "how much", "how many",
            "evaluate", "solve for", "solve the", "factorise", "factorize", "determine the",
        )
    ):
        if subject in {"Mathematics Standard", "Science"}:
            return "numerical"
    if re.search(r"\b(define|what is meant by|what do you mean by|definition of)\b", q_low):
        return "definition"
    if sub_discipline in {"Literature", "साहित्य (Literature)"}:
        return "literature"
    marks = detect_marks(question)
    if marks and marks <= 2:
        return "short_answer"
    if marks and marks >= 5:
        return "long_answer"
    return "explanation"


def _estimate_marks(q_type: str, explicit_marks: int | None) -> int:
    if explicit_marks is not None:
        return explicit_marks
    if q_type in {"mcq", "definition", "translation", "grammar", "short_answer"}:
        return 2
    if q_type in {"case_based", "writing", "long_answer", "proof"}:
        return 4
    return 3


def check_geometry_completeness(
    question: str,
    reply_context: str = "",
    has_media: bool = False,
) -> str | None:
    """Return a clarification message if a text-only geometry problem lacks its required figure/point definitions."""
    if has_media:
        return None
    combined = f"{reply_context}\n{question}".strip()
    low = combined.lower()

    # Only check geometry/proof-style problems
    is_geom = any(
        kw in low
        for kw in ("parallelogram", "triangle", "circle", "tangent", "prove that", "bpt", "thales", "∥", "||", "∠", "△")
    )
    if not is_geom:
        return None

    # 1. Explicit reference to an unattached figure
    if any(phrase in low for phrase in _MISSING_FIGURE_PHRASES):
        return (
            "It looks like this geometry question refers to a figure (*\"in the given figure\"*), "
            "but no diagram image was attached.\n\n"
            "Please upload a clear photo of the diagram (or describe the exact line segments, "
            "intersections, and positions of every labeled point) so I can solve it accurately without guessing."
        )

    # 2. Check for undefined geometric points in a proof (e.g. "MNOP is a parallelogram and AB || MP. Prove that QC || PO")
    if "prove" in low:
        # Extract uppercase point sequences like MNOP, AB, MP, QC, PO, ABC
        tokens = re.findall(r"\b[A-Z]{2,5}\b", combined)
        # Ignore common acronyms / roman numerals / math abbreviations
        ignore = {"BPT", "RHS", "LHS", "SAS", "ASA", "SSS", "AAS", "CBSE", "NCERT", "MCQ", "PYQ", "II", "III", "IV"}
        geom_tokens = [t for t in tokens if t not in ignore]
        if len(geom_tokens) >= 2:
            # Known points anchored by shape declaration like "MNOP is a parallelogram" or "triangle ABC"
            anchored_points: set[str] = set()
            for m in re.finditer(
                r"\b(?i:parallelogram|triangle|quadrilateral|rectangle|square|rhombus|trapezium|polygon|circle)\s+([A-Z]{3,6})\b",
                combined,
            ):
                anchored_points.update(m.group(1))
            for m in re.finditer(
                r"\b([A-Z]{3,6})\s+(?i:is\s+a\s+(?:parallelogram|triangle|quadrilateral|rectangle|square|rhombus|trapezium))\b",
                combined,
            ):
                anchored_points.update(m.group(1))

            # Also treat points explicitly placed via "on side", "meets", "intersects", "produced", "mid-point", "bisector" as anchored
            placement_cue = bool(
                re.search(
                    r"\b(?:on\s+(?:sides?|lines?|segments?|rays?)|meets|intersects?|produced|extended|midpoint|mid-point|lies\s+on|passes\s+through|point\s+[A-Z]\s+on|respectively)\b",
                    low,
                )
            )
            if anchored_points and not placement_cue:
                all_points = {ch for tok in geom_tokens for ch in tok}
                unanchored = sorted(all_points - anchored_points)
                if len(unanchored) >= 2:
                    pts_str = ", ".join(unanchored)
                    return (
                        "I cannot prove this from the text alone because the diagram/point positions are missing.\n\n"
                        f"• *Defined shape points:* {', '.join(sorted(anchored_points))}\n"
                        f"• *Unspecified points:* {pts_str} (their positions, collinearity, and intersection lines are not stated)\n\n"
                        "Please upload the diagram photo or specify which lines/sides points "
                        f"{pts_str} lie on so I can write a valid step-by-step proof."
                    )
    return None


def detect_question_profile(
    question: str,
    reply_context: str = "",
    has_media: bool = False,
) -> QuestionClassification:
    """Detect CBSE Class 10 subject, sub-discipline, chapter, question type, marks, and ambiguity."""
    raw_q = (question or "").strip()
    low_q = raw_q.lower()
    combined = f"{raw_q} {reply_context[:1000]}".strip()
    low_combined = combined.lower()

    language = detect_language(raw_q, reply_context)
    marks = detect_marks(raw_q)

    # Purely underspecified text prompt with no media and no reply context
    stripped_alpha = re.sub(r"[^a-z0-9\u0900-\u097f\s]", "", low_q).strip()
    if not has_media and not (reply_context or "").strip():
        if stripped_alpha in _AMBIGUOUS_TEXT_ONLY or (
            re.match(r"^(?:chapter|ch|lesson|unit)\s*\d+$", stripped_alpha)
        ):
            return QuestionClassification(
                subject="General",
                language=language,
                confidence="low",
                needs_clarification=True,
                clarification_message=(
                    "Please share the complete question or mention the *subject and chapter* "
                    "(e.g., _Maths Chapter 6 BPT proof_, _Science Electricity Ohm's Law_, "
                    "or upload a clear photo of the question)."
                ),
            )

    # Check geometry diagram completeness for text-only proof questions
    missing_geom_msg = check_geometry_completeness(raw_q, reply_context, has_media=has_media)
    if missing_geom_msg:
        return QuestionClassification(
            subject="Mathematics Standard",
            sub_discipline="Geometry",
            chapter="Triangles",
            topic="Geometry Proof",
            question_type="proof",
            marks=marks,
            estimated_marks=marks or 4,
            language=language,
            confidence="high",
            needs_clarification=True,
            clarification_message=missing_geom_msg,
        )

    # Score against each subject/sub-discipline
    best_subject = ""
    best_sub = ""
    best_score = 0
    for subj, sub_disc, keywords in _DISCIPLINE_PROFILES:
        score = sum(1 for kw in keywords if _word_match(low_combined, kw))
        # Extra boost when Devanagari matches Hindi keywords
        if subj == "Hindi" and _DEVANAGARI_RE.search(raw_q):
            score += 1 if score > 0 else 0
        if score > best_score:
            best_score = score
            best_subject = subj
            best_sub = sub_disc

    # Additional math expression heuristic (equations with x, y, =, ^, √, numbers)
    if best_score == 0 and re.search(r"\b\d*x\s*[²^+\-=]|\bfind\s+x\b|\bsolve\s*:", low_q):
        best_subject = "Mathematics Standard"
        best_sub = "Algebra & Number Systems"
        best_score = 1

    # Additional Hindi fallback if mostly Devanagari and no SST/Science match
    if best_score == 0 and language == "Hindi":
        best_subject = "Hindi"
        best_sub = "सामान्य (General Hindi)"
        best_score = 1

    if best_score == 0:
        if has_media:
            best_subject = "Auto-Detect from Attached File"
            best_sub = ""
            confidence = "medium"
        else:
            best_subject = "General CBSE Class 10"
            best_sub = ""
            confidence = "low"
    else:
        confidence = "high" if best_score >= 2 else "medium"

    chapter = ""
    for chap_name, chap_kws in _CHAPTER_HINTS:
        if any(_word_match(low_combined, kw) for kw in chap_kws):
            chapter = chap_name
            break

    q_type = detect_question_type(raw_q, best_subject, best_sub)
    est_marks = _estimate_marks(q_type, marks)

    return QuestionClassification(
        subject=best_subject,
        sub_discipline=best_sub,
        chapter=chapter,
        topic=raw_q[:80],
        question_type=q_type,
        marks=marks,
        estimated_marks=est_marks,
        language=language,
        confidence=confidence,
    )


def _subject_template_instructions(profile: QuestionClassification) -> str:
    """Return subject- and sub-discipline-specific NCERT response structure & accuracy rules."""
    subj = profile.subject
    sub = profile.sub_discipline
    q_type = profile.question_type

    if subj == "Mathematics Standard":
        geom_extra = ""
        if sub == "Geometry" or q_type == "proof":
            geom_extra = (
                "\nGeometry Proof Rules:\n"
                "- Identify ONLY the given points, lines, parallel lines, equal sides/angles, and triangles.\n"
                "- Never assume an unproven relationship, never invent point positions, and never jump to the conclusion.\n"
                "- Use the converse of a theorem (e.g., Converse of BPT) ONLY when its exact ratio/angle condition is already proved.\n"
                "- Internally verify: (1) all given conditions, (2) point positions on lines/segments, "
                "(3) correct triangle selection, (4) theorem applicability, (5) equivalent equations, "
                "(6) correct ratios, (7) conclusion established, (8) zero unsupported assumptions.\n"
                "- If any point position or diagram detail needed for the proof is missing, DO NOT fabricate a proof—state what is missing.\n"
            )
        return (
            "Subject Structure — Mathematics Standard:\n"
            "Use clean sections as relevant (omit inapplicable ones, never leave empty sections):\n"
            "1. *Given / Question*\n"
            "2. *To Find / To Prove*\n"
            "3. *Theorem / Formula Used*\n"
            "4. *Step-by-Step Solution* (numbered steps with clear mathematical justification)\n"
            "5. *Final Answer*\n"
            "6. *Verification* (brief check when helpful)\n"
            "7. *Exam Tip*\n"
            f"{geom_extra}"
        )

    if subj == "Science":
        if sub == "Physics":
            return (
                "Subject Structure — Science (Physics):\n"
                "For numericals, use: *Given*, *To Find*, *Formula*, *Substitution*, *Calculation*, "
                "*Final Answer* (with correct SI unit), and *Exam Tip*.\n"
                "For conceptual/ray-diagram questions, state the law/principle, clear explanation, sign convention/ray rules, and *Exam Tip*."
            )
        if sub == "Chemistry":
            return (
                "Subject Structure — Science (Chemistry):\n"
                "Include balanced chemical equation(s) with exact chemical formulas, subscripts (H₂O, CO₂, H₂SO₄), "
                "state/conditions above or beside the arrow (→), reaction type, reactants & products, key observation, and *Exam Tip*. "
                "Explain why the reaction occurs when relevant."
            )
        if sub == "Biology":
            return (
                "Subject Structure — Science (Biology):\n"
                "Use *Definition*, *Explanation / Mechanism*, *Key Functions*, diagram labels/sketch guidance (if asked, never invent structures), "
                "and *Exam-Important Points*. Follow NCERT Class 10 strictly (e.g., Life Processes = Nutrition, Respiration, "
                "Transportation, Excretion as maintenance processes; pyruvate 3-carbon pathway for respiration without inventing '38 ATP')."
            )
        return (
            "Subject Structure — Science:\n"
            "Identify Physics, Chemistry, or Biology clearly; include formulas/balanced equations, SI units, "
            "step-by-step reasoning, and an *Exam Tip*."
        )

    if subj == "Social Science":
        if sub == "History":
            return (
                "Subject Structure — Social Science (History):\n"
                "Organize concisely using relevant sections (*Introduction*, *Background / Causes*, "
                "*Key Events & Timeline*, *Important Personalities*, *Consequences & Significance*, *Conclusion*). "
                "Never invent historical dates or events."
            )
        if sub == "Geography":
            return (
                "Subject Structure — Social Science (Geography):\n"
                "Use *Definition*, *Explanation*, *Types / Classification*, *Key Features*, *Examples*, "
                "*Importance*, and *Map Reference* (when relevant)."
            )
        if sub == "Political Science":
            return (
                "Subject Structure — Social Science (Political Science):\n"
                "Use *Definition*, *Explanation*, *Key Features*, *Examples / Comparison*, *Importance*, and *Conclusion*."
            )
        if sub == "Economics":
            return (
                "Subject Structure — Social Science (Economics):\n"
                "Use *Definition*, *Simple Explanation*, *Key Concepts*, *Examples / Comparison*, and *Conclusion*."
            )
        return (
            "Subject Structure — Social Science:\n"
            "Provide crisp, accurate CBSE marking-scheme points with dates/examples/map notes as relevant."
        )

    if subj == "English":
        if q_type == "grammar":
            return (
                "Subject Structure — English (Grammar):\n"
                "Use: *Correct Answer*, *Grammar Rule*, *Explanation*, and *Example*. Keep it crisp."
            )
        if q_type == "writing":
            return (
                "Subject Structure — English (Writing Skills):\n"
                "Follow the exact CBSE Class 10 writing format (Sender's address, Date, Receiver, Subject, Salutation, Body, Sign-off for letters; "
                "or structured single-paragraph data analysis for Analytical Paragraph) within CBSE word limits, without filler intro."
            )
        return (
            "Subject Structure — English (Literature / Reading):\n"
            "Use: *Direct Answer*, *Explanation*, *Textual Evidence / Reference*, and *Theme / Character Connection* (when relevant). Avoid filler introductions."
        )

    if subj == "Hindi":
        return (
            "Subject Structure — Hindi (हिंदी):\n"
            "उत्तर शुद्ध, स्वाभाविक देवनागरी हिंदी में दें। सही मात्रा, संयुक्त अक्षर और विराम चिह्न (।) का प्रयोग करें।\n"
            "• साहित्य: सीधा उत्तर, मुख्य भाव/व्याख्या, पाठ/कविता संदर्भ।\n"
            "• व्याकरण: नियम, सही उत्तर, संक्षिप्त स्पष्टीकरण और उदाहरण।\n"
            "• लेखन (पत्र/अनुच्छेद/विज्ञापन/संदेश): CBSE कक्षा 10 के सही प्रारूप का पालन करें।\n"
            "हिंदी और अंग्रेज़ी को अनावश्यक रूप से न मिलाएँ (Hinglish का प्रयोग न करें)।"
        )

    if subj in {"Information Technology", "Computer Applications"}:
        return (
            f"Subject Structure — {subj}:\n"
            "Give a direct CBSE textbook definition, exact steps/commands/SQL/HTML syntax in `code` ticks where relevant, "
            "an example, and a short *Exam Tip*."
        )

    return (
        "First automatically identify the exact CBSE Class 10 subject (Mathematics, Physics, Chemistry, Biology, "
        "History, Geography, Political Science, Economics, English, Hindi, IT, or CA) from the question/image, "
        "and apply that subject's NCERT structure cleanly."
    )


def _marks_depth_instruction(profile: QuestionClassification) -> str:
    m = profile.marks or profile.estimated_marks
    if m <= 1:
        return "Depth: 1-mark CBSE style — direct, precise answer without padding."
    if m == 2:
        return "Depth: 2-mark CBSE style — concise answer with 2 clear points or compact working."
    if m == 3:
        return "Depth: 3-mark CBSE style — 3 well-developed points or complete step-by-step working."
    if m == 4:
        return "Depth: 4-mark CBSE style — structured explanation or complete justified solution."
    return "Depth: 5-mark CBSE style — detailed structured points with conclusion/verification."


def build_tutor_prompt(
    question: str,
    profile: QuestionClassification,
    reply_context: str = "",
    is_media: bool = False,
    media_desc: str = "",
) -> str:
    """Build a subject-aware, accuracy-hardened CBSE Class 10 prompt for text or media."""
    lang_rule = (
        "Reply in pure, natural, grammatically accurate Hindi (Devanagari script only, no Hinglish)."
        if profile.language == "Hindi"
        else "Reply in clear, concise, student-friendly English (unless the student asks for Hindi)."
    )

    subject_line = f"Detected Subject: {profile.subject}"
    if profile.sub_discipline:
        subject_line += f" ({profile.sub_discipline})"
    if profile.chapter:
        subject_line += f" | Chapter: {profile.chapter}"
    subject_line += f" | Question Type: {profile.question_type}"

    trimmed_ctx = (reply_context or "").strip()[:3500]
    ctx_block = (
        f'\nReplied-to message context:\n"""\n{trimmed_ctx}\n"""\n'
        if trimmed_ctx
        else ""
    )

    media_instructions = ""
    if is_media:
        media_instructions = (
            f"\nAttached Media Inspection ({media_desc or 'image/document'}):\n"
            "1. Inspect the attached image/document carefully and extract the exact question.\n"
            "2. Identify the subject from the content (do NOT assume it is Mathematics unless it actually is).\n"
            "3. For diagrams/geometry figures: list ALL visible labeled points, parallel markers, angle markers, "
            "equal-side markers, and intersection points first. Distinguish clearly between visible facts and "
            "relationships you prove. NEVER infer geometric relationships from appearance alone and NEVER invent "
            "unreadable/missing labels.\n"
            "4. If the image is blurry, cropped, or missing critical labels needed to solve/prove the question, "
            "explicitly say what is unclear/missing and ask the student for a clearer image.\n"
        )

    formatting_rules = (
        "Telegram Formatting & Quality Rules:\n"
        "- Never return JSON. Never output raw LaTeX ($ or $$ or backslash commands like \\frac, \\text, \\parallel, \\triangle, \\angle, \\sqrt, \\cdot).\n"
        "- Never use ### headings, --- horizontal rules, or **double asterisks**.\n"
        "- Use *single asterisks* only for bold headings and key terms, • for bullet lists, numbered steps (1., 2., ...), "
        "plain fractions like AD/DB or (-b ± √(b² - 4ac))/(2a), and Unicode symbols (∥, △, ∠, ⊥, ≅, ², ³, √, ×, ÷, ±, °, θ, π, →, ∴, CO₂, H₂O).\n"
        "- Solve and verify EVERY step internally BEFORE writing your final answer. Never expose internal doubts or self-corrections "
        "(never write phrases like 'Wait, let us try again', 'Actually, let's use another method', 'Let me correct myself', or repeat steps).\n"
        "- Include only relevant non-empty sections."
    )

    days_left = days_until_board_exam()
    return (
        f"You are CBSE Class 10 AI Study Coach (2026-27 NCERT syllabus; {days_left} days to Boards).\n"
        f"{lang_rule}\n"
        f"{subject_line}\n"
        f"{_marks_depth_instruction(profile)}\n\n"
        f"{_subject_template_instructions(profile)}\n"
        f"{media_instructions}\n"
        f"{formatting_rules}\n"
        f"{ctx_block}\n"
        f"Student request: {question}"
    )
