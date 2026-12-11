"""Automatic CBSE Class 10 subject, sub-discipline, and chapter detection."""

from __future__ import annotations

import re

from image_research.types import SubjectChapterInfo
from pdf_templates import StudyDocument, detect_document_type, detect_sub_discipline, detect_subject

# Ordered chapter patterns: (subject, sub_discipline, canonical_chapter, keywords)
_CHAPTER_CATALOG: list[tuple[str, str, str, tuple[str, ...]]] = [
    # Mathematics
    ("Mathematics", "Number Systems", "Real Numbers", ("real number", "euclid", "fundamental theorem of arithmetic", "hcf", "lcm", "irrational")),
    ("Mathematics", "Algebra", "Polynomials", ("polynomial", "zeroes of a polynomial", "zeros of a polynomial", "cubic polynomial", "quadratic polynomial")),
    ("Mathematics", "Algebra", "Pair of Linear Equations in Two Variables", ("pair of linear", "linear equation", "consistent", "inconsistent", "substitution method", "elimination method")),
    ("Mathematics", "Algebra", "Quadratic Equations", ("quadratic equation", "discriminant", "sridharacharya", "nature of roots", "b^2 - 4ac")),
    ("Mathematics", "Algebra", "Arithmetic Progressions", ("arithmetic progression", "nth term", "common difference", "sum of n terms")),
    ("Mathematics", "Geometry", "Triangles", ("triangle", "triangles", "thales", "basic proportionality", "bpt", "similar triangles", "sas", "sss", "aa similarity")),
    ("Mathematics", "Coordinate Geometry", "Coordinate Geometry", ("coordinate geometry", "distance formula", "section formula", "midpoint formula", "cartesian")),
    ("Mathematics", "Trigonometry", "Introduction to Trigonometry", ("trigonometry", "trigonometric", "sin", "cos", "tan", "angle of elevation", "angle of depression", "heights and distances")),
    ("Mathematics", "Geometry", "Circles", ("circle", "circles", "tangent", "secant", "point of contact")),
    ("Mathematics", "Mensuration", "Areas Related to Circles", ("areas related to circles", "sector of a circle", "segment of a circle", "arc length")),
    ("Mathematics", "Mensuration", "Surface Areas and Volumes", ("surface area", "volume", "frustum", "hemisphere", "cylinder", "cone", "sphere", "mensuration")),
    ("Mathematics", "Statistics & Probability", "Statistics", ("statistics", "mean", "median", "mode", "ogive", "cumulative frequency", "histogram", "grouped data")),
    ("Mathematics", "Statistics & Probability", "Probability", ("probability", "sample space", "favourable outcome", "dice", "deck of cards", "coin")),

    # Science - Chemistry
    ("Science", "Chemistry", "Chemical Reactions and Equations", ("chemical reaction", "chemical equation", "balancing", "combination reaction", "decomposition", "displacement", "redox", "rancidity", "corrosion", "electrolysis of water")),
    ("Science", "Chemistry", "Acids, Bases and Salts", ("acid", "acids", "base", "bases", "salt", "salts", "ph scale", "litmus", "chlor-alkali", "baking soda", "washing soda", "bleaching powder", "plaster of paris")),
    ("Science", "Chemistry", "Metals and Non-metals", ("metal", "non-metal", "reactivity series", "ionic bond", "roasting", "calcination", "metallurgy", "alloy")),
    ("Science", "Chemistry", "Carbon and its Compounds", ("carbon", "covalent", "homologous", "functional group", "ethanol", "ethanoic", "esterification", "saponification", "micelle", "allotropes")),

    # Science - Biology
    ("Science", "Biology", "Life Processes", ("life process", "nutrition", "photosynthesis", "amoeba", "digestive", "respiration", "alveoli", "heart", "double circulation", "excretion", "nephron", "xylem", "phloem")),
    ("Science", "Biology", "Control and Coordination", ("control and coordination", "neuron", "reflex arc", "reflex action", "human brain", "synapse", "plant hormone", "auxin", "endocrine", "hormone")),
    ("Science", "Biology", "How do Organisms Reproduce?", ("reproduce", "reproduction", "binary fission", "budding", "vegetative propagation", "pollination", "flower", "fertilisation", "male reproductive", "female reproductive")),
    ("Science", "Biology", "Heredity", ("heredity", "mendel", "monohybrid", "dihybrid", "punnett", "sex determination", "dominant", "recessive", "trait")),
    ("Science", "Biology", "Our Environment", ("our environment", "ecosystem", "food chain", "food web", "trophic level", "ozone", "biological magnification")),

    # Science - Physics
    ("Science", "Physics", "Light – Reflection and Refraction", ("light", "reflection", "refraction", "concave mirror", "convex mirror", "concave lens", "convex lens", "snell", "refractive index", "ray diagram", "mirror formula", "lens formula")),
    ("Science", "Physics", "The Human Eye and the Colourful World", ("human eye", "myopia", "hypermetropia", "presbyopia", "prism", "dispersion", "refraction through prism", "scattering of light", "tyndall")),
    ("Science", "Physics", "Electricity", ("electricity", "ohm", "resistance", "resistivity", "series circuit", "parallel circuit", "electric circuit", "joule", "electric power", "heating effect")),
    ("Science", "Physics", "Magnetic Effects of Electric Current", ("magnetic", "electromagnet", "solenoid", "fleming", "magnetic field", "right-hand thumb", "domestic electric circuit", "fuse")),

    # Social Science - History
    ("Social Science", "History", "The Rise of Nationalism in Europe", (
        "nationalism in europe", "history chapter 1", "history ch 1", "यूरोप में राष्ट्रवाद",
        "french revolution", "फ्रांसीसी क्रांति", "napoleon", "treaty of vienna",
        "unification of germany", "unification of italy", "जर्मनी का एकीकरण", "इटली का एकीकरण",
        "bismarck", "बिस्मार्क", "mazzini", "मेत्सिनी", "garibaldi", "cavour", "marianne", "germania", "balkan",
    )),
    ("Social Science", "History", "Nationalism in India", (
        "nationalism in india", "history chapter 2", "history ch 2", "भारत में राष्ट्रवाद",
        "non-cooperation", "असहयोग", "civil disobedience", "सविनय अवज्ञा",
        "dandi", "दांडी", "salt march", "नमक यात्रा", "jallianwala", "जलियाँवाला", "जलियांवाला",
        "rowlatt", "रॉलेट", "khilafat", "खिलाफत", "gandhi", "गांधी", "चंपारण",
        "poona pact", "पूना पैक्ट", "simon commission", "साइमन कमीशन", "bharat mata", "भारत माता", "सत्याग्रह", "स्वराज",
    )),
    ("Social Science", "History", "The Making of a Global World", ("making of a global world", "silk route", "bretton woods", "corn laws", "indentured labour")),
    ("Social Science", "History", "The Age of Industrialisation", ("age of industrialisation", "industrialisation", "proto-industrialisation", "spinning jenny", "steam engine")),
    ("Social Science", "History", "Print Culture and the Modern World", ("print culture", "gutenberg", "printing press", "vernacular press")),

    # Social Science - Geography
    ("Social Science", "Geography", "Resources and Development", ("resources and development", "soil", "alluvial", "black soil", "laterite", "arid soil", "soil erosion", "land degradation", "agenda 21")),
    ("Social Science", "Geography", "Forest and Wildlife Resources", ("forest and wildlife", "biodiversity", "project tiger", "reserved forest", "protected forest")),
    ("Social Science", "Geography", "Water Resources", ("water resources", "dam", "multi-purpose", "bhakra nangal", "hirakud", "rainwater harvesting", "bamboo drip")),
    ("Social Science", "Geography", "Agriculture", ("agriculture", "kharif", "rabi", "zaid", "rice", "wheat", "millets", "tea", "coffee", "cotton", "jute", "green revolution")),
    ("Social Science", "Geography", "Minerals and Energy Resources", ("minerals and energy", "iron ore", "bauxite", "coal", "petroleum", "solar energy", "nuclear", "thermal power")),
    ("Social Science", "Geography", "Manufacturing Industries", ("manufacturing industries", "iron and steel", "cotton textile", "it industry", "industrial pollution")),
    ("Social Science", "Geography", "Lifelines of National Economy", ("lifelines of national economy", "golden quadrilateral", "roadways", "railways", "waterways", "ports", "airways")),

    # Social Science - Political Science
    ("Social Science", "Political Science", "Power Sharing", ("power sharing", "belgium", "sri lanka", "majoritarianism", "horizontal", "vertical", "coalition")),
    ("Social Science", "Political Science", "Federalism", ("federalism", "union list", "state list", "concurrent list", "panchayati raj", "decentralisation", "decentralization")),
    ("Social Science", "Political Science", "Gender, Religion and Caste", ("gender, religion and caste", "feminist", "secularism", "communalism", "caste")),
    ("Social Science", "Political Science", "Political Parties", ("political parties", "national party", "regional party", "election commission", "two-party", "multi-party")),
    ("Social Science", "Political Science", "Outcomes of Democracy", ("outcomes of democracy", "accountable", "responsive", "legitimate", "transparency")),

    # Social Science - Economics
    ("Social Science", "Economics", "Development", ("development", "per capita income", "human development index", "hdi", "infant mortality", "sustainability", "bmi")),
    ("Social Science", "Economics", "Sectors of the Indian Economy", ("sectors of the indian economy", "primary sector", "secondary sector", "tertiary sector", "gdp", "mgnrega", "disguised unemployment")),
    ("Social Science", "Economics", "Money and Credit", ("money and credit", "double coincidence", "collateral", "terms of credit", "rbi", "self help group", "shg", "formal sector")),
    ("Social Science", "Economics", "Globalisation and the Indian Economy", ("globalisation", "globalization", "mnc", "wto", "liberalisation", "foreign trade")),
    ("Social Science", "Economics", "Consumer Rights", ("consumer rights", "copra", "isi", "agmark", "hallmark")),

    # Languages
    ("English", "First Flight", "A Letter to God", ("lencho", "a letter to god", "hailstones")),
    ("English", "First Flight", "Nelson Mandela: Long Walk to Freedom", ("nelson mandela", "long walk to freedom", "apartheid")),
    ("English", "First Flight", "Two Stories about Flying", ("his first flight", "black aeroplane", "young seagull")),
    ("English", "First Flight", "From the Diary of Anne Frank", ("anne frank", "kitty")),
    ("English", "First Flight", "Glimpses of India", ("glimpses of india", "baker from goa", "coorg", "tea from assam")),
    ("English", "First Flight", "Madam Rides the Bus", ("valli", "madam rides the bus")),
    ("English", "First Flight", "The Sermon at Benares", ("sermon at benares", "kisa gotami", "gautama buddha")),
    ("English", "Grammar & Writing", "English Grammar & Writing Skills", ("formal letter", "analytical paragraph", "tense", "reported speech", "modal", "determiner")),

    ("Hindi", "क्षितिज (Kshitij)", "सूरदास के पद", ("सूरदास", "surdas", "उद्धव", "गोपियाँ")),
    ("Hindi", "क्षितिज (Kshitij)", "नेताजी का चश्मा", ("नेताजी का चश्मा", "हालदार साहब", "कैप्टन")),
    ("Hindi", "क्षितिज (Kshitij)", "राम-लक्ष्मण-परशुराम संवाद", ("तुलसीदास", "परशुराम", "राम-लक्ष्मण")),
    ("Hindi", "स्पर्श (Sparsh)", "कबीर की साखी", ("कबीर", "साखी")),
    ("Hindi", "व्याकरण (Grammar)", "हिंदी व्याकरण", ("वाच्य", "पद परिचय", "अलंकार", "समास", "रस", "वाक्य भेद")),

    # IT / AI
    ("Information Technology", "IT (402)", "Digital Documentation & Spreadsheets", ("digital documentation", "libreoffice", "mail merge", "electronic spreadsheet", "goal seek", "macros")),
    ("Information Technology", "IT (402)", "Database Management System", ("database management", "dbms", "rdbms", "sql", "primary key", "foreign key")),
    ("Artificial Intelligence", "AI (417)", "Artificial Intelligence & Machine Learning", ("artificial intelligence", "ai project cycle", "neural network", "natural language processing", "computer vision", "confusion matrix")),
]

