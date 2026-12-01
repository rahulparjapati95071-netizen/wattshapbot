"""Comprehensive PDF Engine tests across Mathematics, Science, SST, English, Hindi, and IT."""

from __future__ import annotations

import json
from unittest.mock import patch

import pymupdf

from pdf_engine.core.pdf_validator import PDFValidationError, validate_pdf_bytes
from pdf_generator import build_study_pdf
from telegram_bot import extract_telegram_event, handle_telegram_event


def _maths_doc_json() -> str:
    return json.dumps(
        {
            "title": "CBSE Class 10 Mathematics (Standard) — Formulas, Trigonometry & Statistics",
            "subject": "Mathematics",
            "document_type": "Complete Notes",
            "overview": (
                "Comprehensive NCERT 2026–27 Mathematics guide covering Quadratic Equations, "
                "Trigonometric Identities, Coordinate Geometry, Statistics, and solved Board PYQs."
            ),
            "sections": [
                {
                    "heading": "1. Quadratic Equations",
                    "blocks": [
                        {
                            "type": "definition",
                            "term": "Standard Quadratic Equation",
                            "definition": "A second-degree polynomial equation in one variable x of the form ax² + bx + c = 0, where a, b, c ∈ R and a ≠ 0.",
                            "example": "3x² - 4x - 4 = 0 (a = 3, b = -4, c = -4)",
                        },
                        {
                            "type": "formula",
                            "name": "Quadratic Equation & Discriminant",
                            "latex": r"D = b^2 - 4ac",
                            "note": "D > 0: two distinct real roots; D = 0: two equal real roots; D < 0: no real roots.",
                        },
                        {
                            "type": "formula",
                            "name": "Quadratic Formula (Sridharacharya Formula)",
                            "latex": r"x = \frac{-b \pm \sqrt{b^2 - 4ac}}{2a}",
                            "note": "Applicable whenever D ≥ 0.",
                        },
                        {
                            "type": "diagram",
                            "title": "Discriminant and Nature of Roots",
                            "diagram_key": "parabola",
                            "caption": "Graphical interpretation of D > 0, D = 0, and D < 0.",
                        },
                    ],
                },
                {
                    "heading": "2. Trigonometry & Coordinate Geometry",
                    "blocks": [
                        {
                            "type": "formula",
                            "name": "Fundamental Trigonometric Identity",
                            "latex": r"\sin^2\theta + \cos^2\theta = 1",
                            "note": "Valid for all angles 0° ≤ θ ≤ 90°.",
                        },
                        {
                            "type": "formula",
                            "name": "Distance Formula",
                            "latex": r"PQ = \sqrt{(x_2 - x_1)^2 + (y_2 - y_1)^2}",
                            "note": "Distance between P(x₁, y₁) and Q(x₂, y₂) in Cartesian plane.",
                        },
                        {
                            "type": "diagram",
                            "title": "Right Triangle Trigonometric Ratios",
                            "diagram_key": "right_triangle",
                            "caption": "Opposite, Adjacent, and Hypotenuse relative to angle θ.",
                        },
                        {
                            "type": "table",
                            "caption": "Standard Trigonometric Values (0° to 90°)",
                            "headers": ["Ratio", "0°", "30°", "45°", "60°", "90°"],
                            "rows": [
                                ["sin θ", "0", "1/2", "1/√2", "√3/2", "1"],
                                ["cos θ", "1", "√3/2", "1/√2", "1/2", "0"],
                                ["tan θ", "0", "1/√3", "1", "√3", "Not Defined"],
                            ],
                        },
                    ],
                },
                {
                    "heading": "3. Statistics & Probability",
                    "blocks": [
                        {
                            "type": "formula",
                            "name": "Mean of Grouped Data (Direct Method)",
                            "latex": r"\bar{x} = \frac{\Sigma f_i x_i}{\Sigma f_i}",
                            "note": "xᵢ is class mark = (Upper Limit + Lower Limit) / 2.",
                        },
                        {
                            "type": "formula",
                            "name": "Probability of an Event E",
                            "latex": r"P(E) = \frac{\text{Number of favourable outcomes}}{\text{Total number of possible outcomes}}",
                            "note": "0 ≤ P(E) ≤ 1 and P(E) + P(not E) = 1.",
                        },
                        {
                            "type": "table",
                            "caption": "Sample Grouped Frequency Distribution",
                            "headers": ["Class Interval", "Frequency (fᵢ)", "Class Mark (xᵢ)", "fᵢxᵢ"],
                            "rows": [
                                ["0–10", "4", "5", "20"],
                                ["10–20", "6", "15", "90"],
                                ["20–30", "10", "25", "250"],
                                ["Total", "Σfᵢ = 20", "-", "Σfᵢxᵢ = 360"],
                            ],
                        },
                    ],
                },
                {
                    "heading": "4. Step-by-Step Solved Board Questions",
                    "blocks": [
                        {
                            "type": "qa",
                            "marks": "3M",
                            "question": "Find the roots of 2x² - 7x + 3 = 0 using the quadratic formula.",
                            "formula": r"x = \frac{7 \pm \sqrt{(-7)^2 - 4(2)(3)}}{2(2)} = \frac{7 \pm 5}{4}",
                            "steps": [
                                "Compare with ax² + bx + c = 0: a = 2, b = -7, c = 3.",
                                "Calculate Discriminant: D = (-7)² - 4(2)(3) = 49 - 24 = 25 > 0.",
                                "Substitute into formula: x = (7 ± 5) / 4, giving x = 12/4 = 3 or x = 2/4 = 1/2.",
                            ],
                            "answer": "The roots are x = 3 and x = 1/2.",
                        },
                        {
                            "type": "warning",
                            "title": "Common Mistake in Trigonometry",
                            "content": "Never cancel θ or divide sin(A + B) as sin A + sin B. Also remember sin²θ means (sin θ)², not sin(θ²).",
                        },
                    ],
                },
            ],
        },
        ensure_ascii=False,
    )


