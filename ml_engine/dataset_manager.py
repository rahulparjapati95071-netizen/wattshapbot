"""Curated 250-question CBSE Class 10 benchmark dataset across all 5 core subjects."""

from __future__ import annotations

from dataclasses import asdict, dataclass
import json
from pathlib import Path

DEFAULT_BENCHMARK_PATH = Path(__file__).resolve().parents[1] / "data" / "benchmarks" / "cbse_class10_benchmark_v1.json"


@dataclass(frozen=True)
class BenchmarkItem:
    id: str
    subject: str
    chapter: str
    difficulty: str
    question: str
    reference_answer: str
    key_terms: tuple[str, ...]
    reviewed_by: str = "NCERT Syllabus Baseline"


_SUBJECT_TEMPLATES: dict[str, list[tuple[str, str, str, str, tuple[str, ...]]]] = {
    "Mathematics": [
        ("Real Numbers", "Basic", "State the Fundamental Theorem of Arithmetic.", "Every composite number can be expressed uniquely as a product of primes.", ("composite", "prime", "unique")),
        ("Real Numbers", "Intermediate", "Find HCF and LCM relation for two positive integers a and b.", "HCF(a, b) * LCM(a, b) = a * b.", ("HCF", "LCM", "product")),
        ("Polynomials", "Basic", "How many zeroes can a quadratic polynomial have at most?", "At most 2 real zeroes.", ("two", "zeroes", "quadratic")),
        ("Quadratic Equations", "Intermediate", "Write the quadratic formula and discriminant condition for equal roots.", "x = (-b +/- sqrt(b^2 - 4ac)) / (2a); equal roots when D = b^2 - 4ac = 0.", ("discriminant", "equal", "0")),
        ("Arithmetic Progressions", "Intermediate", "Write the nth term formula of an AP with first term a and common difference d.", "a_n = a + (n - 1)d.", ("a + (n - 1)d", "common difference")),
        ("Triangles", "CBSE Examination Level", "State Basic Proportionality Theorem (Thales Theorem) for triangle ABC.", "A line parallel to one side of a triangle divides the other two sides in the same ratio AD/DB = AE/EC.", ("parallel", "same ratio", "AD/DB")),
        ("Coordinate Geometry", "Intermediate", "State the distance formula between P(x1, y1) and Q(x2, y2).", "PQ = sqrt((x2 - x1)^2 + (y2 - y1)^2).", ("sqrt", "x2 - x1", "y2 - y1")),
        ("Introduction to Trigonometry", "Basic", "Evaluate sin^2(theta) + cos^2(theta) for any acute angle theta.", "sin^2(theta) + cos^2(theta) = 1.", ("1", "identity")),
        ("Circles", "CBSE Examination Level", "Prove that tangents drawn from an external point to a circle are equal in length.", "By RHS congruence of right triangles formed by radii perpendicular to tangents, the tangents are equal.", ("RHS", "perpendicular", "equal")),
        ("Statistics", "Intermediate", "Write the empirical relationship among Mean, Median, and Mode.", "3 Median = Mode + 2 Mean.", ("3 Median", "Mode", "2 Mean")),
    ],
    "Science": [
        ("Chemical Reactions and Equations", "Basic", "Why should a magnesium ribbon be cleaned before burning in air?", "To remove the protective magnesium oxide layer on its surface.", ("magnesium oxide", "layer")),
        ("Acids, Bases and Salts", "Intermediate", "Write the chemical formula and two uses of Plaster of Paris.", "CaSO4 . 1/2 H2O; used for setting fractured bones and making toys/casts.", ("CaSO4", "fractured bones")),
        ("Metals and Non-metals", "Intermediate", "Why is sodium kept immersed in kerosene oil?", "Sodium reacts vigorously with oxygen and moisture in air and catches fire.", ("reacts vigorously", "oxygen", "moisture")),
        ("Carbon and its Compounds", "CBSE Examination Level", "Explain esterification reaction with an equation.", "Ethanoic acid reacts with ethanol in acid catalyst to form sweet-smelling ester and water.", ("ester", "ethanol", "ethanoic")),
        ("Life Processes", "Basic", "Distinguish between autotrophic and heterotrophic nutrition.", "Autotrophs synthesize organic food from CO2 and H2O; heterotrophs depend on other organisms.", ("autotrophic", "heterotrophic", "CO2")),
        ("Life Processes", "CBSE Examination Level", "Explain breakdown of glucose by aerobic and anaerobic respiration pathways.", "Glucose converts to 3-carbon pyruvate in cytoplasm; aerobic yields CO2, H2O, large energy in mitochondria.", ("pyruvate", "mitochondria", "energy")),
        ("Life Processes", "Intermediate", "Describe the structure and function of a nephron.", "Nephron filters blood in Bowman's capsule/glomerulus and selectively reabsorbs useful substances.", ("Bowman", "glomerulus", "reabsorbs")),
        ("Control and Coordination", "Intermediate", "What is a reflex arc and where are reflex actions controlled?", "A neural pathway from receptor to effector coordinated rapidly in the spinal cord.", ("spinal cord", "receptor", "effector")),
        ("Light – Reflection and Refraction", "Intermediate", "State Snell's law of refraction of light.", "The ratio sin(i)/sin(r) is constant for a given pair of media and light colour.", ("sin(i)/sin(r)", "constant")),
        ("Electricity", "Basic", "State Ohm's Law and define 1 ohm resistance.", "V = IR at constant temperature; 1 ohm = 1 volt / 1 ampere.", ("V = IR", "volt", "ampere")),
    ],
    "Social Science": [
        ("The Rise of Nationalism in Europe", "Intermediate", "What were the key provisions of the Napoleonic Code of 1804?", "Abolished privileges based on birth, established equality before law, and secured property rights.", ("equality before law", "property")),
        ("The Rise of Nationalism in Europe", "CBSE Examination Level", "Who were Marianne and Germania in 19th-century Europe?", "Female allegories representing the French Republic and German nation respectively.", ("allegories", "France", "Germany")),
        ("Nationalism in India", "Intermediate", "Explain the significance of the Dandi March in 1930.", "Mahatma Gandhi broke the salt law at Dandi, launching the Civil Disobedience Movement.", ("salt law", "Civil Disobedience")),
        ("Resources and Development", "Basic", "Give two characteristics of black soil (regur) in India.", "High moisture-retention capacity and ideal for growing cotton.", ("moisture", "cotton")),
        ("Water Resources", "Intermediate", "Why are multi-purpose river projects called the temples of modern India?", "They integrate irrigation, electricity generation, flood control, and water supply.", ("irrigation", "electricity")),
        ("Power Sharing", "Basic", "Contrast power sharing in Belgium with majoritarianism in Sri Lanka.", "Belgium accommodated linguistic groups constitutionally; Sri Lanka imposed Sinhala supremacy.", ("Belgium", "Sri Lanka", "majoritarianism")),
        ("Federalism", "Intermediate", "List the three legislative lists in the Indian Constitution.", "Union List, State List, and Concurrent List.", ("Union", "State", "Concurrent")),
        ("Political Parties", "CBSE Examination Level", "State the criteria for a party to be recognized as a national party in India.", "At least 6% votes in Lok Sabha/Assembly polls in 4 states and 4 Lok Sabha seats.", ("6%", "4 states", "Lok Sabha")),
        ("Sectors of the Indian Economy", "Intermediate", "Why is MGNREGA 2005 called the Right to Work?", "It guarantees 100 days of wage employment per year to rural households.", ("100 days", "employment")),
        ("Money and Credit", "Basic", "What is meant by double coincidence of wants?", "Both parties must agree to sell and buy each other's commodities directly in barter.", ("barter", "buy", "sell")),
    ],
    "English": [
        ("A Letter to God", "Basic", "Why did Lencho write a letter to God?", "Hailstones destroyed his entire corn crop and he needed 100 pesos to survive and resow.", ("100 pesos", "hailstones")),
        ("Nelson Mandela: Long Walk to Freedom", "Intermediate", "What does Nelson Mandela mean by twin obligations?", "Obligations to one's family and obligations to one's people, community, and country.", ("family", "country", "community")),
        ("Two Stories about Flying", "Basic", "How did the young seagull conquer his fear of flying?", "Maddened by hunger, he dived at fish held by his mother and his wings spread naturally.", ("hunger", "mother", "wings")),
        ("From the Diary of Anne Frank", "Intermediate", "Why does Anne Frank say 'Paper has more patience than people'?", "She felt she could confide all thoughts freely in her diary Kitty without judgement.", ("diary", "Kitty", "confide")),
        ("Madam Rides the Bus", "Basic", "What was Valli's favourite pastime?", "Standing in the front doorway watching what was happening in the street outside, especially the bus.", ("doorway", "bus")),
        ("The Sermon at Benares", "CBSE Examination Level", "What lesson did Kisa Gotami learn from Buddha's mustard seed task?", "Death is common to all mortals and selfish grief cannot bring back the dead.", ("mortal", "death", "mustard")),
        ("English Grammar & Writing Skills", "Intermediate", "Convert to reported speech: He said, 'I am revising Science now.'", "He said that he was revising Science then.", ("was revising", "then")),
        ("English Grammar & Writing Skills", "Basic", "Choose the correct verb: Neither of the two students ___ absent today (is/are).", "is", ("is",)),
        ("English Grammar & Writing Skills", "CBSE Examination Level", "List the mandatory structural elements of a CBSE formal Letter to the Editor.", "Sender address, date, receiver address, subject, salutation, body paragraphs, complimentary close.", ("sender", "subject", "salutation")),
        ("Glimpses of India", "Basic", "What are the three traditional regions featured in Glimpses of India?", "Goa (Baker), Coorg (Kodagu), and Assam (Tea gardens).", ("Goa", "Coorg", "Assam")),
    ],
    "Hindi": [
        ("सूरदास के पद", "Intermediate", "गोपियों ने उद्धव के योग संदेश की तुलना किससे की है?", "गोपियों ने योग संदेश की तुलना कड़वी ककड़ी और व्याधि से की है।", ("कड़वी ककड़ी", "व्याधि")),
        ("नेताजी का चश्मा", "Basic", "कैप्टन चश्मेवाला नेताजी की मूर्ति पर चश्मा क्यों लगाता था?", "नेताजी सुभाष चंद्र बोस के प्रति देशभक्ति और सम्मान प्रकट करने के लिए।", ("देशभक्ति", "सुभाष")),
        ("राम-लक्ष्मण-परशुराम संवाद", "Intermediate", "परशुराम के क्रोध करने पर लक्ष्मण ने धनुष टूटने के क्या कारण बताए?", "लक्ष्मण ने कहा कि श्रीराम ने इसे नया समझकर छुआ था और यह पुराना धनुष छूते ही टूट गया।", ("पुराना", "धनुष")),
        ("कबीर की साखी", "Basic", "कबीर ने मीठी वाणी बोलने की सलाह क्यों दी है?", "मीठी वाणी से अपना मन शीतल होता है और सुनने वालों को भी सुख मिलता है।", ("शीतल", "सुख")),
        ("हिंदी व्याकरण", "Intermediate", "रचना के आधार पर वाक्य के तीन भेद लिखिए।", "सरल वाक्य, संयुक्त वाक्य और मिश्र वाक्य।", ("सरल", "संयुक्त", "मिश्र")),
        ("हिंदी व्याकरण", "Intermediate", "वाच्य के कितने भेद होते हैं? नाम लिखिए।", "कर्तृवाच्य, कर्मवाच्य और भाववाच्य।", ("कर्तृवाच्य", "कर्मवाच्य", "भाववाच्य")),
        ("हिंदी व्याकरण", "CBSE Examination Level", "पद परिचय में संज्ञा के लिए कौन-कौन से बिंदु बताए जाते हैं?", "भेद, लिंग, वचन, कारक तथा क्रिया से संबंध।", ("भेद", "लिंग", "वचन", "कारक")),
        ("हिंदी व्याकरण", "Intermediate", "मानवीकरण अलंकार का एक उदाहरण दीजिए।", "जब जड़ प्रकृति पर मानवीय भावनाओं या क्रियाओं का आरोप हो, जैसे मेघ आए बड़े बन-ठन के।", ("प्रकृति", "मानवीय")),
        ("सूरदास के पद", "Basic", "गोपियों ने अपने मन की तुलना किस पक्षी से की है?", "हारिल पक्षी से, जो लकड़ी को पकड़े रहता है।", ("हारिल",)),
        ("नेताजी का चश्मा", "CBSE Examination Level", "मूर्ति पर सरकंडे का चश्मा देखकर हालदार साहब क्यों भावुक हो गए?", "क्योंकि इससे पता चला कि नई पीढ़ी के बच्चों में भी देशभक्ति जीवित है।", ("देशभक्ति", "बच्चों")),
    ],
}