_MATH_PROBLEM_RE = re.compile(
    r"\b(?:in\s+the\s+given\s+figure|in\s+fig\.?|find\s+the\s+value\s+of|"
    r"prove\s+that|calculate\s+angle|if\s+[A-Z]{1,3}\s*=\s*\d+)\b",
    re.IGNORECASE,
)


def detect_subject_and_chapter(
    topic: str,
    doc: StudyDocument | None = None,
    content_preview: str = "",
) -> SubjectChapterInfo:
    """Detect CBSE Class 10 subject, sub-discipline, chapter, and document type."""
    doc_text_parts = [topic or "", content_preview or ""]
    if doc is not None:
        doc_text_parts.extend([doc.title, doc.overview])
        for sec in doc.sections[:8]:
            doc_text_parts.append(sec.heading)
    combined = " ".join(p for p in doc_text_parts if p).strip()
    lowered = combined.lower()

    explicit_subject = doc.subject if doc is not None and doc.subject not in ("", "CBSE Class 10") else ""
    subject = detect_subject(topic, combined, explicit=explicit_subject)
    if "artificial intelligence" in lowered or "ai project cycle" in lowered or "confusion matrix" in lowered:
        subject = "Artificial Intelligence"

    sub_discipline = (
        (doc.sub_discipline if doc is not None else "")
        or detect_sub_discipline(subject, topic, combined)
    )
    doc_type = (doc.document_type if doc is not None else "") or detect_document_type(topic)

    best_chapter = ""
    best_sub = sub_discipline
    best_subj = subject
    best_hits = 0

    for cat_subj, cat_sub, cat_chap, kws in _CHAPTER_CATALOG:
        hits = sum(1 for kw in kws if kw in lowered)
        # Boost exact chapter title match
        if cat_chap.lower() in lowered:
            hits += 4
        if hits > best_hits:
            best_hits = hits
            best_chapter = cat_chap
            best_sub = best_sub or cat_sub
            if subject in ("CBSE Class 10", "") or (
                subject in ("Hindi", "English") and cat_subj not in ("Hindi", "English") and hits >= 2
            ):
                best_subj = cat_subj

    if not best_chapter:
        best_chapter = (doc.title if doc is not None and doc.title else topic).strip() or "Chapter Notes"

    section_topics: list[str] = []
    if doc is not None:
        section_topics = [sec.heading for sec in doc.sections[:10] if sec.heading]

    has_math_problem_cue = bool(_MATH_PROBLEM_RE.search(combined))
    if has_math_problem_cue and best_subj in ("CBSE Class 10", ""):
        best_subj = "Mathematics"
        if not best_sub:
            best_sub = "Geometry"

    is_math_specific = bool(best_subj == "Mathematics" and has_math_problem_cue)

    return SubjectChapterInfo(
        subject=best_subj,
        sub_discipline=best_sub,
        chapter=best_chapter,
        document_type=doc_type,
        topics=tuple(section_topics),
        is_math_problem_specific=is_math_specific,
    )