def _science_doc_json() -> str:
    return json.dumps(
        {
            "title": "CBSE Class 10 Science — Chemical Equations, Electricity & Life Processes",
            "subject": "Science",
            "sub_discipline": "Physics, Chemistry & Biology",
            "document_type": "Complete Notes",
            "overview": (
                "High-yield Class 10 Science notes integrating Chemistry reactions, Physics laws & SI units, "
                "labeled Biology/Physics diagrams, and solved board numericals."
            ),
            "sections": [
                {
                    "heading": "1. Chemical Reactions & Salts",
                    "blocks": [
                        {
                            "type": "definition",
                            "term": "Baking Soda & Washing Soda",
                            "definition": "Baking soda is sodium hydrogencarbonate (NaHCO₃), while washing soda is sodium carbonate decahydrate (Na₂CO₃·10H₂O).",
                            "example": "NaHCO₃ is used in antacids and fire extinguishers; Na₂CO₃·10H₂O removes permanent hardness of water.",
                        },
                        {
                            "type": "reaction",
                            "name": "Photosynthesis Reaction",
                            "equation": r"6\mathrm{CO}_2 + 6\mathrm{H}_2\mathrm{O} \xrightarrow{\text{Sunlight}} \mathrm{C}_6\mathrm{H}_{12}\mathrm{O}_6 + 6\mathrm{O}_2",
                            "conditions": "Sunlight & Chlorophyll",
                            "explanation": "Green plants convert CO₂ and H₂O into glucose (C₆H₁₂O₆) and release O₂.",
                        },
                        {
                            "type": "reaction",
                            "name": "Thermal Decomposition of Baking Soda",
                            "equation": r"\ce{2NaHCO3 -> Na2CO3 + H2O + CO2}",
                            "conditions": "Heat (Δ)",
                            "explanation": "Recrystallisation of sodium carbonate gives washing soda: Na₂CO₃ + 10H₂O → Na₂CO₃·10H₂O.",
                        },
                        {
                            "type": "diagram",
                            "title": "Photosynthesis in Chloroplast",
                            "diagram_key": "photosynthesis",
                            "caption": "Inputs, light conversion, and glucose/oxygen output in leaf chloroplast.",
                        },
                    ],
                },
                {
                    "heading": "2. Electricity & Ray Optics (Physics)",
                    "blocks": [
                        {
                            "type": "formula",
                            "name": "Ohm's Law",
                            "latex": r"V = IR",
                            "note": "V = Potential difference (Volt, V), I = Current (Ampere, A), R = Resistance (Ohm, Ω).",
                        },
                        {
                            "type": "formula",
                            "name": "Mirror Formula & Magnification",
                            "latex": r"\frac{1}{f} = \frac{1}{v} + \frac{1}{u}",
                            "note": "Follow New Cartesian Sign Convention strictly.",
                        },
                        {
                            "type": "diagram",
                            "title": "Ohm's Law Circuit Diagram",
                            "diagram_key": "ohms_law",
                            "caption": "Ammeter connected in series and Voltmeter in parallel across R.",
                        },
                        {
                            "type": "table",
                            "caption": "Essential Class 10 Physics Quantities & SI Units",
                            "headers": ["Physical Quantity", "Symbol", "Formula", "SI Unit"],
                            "rows": [
                                ["Electric Current", "I", "I = Q / t", "Ampere (A)"],
                                ["Resistance", "R", "R = V / I", "Ohm (Ω)"],
                                ["Electric Power", "P", "P = VI = I²R", "Watt (W)"],
                                ["Power of Lens", "P", "P = 1 / f (in m)", "Dioptre (D)"],
                            ],
                        },
                    ],
                },
                {
                    "heading": "3. Human Circulatory System & Numericals",
                    "blocks": [
                        {
                            "type": "diagram",
                            "title": "Human Heart — Double Circulation",
                            "diagram_key": "human_heart",
                            "caption": "Four-chambered heart showing septum separating oxygenated and deoxygenated blood.",
                        },
                        {
                            "type": "qa",
                            "marks": "3M",
                            "question": "An electric heater draws a current of 5 A from a 220 V supply. Find its resistance and power.",
                            "formula": r"R = \frac{V}{I} = \frac{220}{5} = 44\,\Omega",
                            "steps": [
                                "Given: V = 220 V, I = 5 A.",
                                "Using Ohm's Law: R = V / I = 220 / 5 = 44 Ω.",
                                "Power P = V × I = 220 × 5 = 1100 W = 1.1 kW.",
                            ],
                            "answer": "Resistance = 44 Ω, Power = 1100 W (1.1 kW).",
                        },
                    ],
                },
            ],
        },
        ensure_ascii=False,
    )