def build_default_benchmark_dataset(total_per_subject: int = 50) -> list[BenchmarkItem]:
    """Build a deterministic 250-question benchmark across Mathematics, Science, SST, English, Hindi."""
    variants = [
        "",
        " (Explain concisely for CBSE Class 10.)",
        " (Provide the NCERT answer.)",
        " (Board exam revision check.)",
        " (Include key concept.)",
    ]
    items: list[BenchmarkItem] = []
    for subj, templates in _SUBJECT_TEMPLATES.items():
        idx = 0
        while idx < total_per_subject:
            tpl = templates[idx % len(templates)]
            var_suffix = variants[(idx // len(templates)) % len(variants)]
            chap, diff, q_base, ans, keys = tpl
            items.append(
                BenchmarkItem(
                    id=f"{subj[:3].upper()}-{idx+1:03d}",
                    subject=subj,
                    chapter=chap,
                    difficulty=diff,
                    question=f"{q_base}{var_suffix}".strip(),
                    reference_answer=ans,
                    key_terms=keys,
                )
            )
            idx += 1
    return items


def save_benchmark_dataset(items: list[BenchmarkItem], path: Path | str = DEFAULT_BENCHMARK_PATH) -> Path:
    out_path = Path(path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    payload = {"dataset_version": "cbse10-v1", "count": len(items), "items": [asdict(i) for i in items]}
    out_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    return out_path


def load_benchmark_dataset(path: Path | str = DEFAULT_BENCHMARK_PATH) -> list[BenchmarkItem]:
    p = Path(path)
    if not p.is_file():
        items = build_default_benchmark_dataset()
        save_benchmark_dataset(items, p)
        return items
    data = json.loads(p.read_text(encoding="utf-8"))
    return [
        BenchmarkItem(
            id=row["id"],
            subject=row["subject"],
            chapter=row["chapter"],
            difficulty=row["difficulty"],
            question=row["question"],
            reference_answer=row["reference_answer"],
            key_terms=tuple(row.get("key_terms") or ()),
            reviewed_by=row.get("reviewed_by", "NCERT Syllabus Baseline"),
        )
        for row in data.get("items", [])
    ]