def _sst_doc_json() -> str:
    return json.dumps(
        {
            "title": "Social Science (SST) — Nationalism, Resources, Power Sharing & Development",
            "subject": "Social Science",
            "sub_discipline": "History, Geography, Pol. Sci. & Economics",
            "document_type": "Revision Notes",
            "overview": (
                "Integrated CBSE Class 10 SST revision material with chronological timelines, "
                "comparison tables, bilingual English-Hindi NCERT terms, and board answers."
            ),
            "sections": [
                {
                    "heading": "1. History: Nationalism in India (भारत में राष्ट्रवाद)",
                    "blocks": [
                        {
                            "type": "paragraph",
                            "text": (
                                "Modern nationalism in India (भारत में राष्ट्रवाद) grew closely connected to the anti-colonial "
                                "struggle against British rule. Mahatma Gandhi introduced Satyagraha—emphasizing truth and "
                                "non-violent mass mobilisation—to unite diverse social groups across India."
                            ),
                        },
                        {
                            "type": "timeline",
                            "title": "Key Events of the Indian Freedom Struggle (1915–1942)",
                            "events": [
                                {"year": "1915", "event": "Mahatma Gandhi returned to India from South Africa."},
                                {"year": "1917–18", "event": "Champaran, Kheda, and Ahmedabad mill worker Satyagrahas."},
                                {"year": "1919", "event": "Rowlatt Act & Jallianwala Bagh Massacre (13 April 1919)."},
                                {"year": "1920–22", "event": "Non-Cooperation & Khilafat Movement; Chauri Chaura incident."},
                                {"year": "1930", "event": "Purna Swaraj pledge & Dandi Salt March (Civil Disobedience)."},
                                {"year": "1931", "event": "Gandhi-Irwin Pact and Second Round Table Conference."},
                            ],
                        },
                    ],
                },
                {
                    "heading": "2. Geography & Political Science Comparisons",
                    "blocks": [
                        {
                            "type": "table",
                            "caption": "Comparison: Alluvial Soil vs Black Soil (संसाधन एवं विकास)",
                            "headers": ["Feature", "Alluvial Soil (जलोढ़ मृदा)", "Black Soil (काली मृदा / रेगुर)"],
                            "rows": [
                                ["Formation", "Deposited by Indus, Ganga & Brahmaputra rivers", "Weathering of basaltic lava rocks in Deccan Trap"],
                                ["Key Crops", "Rice, wheat, sugarcane, pulses", "Cotton (ideal), groundnut, tobacco"],
                                ["Nutrients", "Rich in potash, phosphoric acid & lime", "Rich in calcium carbonate, magnesium, potash"],
                            ],
                        },
                        {
                            "type": "bullets",
                            "items": [
                                "Power Sharing (लोकतंत्र में सत्ता की साझेदारी): Horizontal (Legislature, Executive, Judiciary) and Vertical (Union, State, Local governments).",
                                "Political Parties (राजनीतिक दल): Contest elections, form policies, run government or play constructive opposition.",
                                "Economics — Credit & Collateral: Formal sector (Banks, Cooperatives supervised by RBI) vs Informal sector (Moneylenders).",
                            ],
                        },
                    ],
                },
                {
                    "heading": "3. Important CBSE Board Questions",
                    "blocks": [
                        {
                            "type": "qa",
                            "marks": "5M",
                            "question": "Why is power sharing desirable in a democracy? Explain prudential and moral reasons.",
                            "answer": (
                                "1) Prudential Reason: Power sharing reduces social conflict between communities, ensures political stability, "
                                "and protects minority rights.\n"
                                "2) Moral Reason: Power sharing is the very spirit of democracy because citizens have a right to be consulted "
                                "on how they are governed."
                            ),
                        },
                    ],
                },
            ],
        },
        ensure_ascii=False,
    )


def _english_doc_json() -> str:
    return json.dumps(
        {
            "title": "CBSE Class 10 English — Grammar, Formal Letter & Literature Notes",
            "subject": "English",
            "document_type": "Study Notes",
            "overview": (
                "Complete English Language & Literature revision covering Tenses, Reported Speech, "
                "Formal Letter format, First Flight chapter summary, and extract-based Board Q&A."
            ),
            "sections": [
                {
                    "heading": "1. Literature Notes: A Letter to God (First Flight)",
                    "blocks": [
                        {
                            "type": "subheading",
                            "title": "Chapter Summary & Central Theme",
                        },
                        {
                            "type": "paragraph",
                            "text": (
                                "Lencho, a hardworking farmer whose ripe corn crop is destroyed by a sudden hailstorm, "
                                "places unquestioning faith in God and writes a letter asking for 100 pesos. Moved by his "
                                "innocent conviction, the kind postmaster collects 70 pesos from colleagues and signs it 'God'."
                            ),
                        },
                        {
                            "type": "definition",
                            "term": "Character Sketch: Lencho",
                            "definition": "Simple, diligent, deeply faithful farmer who ironically suspects the very post-office employees who helped him.",
                            "example": "Theme of situational irony: human kindness mistaken for dishonesty.",
                        },
                    ],
                },
                {
                    "heading": "2. English Grammar & Reported Speech",
                    "blocks": [
                        {
                            "type": "grammar",
                            "rule": "Present Perfect Tense — Completed action connected to the present",
                            "structure": "Subject + has / have + Past Participle (V₃) + Object",
                            "examples": [
                                "She has completed all NCERT sample papers.",
                                "They have revised the entire syllabus twice.",
                            ],
                        },
                        {
                            "type": "table",
                            "caption": "Reported Speech Tense & Time-Word Conversion",
                            "headers": ["Direct Speech", "Indirect / Reported Speech", "Example"],
                            "rows": [
                                ["Simple Present (V₁)", "Simple Past (V₂)", "He said, 'I read.' -> He said that he read."],
                                ["Present Continuous", "Past Continuous", "She said, 'I am writing.' -> She said she was writing."],
                                ["will / can / may", "would / could / might", "'I will go' -> He said he would go."],
                                ["today / tomorrow", "that day / the next day", "'See you tomorrow' -> ...the next day."],
                            ],
                        },
                    ],
                },
                {
                    "heading": "3. Writing Skills: Formal Letter Format",
                    "blocks": [
                        {
                            "type": "letter",
                            "title": "Formal Letter to the Editor (5 Marks Format)",
                            "sender": "24, Green Park Avenue\nNew Delhi – 110016",
                            "date": "01 December 2026",
                            "receiver": "The Editor\nThe Hindustan Times\nNew Delhi",
                            "subject": "Need for Safe Pedestrian Crossings Near Schools",
                            "salutation": "Sir/Madam,",
                            "body": [
                                "Through the columns of your esteemed newspaper, I wish to draw the attention of the municipal authorities towards the absence of zebra crossings and speed breakers outside major schools.",
                                "Kindly publish this concern to prompt immediate installation of traffic signals and warning signboards.",
                            ],
                            "sign_off": "Yours sincerely,\nAarav Sharma",
                        },
                        {
                            "type": "qa",
                            "marks": "4M",
                            "question": "Extract Q&A: Why did Lencho call the post office employees 'a bunch of crooks'?",
                            "answer": "Lencho had asked God for 100 pesos but received only 70 pesos. Convinced that God could neither make a mistake nor deny his request, he concluded that the post office staff had stolen the remaining 30 pesos.",
                        },
                    ],
                },
            ],
        },
        ensure_ascii=False,
    )


def _hindi_doc_json() -> str:
    return json.dumps(
        {
            "title": "कक्षा 10 हिंदी — भारत में राष्ट्रवाद, राजनीतिक दल एवं व्याकरण नोट्स",
            "subject": "Hindi",
            "document_type": "Study Notes",
            "overview": (
                "कक्षा 10 के लिए संपूर्ण देवनागरी अध्ययन सामग्री: भारत में राष्ट्रवाद, राजनीतिक दल, "
                "संसाधन एवं विकास, लोकतंत्र में सत्ता की साझेदारी तथा अलंकार-समास व्याकरण।"
            ),
            "sections": [
                {
                    "heading": "1. प्रमुख अध्याय एवं अवधारणाएँ",
                    "blocks": [
                        {
                            "type": "paragraph",
                            "text": (
                                "भारत में राष्ट्रवाद आधुनिक भारतीय इतिहास का महत्वपूर्ण अध्याय है। महात्मा गांधी ने "
                                "सत्याग्रह और अहिंसा के माध्यम से असहयोग तथा सविनय अवज्ञा आंदोलनों का नेतृत्व किया। "
                                "इसी प्रकार राजनीतिक दल लोकतंत्र की कार्यप्रणाली को सुचारु बनाते हैं और संसाधन एवं विकास "
                                "तथा लोकतंत्र में सत्ता की साझेदारी नागरिकों के अधिकारों और सतत विकास को सुनिश्चित करते हैं।"
                            ),
                        },
                        {
                            "type": "definition",
                            "term": "लोकतंत्र में सत्ता की साझेदारी",
                            "definition": "जब शासन की शक्तियों का वितरण विधायिका, कार्यपालिका, न्यायपालिका तथा केंद्र, राज्य और स्थानीय स्तरों पर किया जाता है, तो उसे सत्ता की साझेदारी कहते हैं।",
                            "example": "भारत में त्रिस्तरीय संघीय व्यवस्था (केंद्र, राज्य एवं पंचायती राज) इसका श्रेष्ठ उदाहरण है।",
                        },
                    ],
                },
                {
                    "heading": "2. हिंदी व्याकरण — अलंकार एवं समास तालिका",
                    "blocks": [
                        {
                            "type": "grammar",
                            "rule": "अनुप्रास एवं श्लेष अलंकार (शब्दालंकार)",
                            "structure": "वर्ण-आवृत्ति (अनुप्रास) अथवा एक शब्द के अनेक अर्थ (श्लेष)",
                            "examples": [
                                "अनुप्रास: तरनि तनूजा तट तमाल तरुवर बहु छाए।",
                                "श्लेष: रहिमन पानी राखिए, बिन पानी सब सून।",
                            ],
                        },
                        {
                            "type": "table",
                            "caption": "प्रमुख समास एवं उनके उदाहरण",
                            "headers": ["समास का नाम", "परिभाषा", "उदाहरण (समस्त पद एवं विग्रह)"],
                            "rows": [
                                ["तत्पुरुष समास", "उत्तर पद प्रधान तथा कारक चिह्न का लोप", "राजपुत्र (राजा का पुत्र), देशभक्ति (देश के लिए भक्ति)"],
                                ["द्वंद्व समास", "दोनों पद प्रधान, मध्य में 'और/या'", "माता-पिता (माता और पिता), सुख-दुख"],
                                ["बहुव्रीहि समास", "कोई तीसरा विशेष अर्थ प्रधान", "पीतांबर (पीले हैं वस्त्र जिसके — श्रीकृष्ण)"],
                            ],
                        },
                    ],
                },
                {
                    "heading": "3. बोर्ड परीक्षा हेतु महत्वपूर्ण प्रश्नोत्तर",
                    "blocks": [
                        {
                            "type": "qa",
                            "marks": "3M",
                            "question": "संसाधन एवं विकास के अंतर्गत सतत पोषणीय विकास से क्या तात्पर्य है?",
                            "answer": (
                                "सतत पोषणीय विकास का अर्थ है ऐसा आर्थिक विकास जो पर्यावरण को बिना हानि पहुँचाए "
                                "किया जाए तथा वर्तमान पीढ़ी की आवश्यकताओं की पूर्ति के साथ-साथ भावी पीढ़ियों की "
                                "आवश्यकताओं से कोई समझौता न करे।"
                            ),
                        },
                        {
                            "type": "qa",
                            "marks": "5M",
                            "question": "राजनीतिक दल लोकतंत्र में कौन-कौन से प्रमुख कार्य करते हैं?",
                            "answer": (
                                "1) राजनीतिक दल चुनाव लड़ते हैं और नीतियाँ एवं कार्यक्रम जनता के सामने रखते हैं।\n"
                                "2) विजयी दल सरकार का निर्माण व संचालन करता है तथा पराजित दल विपक्ष की भूमिका निभाता है।\n"
                                "3) ये जनमत निर्माण करते हैं और सरकारी योजनाओं को नागरिकों तक पहुँचाते हैं।"
                            ),
                        },
                    ],
                },
            ],
        },
        ensure_ascii=False,
    )


def test_five_subjects_full_validation():
    cases = [
        ("Mathematics", _maths_doc_json(), ["Quadratic", "sin", "Standard Trigonometric Values"]),
        ("Science", _science_doc_json(), ["Photosynthesis", "Ohm", "Human Heart"]),
        ("Social Science", _sst_doc_json(), ["Nationalism in India", "Alluvial Soil", "भारत में राष्ट्रवाद"]),
        ("English", _english_doc_json(), ["Lencho", "Reported Speech", "Aarav Sharma"]),
        ("Hindi", _hindi_doc_json(), ["भारत में राष्ट्रवाद", "संसाधन एवं विकास", "लोकतंत्र में सत्ता की साझेदारी"]),
    ]

    for subj_name, payload, expected_tokens in cases:
        pdf_bytes, filename = build_study_pdf(f"{subj_name} Study Notes", payload)
        assert filename.endswith(".pdf")
        report = validate_pdf_bytes(pdf_bytes)
        assert report.ok, f"{subj_name} validation failed: {report.errors}"
        assert report.page_count >= 3, f"{subj_name} should have Cover + TOC + Content pages"

        doc = pymupdf.open(stream=pdf_bytes, filetype="pdf")
        full_text = "\n".join(page.get_text("text") for page in doc)
        assert "Table of Contents" in doc[1].get_text("text") or "विषय-सूची" in doc[1].get_text("text")
        for tok in expected_tokens:
            assert tok in full_text, f"Missing token {tok!r} in {subj_name} PDF"
        doc.close()


def test_generic_subject_extensibility():
    it_doc = json.dumps(
        {
            "title": "Information Technology (402) — Relational Database & SQL Basics",
            "subject": "Information Technology",
            "document_type": "Study Notes",
            "sections": [
                {
                    "heading": "1. RDBMS Concepts",
                    "blocks": [
                        {
                            "type": "definition",
                            "term": "Primary Key",
                            "definition": "A column or set of columns that uniquely identifies every row in a database table.",
                        },
                        {
                            "type": "table",
                            "caption": "Common SQL Commands",
                            "headers": ["Command", "Category", "Purpose"],
                            "rows": [
                                ["SELECT", "DQL", "Retrieve records from a table"],
                                ["INSERT", "DML", "Add new rows into a table"],
                            ],
                        },
                    ],
                }
            ],
        }
    )
    pdf_bytes, _ = build_study_pdf("IT 402 RDBMS", it_doc)
    report = validate_pdf_bytes(pdf_bytes)
    assert report.ok
    assert report.page_count >= 3


def test_telegram_pdf_error_handling_refuses_corrupt_output(monkeypatch):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "bot_tok")
    with (
        patch("telegram_bot.send_chat_action"),
        patch("telegram_bot.generate_study_pdf", side_effect=PDFValidationError("Simulated broken PDF")),
        patch("telegram_bot.send_telegram_document") as mock_doc,
        patch("telegram_bot.send_telegram_message") as mock_msg,
    ):
        evt = extract_telegram_event({"message": {"chat": {"id": 111}, "text": "/pdf Trigonometry"}})
        assert evt is not None
        handle_telegram_event(evt, bot_token="bot_tok")
        mock_doc.assert_not_called()
        mock_msg.assert_called_once()
        assert "could not generate a valid PDF" in mock_msg.call_args.args[2]

    with (
        patch("telegram_bot.send_chat_action"),
        patch("telegram_bot.generate_study_pdf", return_value=(b"", "empty.pdf")),
        patch("telegram_bot.send_telegram_document") as mock_doc,
        patch("telegram_bot.send_telegram_message") as mock_msg,
    ):
        evt = extract_telegram_event({"message": {"chat": {"id": 111}, "text": "/pdf Trigonometry"}})
        assert evt is not None
        handle_telegram_event(evt, bot_token="bot_tok")
        mock_doc.assert_not_called()
        mock_msg.assert_called_once()
        assert "failed quality validation" in mock_msg.call_args.args[2]


def _life_processes_doc_json() -> str:
    """NCERT-verified regression fixture upgrading the uploaded Science Life Processes PDF."""
    return json.dumps(
        {
            "title": "CBSE Class 10 Science - Life Processes Study Notes",
            "subject": "Science",
            "sub_discipline": "Biology",
            "document_type": "Study Notes",
            "overview": (
                "Complete NCERT Class 10 (2026-27) Biology study notes covering maintenance life processes: "
                "Nutrition, Respiration, Transportation, and Excretion with labeled diagrams, balanced equations, and board Q&As."
            ),
            "sections": [
                {
                    "heading": "1. Introduction to Life Processes",
                    "blocks": [
                        {
                            "type": "definition",
                            "term": "Life Processes (Maintenance Processes)",
                            "definition": (
                                "The essential maintenance processes performed continuously by living organisms to prevent "
                                "damage and breakdown, even when the organism is asleep or at rest."
                            ),
                            "example": "Nutrition, Respiration, Transportation, and Excretion (distinct from Growth and Reproduction).",
                        },
                        {
                            "type": "paragraph",
                            "text": (
                                "Single-celled organisms like Amoeba exchange gases and wastes across their entire body surface "
                                "by diffusion, whereas multicellular organisms need specialised organs and transport systems."
                            ),
                        },
                    ],
                },
                {
                    "heading": "2. Nutrition (Autotrophic & Heterotrophic)",
                    "blocks": [
                        {"type": "subheading", "title": "2.1 Autotrophic Nutrition & Photosynthesis"},
                        {
                            "type": "reaction",
                            "name": "Photosynthesis (NCERT Balanced Equation)",
                            "equation": r"6\mathrm{CO}_2 + 12\mathrm{H}_2\mathrm{O} \xrightarrow{\text{Sunlight, Chlorophyll}} \mathrm{C}_6\mathrm{H}_{12}\mathrm{O}_6 + 6\mathrm{O}_2 + 6\mathrm{H}_2\mathrm{O}",
                            "conditions": "Sunlight & Chlorophyll",
                            "explanation": (
                                "Three events: (1) Absorption of light energy by chlorophyll, (2) Conversion of light energy "
                                "to chemical energy and splitting of water into H₂ and O₂, (3) Reduction of CO₂ to carbohydrates. "
                                "Desert plants take up CO₂ at night and act on it during the day."
                            ),
                        },
                        {
                            "type": "diagram",
                            "title": "Photosynthesis in Chloroplast",
                            "diagram_key": "photosynthesis",
                            "caption": "Chloroplast intake of CO₂ (stomata) and H₂O (xylem) producing glucose and O₂.",
                        },
                        {"type": "subheading", "title": "2.2 Heterotrophic Nutrition in Humans"},
                        {
                            "type": "diagram",
                            "title": "Human Digestive System (Alimentary Canal)",
                            "diagram_key": "digestive_system",
                            "caption": "Alimentary canal from mouth to anus with liver (bile) and pancreas (trypsin, lipase).",
                        },
                        {
                            "type": "table",
                            "caption": "Human Digestive Glands, Secretions & Enzymatic Action",
                            "headers": ["Organ / Gland", "Secretion / Enzyme", "Substrate & Final Product"],
                            "rows": [
                                ["Salivary Glands", "Salivary Amylase", "Starch → Simple Sugars (Maltose)"],
                                ["Stomach (Gastric)", "HCl, Pepsin, Mucus", "Acidic medium + Proteins → Peptones; Mucus protects lining"],
                                ["Liver (Gall Bladder)", "Bile Juice (no enzymes)", "Alkaline medium + Emulsification of large fat globules"],
                                ["Pancreas", "Trypsin & Lipase", "Proteins → Amino acids; Emulsified fats → Fatty acids + Glycerol"],
                            ],
                        },
                    ],
                },
                {
                    "heading": "3. Respiration & Energy Pathways",
                    "blocks": [
                        {
                            "type": "paragraph",
                            "text": (
                                "In all organisms, 6-carbon glucose first breaks down into a 3-carbon molecule called pyruvate "
                                "in the cytoplasm. Further breakdown depends on oxygen availability. Breaking the terminal "
                                "phosphate linkage in ATP releases 30.5 kJ/mol of usable energy."
                            ),
                        },
                        {
                            "type": "reaction",
                            "name": "Aerobic Respiration (Mitochondria)",
                            "equation": r"\mathrm{C}_6\mathrm{H}_{12}\mathrm{O}_6 + 6\mathrm{O}_2 \xrightarrow{\text{Cytoplasm + Mitochondria}} 6\mathrm{CO}_2 + 6\mathrm{H}_2\mathrm{O} + \text{Energy (Large)}",
                            "conditions": "Presence of Oxygen",
                            "explanation": "Complete oxidation of pyruvate in mitochondria yields much greater energy than anaerobic pathways.",
                        },
                        {
                            "type": "reaction",
                            "name": "Anaerobic Respiration (Yeast Fermentation)",
                            "equation": r"\mathrm{C}_6\mathrm{H}_{12}\mathrm{O}_6 \xrightarrow{\text{Absence of } \mathrm{O}_2} 2\mathrm{C}_2\mathrm{H}_5\mathrm{OH} + 2\mathrm{CO}_2 + \text{Energy (Small)}",
                            "conditions": "Absence of Oxygen (Cytoplasm)",
                            "explanation": "Pyruvate converts into ethanol and CO₂ in yeast.",
                        },
                        {
                            "type": "reaction",
                            "name": "Anaerobic Pathway in Muscle Cells",
                            "equation": r"\mathrm{C}_6\mathrm{H}_{12}\mathrm{O}_6 \xrightarrow{\text{Lack of } \mathrm{O}_2} 2\mathrm{C}_3\mathrm{H}_6\mathrm{O}_3 + \text{Energy (Small)}",
                            "conditions": "Lack of Oxygen (Vigorous Exercise)",
                            "explanation": "Lactic acid (3-carbon) accumulation in muscles causes cramps.",
                        },
                        {
                            "type": "diagram",
                            "title": "Human Respiratory System & Alveoli",
                            "diagram_key": "respiratory_system",
                            "caption": "Trachea with cartilage rings leading to alveoli for O₂/CO₂ diffusion into capillaries.",
                        },
                    ],
                },
                {
                    "heading": "4. Transportation in Humans & Plants",
                    "blocks": [
                        {
                            "type": "diagram",
                            "title": "Human Heart — Double Circulation",
                            "diagram_key": "human_heart",
                            "caption": "Four-chambered heart with septum separating oxygenated and deoxygenated blood.",
                        },
                        {
                            "type": "bullets",
                            "items": [
                                "Double Circulation: Blood passes through the heart twice in one complete cycle (pulmonary + systemic), keeping O₂ supply efficient for warm-blooded birds and mammals.",
                                "Blood Vessels: Arteries carry blood away from heart (thick elastic walls); Veins carry blood back (valves prevent backflow); Capillaries (one-cell thick) allow material exchange.",
                                "Xylem vs Phloem: Xylem transports water/minerals upward via root pressure & transpiration pull; Phloem translocates sucrose/amino acids bidirectionally using ATP.",
                            ],
                        },
                    ],
                },
                {
                    "heading": "5. Excretion (Kidneys, Nephron & Plants)",
                    "blocks": [
                        {
                            "type": "diagram",
                            "title": "Human Excretory System",
                            "diagram_key": "excretory_system",
                            "caption": "Pair of kidneys, ureters, urinary bladder, and urethra removing nitrogenous wastes.",
                        },
                        {
                            "type": "diagram",
                            "title": "Structure & Functioning of a Nephron",
                            "diagram_key": "nephron",
                            "caption": "Ultrafiltration in Bowman's capsule followed by selective reabsorption of glucose, amino acids, salts, and water.",
                        },
                    ],
                },
                {
                    "heading": "6. Board Practice Questions",
                    "blocks": [
                        {
                            "type": "qa",
                            "marks": "3M",
                            "question": "Differentiate between aerobic and anaerobic respiration as per NCERT Class 10.",
                            "answer": (
                                "1) Oxygen & Site: Aerobic occurs in presence of O₂ (cytoplasm + mitochondria); anaerobic occurs without O₂ (cytoplasm only).\n"
                                "2) End Products: Aerobic yields CO₂ + H₂O; anaerobic yields ethanol + CO₂ (yeast) or lactic acid (muscles).\n"
                                "3) Energy Released: Aerobic releases a large amount of energy; anaerobic releases a much smaller amount."
                            ),
                        },
                    ],
                },
            ],
        },
        ensure_ascii=False,
    )


def _rise_of_nationalism_europe_doc_json() -> str:
    """Upgraded regression fixture for the uploaded Social Science Nationalism in Europe PDF."""
    return json.dumps(
        {
            "title": "CBSE Class 10 Social Science - The Rise of Nationalism in Europe (Chapter 1)",
            "subject": "Social Science",
            "sub_discipline": "History",
            "document_type": "Study Notes",
            "overview": (
                "NCERT Class 10 History Chapter 1 notes tracing nationalism from the French Revolution (1789), "
                "Congress of Vienna (1815), Revolutions of 1830–1848, German & Italian Unifications, to Balkan Imperialism (1914)."
            ),
            "sections": [
                {
                    "heading": "1. The French Revolution & Napoleonic Code (1789–1815)",
                    "blocks": [
                        {
                            "type": "bullets",
                            "items": [
                                "Collective Identity (1789): Ideas of la patrie (fatherland) and le citoyen (citizen), tricolour flag, Estates General renamed National Assembly, uniform laws, abolition of internal customs duties.",
                                "Civil Code of 1804 (Napoleonic Code): Abolished birth privileges, established equality before law, secured right to property, abolished feudal system & serfdom.",
                                "Reaction: Increased taxation, censorship, and forced conscription turned conquered populations hostile.",
                            ],
                        },
                        {
                            "type": "timeline",
                            "title": "Chronology: From French Revolution to European Unifications (1789–1914)",
                            "events": [
                                {"year": "1789", "event": "French Revolution transfers sovereignty from monarchy to French citizens."},
                                {"year": "1804", "event": "Napoleonic Civil Code abolishes feudalism and birth-based privileges."},
                                {"year": "1815", "event": "Congress of Vienna (Britain, Russia, Prussia, Austria) restores Bourbon monarchy."},
                                {"year": "1830–32", "event": "July Revolution in France; Treaty of Constantinople (1832) recognises independent Greece."},
                                {"year": "1834", "event": "Zollverein customs union formed under Prussia; cuts 30+ currencies to 2."},
                                {"year": "1848", "event": "Revolutions of the Liberals; Frankfurt Parliament drafts German constitution (fails)."},
                                {"year": "1861", "event": "Victor Emmanuel II proclaimed King of United Italy (Cavour + Garibaldi)."},
                                {"year": "Jan 1871", "event": "William I proclaimed German Emperor at Versailles after Bismarck's three wars."},
                                {"year": "1914", "event": "Balkan big-power rivalry & Slavic nationalism trigger First World War."},
                            ],
                        },
                    ],
                },
                {
                    "heading": "2. Liberalism, Conservatism & The Age of Revolutions",
                    "blocks": [
                        {
                            "type": "table",
                            "caption": "Liberal Nationalism vs Post-1815 Conservatism",
                            "headers": ["Dimension", "Liberal Nationalism", "Conservatism (Vienna 1815)"],
                            "rows": [
                                ["Political Ideal", "Government by consent, constitution, parliament, equality before law", "Preserve monarchy, Church, social hierarchies, and autocratic order"],
                                ["Economic View", "Free markets, abolish tariff barriers (Zollverein 1834)", "State-controlled boundaries around France to check expansion"],
                                ["Key Figures", "Giuseppe Mazzini (Young Italy, Young Europe)", "Duke Metternich (Austrian Chancellor, host of Vienna)"],
                            ],
                        },
                        {
                            "type": "paragraph",
                            "text": (
                                "Romanticism emphasised folk songs, dances, and vernacular language (such as Polish under Russian rule) "
                                "to build shared national sentiment beyond pure reason."
                            ),
                        },
                    ],
                },
                {
                    "heading": "3. Unification of Germany & Italy and Balkan Imperialism",
                    "blocks": [
                        {
                            "type": "diagram",
                            "title": "19th-Century European Unifications & Balkan Tensions",
                            "diagram_key": "europe_unification",
                            "caption": "Regional progression across France, Prussia/Germany, Italy, and the Balkans (1789–1914).",
                        },
                        {
                            "type": "table",
                            "caption": "Comparison: Unification of Germany vs Italy",
                            "headers": ["Feature", "Germany (1871)", "Italy (1861)"],
                            "rows": [
                                ["Chief Architect", "Otto von Bismarck (Prussian Chief Minister)", "Count Cavour (Sardinia-Piedmont) + Garibaldi + Mazzini"],
                                ["Strategy / Wars", "3 wars over 7 years vs Denmark, Austria, France", "Alliance with France vs Austria (1859); Red Shirts in South (1860)"],
                                ["Proclaimed Monarch", "Kaiser William I at Versailles (Jan 1871)", "King Victor Emmanuel II (1861)"],
                            ],
                        },
                    ],
                },
                {
                    "heading": "4. Visualising the Nation: Marianne & Germania",
                    "blocks": [
                        {
                            "type": "diagram",
                            "title": "Allegories of France & Germany",
                            "diagram_key": "marianne_germania",
                            "caption": "Personification of abstract nation-states as female allegories.",
                        },
                        {
                            "type": "table",
                            "caption": "Attributes of Germania & Their Meanings",
                            "headers": ["Attribute", "Significance"],
                            "rows": [
                                ["Broken chains", "Being freed"],
                                ["Breastplate with eagle", "Symbol of the German empire — strength"],
                                ["Crown of oak leaves", "Heroism"],
                                ["Sword & Olive branch", "Readiness to fight & willingness to make peace"],
                                ["Black, red and gold tricolour", "Flag of the liberal-nationalists in 1848 (banned by Dukes of 1848)"],
                                ["Rays of the rising sun", "Beginning of a new era"],
                            ],
                        },
                    ],
                },
                {
                    "heading": "5. Important Historical Terms & Concepts",
                    "blocks": [
                        {
                            "type": "definition",
                            "term": "Absolutist",
                            "definition": "A monarchical government that was centralised, militarised, and repressive with no restraints on power.",
                            "example": "Pre-1789 European monarchies.",
                        },
                        {
                            "type": "definition",
                            "term": "Plebiscite",
                            "definition": "A direct vote by which all the people of a region are asked to accept or reject a proposal.",
                            "example": "Used to ratify territorial/constitutional changes.",
                        },
                        {
                            "type": "definition",
                            "term": "Utopian Vision & Allegory",
                            "definition": "Utopian refers to an ideal society unlikely to exist; Allegory expresses an abstract idea (liberty/nation) through a person or figure.",
                            "example": "Frederic Sorrieu's 1848 print; Marianne and Germania.",
                        },
                    ],
                },
                {
                    "heading": "6. CBSE Practice Questions (3M & 5M)",
                    "blocks": [
                        {
                            "type": "qa",
                            "marks": "3M",
                            "question": "Explain political and economic liberalism in early 19th-century Europe.",
                            "answer": (
                                "1) Political Liberalism: Stood for individual freedom, equality before law, government by consent, and parliamentary constitution (initially limited to property-owning men).\n"
                                "2) Economic Liberalism: Demanded freedom of markets and abolition of state-imposed restrictions on movement of goods and capital.\n"
                                "3) Zollverein (1834): Prussian-led customs union that abolished tariff barriers and reduced currencies from over thirty to two."
                            ),
                        },
                        {
                            "type": "qa",
                            "marks": "5M",
                            "question": "Describe the process of German unification.",
                            "answer": (
                                "1) Failure of 1848: Liberal middle-class attempt at Frankfurt Parliament was crushed by monarchy, military, and Junkers.\n"
                                "2) Prussian Leadership: Prussia took over leadership under Chief Minister Otto von Bismarck.\n"
                                "3) Three Wars (7 Years): Prussia defeated Denmark, Austria, and France with army and bureaucracy.\n"
                                "4) Proclamation (Jan 1871): Prussian King William I was proclaimed German Emperor in the Hall of Mirrors at Versailles.\n"
                                "5) Consolidation: The new state modernised currency, banking, legal, and judicial systems across Germany."
                            ),
                        },
                    ],
                },
            ],
        },
        ensure_ascii=False,
    )


def test_uploaded_pdf_regressions_and_academic_validation():
    from pdf_engine.core.academic_validator import audit_study_document
    from pdf_templates import parse_study_document

    # 1. Science Life Processes regression fixture
    sci_json = _life_processes_doc_json()
    sci_doc = parse_study_document("Life Processes", sci_json)
    sci_audit = audit_study_document(sci_doc)
    assert sci_audit.ok, f"Life Processes academic audit failed: {sci_audit.issues}"

    sci_bytes, sci_fname = build_study_pdf("Life Processes", sci_json)
    assert sci_fname.endswith(".pdf")
    sci_report = validate_pdf_bytes(sci_bytes)
    assert sci_report.ok, f"Science regression failed: {sci_report.errors}"
    doc = pymupdf.open(stream=sci_bytes, filetype="pdf")
    p2_txt = doc[1].get_text("text")
    assert "How to Revise This Chapter" in p2_txt
    assert "38 ATP" not in "\n".join(p.get_text("text") for p in doc)
    assert "SI Units Check" not in "\n".join(p.get_text("text") for p in doc)
    doc.close()

    # 2. SST Rise of Nationalism in Europe regression fixture (includes automatic NCERT fix for 'Dukes of 1848')
    sst_json = _rise_of_nationalism_europe_doc_json()
    sst_bytes, _ = build_study_pdf("The Rise of Nationalism in Europe", sst_json)
    sst_report = validate_pdf_bytes(sst_bytes)
    assert sst_report.ok, f"SST regression failed: {sst_report.errors}"
    sst_pdf = pymupdf.open(stream=sst_bytes, filetype="pdf")
    p3_hdr = sst_pdf[2].get_text("text").splitlines()[0]
    assert "..." not in p3_hdr, f"Running header should not truncate with ellipses: {p3_hdr!r}"
    full_sst = "\n".join(p.get_text("text") for p in sst_pdf)
    assert "Dukes of 1848" not in full_sst
    assert "Dukes of the German states" in full_sst
    sst_pdf.close()

    # 3. Verify academic validator catches original errors when present
    flawed = parse_study_document(
        "Life Processes",
        json.dumps({
            "title": "Life Processes",
            "subject": "Science",
            "sections": [{
                "heading": "1. Intro",
                "blocks": [
                    {"type": "definition", "term": "Life Processes", "definition": "Essential functions.", "example": "Nutrition, Reproduction, Growth"},
                    {"type": "reaction", "name": "Aerobic", "equation": "C6H12O6 + 6O2 -> 6CO2 + 6H2O + 38 ATP", "conditions": "O2"},
                ],
            }],
        }),
    )
    flawed_audit = audit_study_document(flawed)
    assert not flawed_audit.ok
    assert len(flawed_audit.issues) >= 2
