"""Unit and integration tests for chapter coverage validation, local RAG, multi-stage pipeline, and PDF quality gate."""

from __future__ import annotations

import io
import json
from pathlib import Path
from unittest.mock import patch

from PIL import Image, ImageDraw
import pymupdf

from ai_engine.chapter_coverage import validate_chapter_coverage
from ai_engine.chapter_pipeline import retrieve_chapter_rag_context, run_chapter_pdf_pipeline
from ai_engine.schemas import (
    DefinitionSchema,
    FormulaSchema,
    PracticeQuestionSchema,
    ReactionSchema,
    StructuredStudyChapterSchema,
    TableSchema,
    TimelineEventSchema,
    TimelineSchema,
    TopicExplanationSchema,
    VisualRequirementSchema,
)
from image_research.chapter_detector import detect_subject_and_chapter
from image_research.image_cache import ImageAssetCache
from image_research.types import SearchCandidate
from image_research.visual_planner import build_visual_content_plan
from pdf_engine.core.pdf_validator import validate_chapter_pdf_quality
from pdf_templates import StudyDocument, detect_subject
from rag.local_kb import retrieve_local_kb_chunks


def _sample_png() -> bytes:
    img = Image.new("RGB", (680, 440), (236, 244, 255))
    draw = ImageDraw.Draw(img)
    for x in range(40, 640, 40):
        draw.line([(x, 40), (x, 400)], fill=(190, 210, 235), width=1)
    draw.rectangle([80, 70, 600, 370], outline=(20, 43, 79), width=4)
    draw.ellipse([210, 120, 470, 320], fill=(13, 148, 136), outline=(20, 43, 79), width=3)
    draw.text((230, 212), "EDUCATIONAL VISUAL", fill=(255, 255, 255))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def test_hindi_history_chapter2_not_misclassified_as_hindi_subject():
    doc = StudyDocument(
        title="CBSE Class 10 History - भारत में राष्ट्रवाद (Chapter 2)",
        subject="Hindi",
        sub_discipline="History",
        document_type="Revision Notes",
    )
    assert detect_subject(doc.title, "असहयोग और सविनय अवज्ञा आंदोलन", explicit="Hindi") == "Social Science"
    info = detect_subject_and_chapter("History Chapter 2 भारत में राष्ट्रवाद", doc=doc)
    assert info.subject == "Social Science"
    assert info.sub_discipline == "History"
    assert info.chapter == "Nationalism in India"

    plan = build_visual_content_plan(info, doc)
    assert len(plan) == 3
    queries = [item.search_query for _, item in plan]
    assert any("Jallianwala Bagh" in q for q in queries)
    assert any("Salt March" in q for q in queries)
    assert any("Bharat Mata" in q for q in queries)


def test_local_rag_retrieves_grounded_ncert_chunks(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    chunks_hist = retrieve_local_kb_chunks("Nationalism in India भारत में राष्ट्रवाद", subject="Social Science", chapter="Nationalism in India")
    assert len(chunks_hist) >= 2
    assert any("Dandi" in c.content or "Abanindranath" in c.content for c in chunks_hist)

    ctx_sci = retrieve_chapter_rag_context("Life Processes", info=detect_subject_and_chapter("Life Processes"))
    assert "pyruvate" in ctx_sci.lower()
    assert "nephron" in ctx_sci.lower()

    ctx_math = retrieve_chapter_rag_context("Real Numbers", info=detect_subject_and_chapter("Real Numbers"))
    assert "fundamental theorem of arithmetic" in ctx_math.lower()


def test_chapter_coverage_validator_rejects_stub_and_accepts_complete_chapter():
    stub = StructuredStudyChapterSchema(
        title="CBSE Class 10 History - भारत में राष्ट्रवाद (Chapter 2)",
        subject="Social Science",
        sub_discipline="History",
        chapter="Nationalism in India",
        language="Hindi",
        introduction="Short intro.",
        topic_explanations=[
            TopicExplanationSchema(
                heading="1. प्रथम विश्व युद्ध",
                explanation="बहुत संक्षिप्त विवरण।",
            )
        ],
        short_answer_questions=[
            PracticeQuestionSchema(question="प्रश्न?", answer="उत्तर")
        ],
    )
    stub_rep = validate_chapter_coverage(stub, topic="Nationalism in India")
    assert stub_rep.is_complete is False
    assert stub_rep.coverage_score < 0.6
    assert len(stub_rep.missing_subtopics) >= 3
    assert stub_rep.weak_sections
    assert stub_rep.missing_questions

    complete = StructuredStudyChapterSchema(
        title="CBSE Class 10 Science - Life Processes",
        subject="Science",
        sub_discipline="Biology",
        chapter="Life Processes",
        language="English",
        learning_objectives=["Understand maintenance functions", "Explain nutrition, respiration, transport, excretion"],
        introduction="Living organisms perform continuous maintenance processes even at rest to sustain cellular life.",
        topic_explanations=[
            TopicExplanationSchema(
                heading="Maintenance Life Processes",
                explanation="Maintenance processes such as nutrition, respiration, transportation, and excretion prevent damage and breakdown of tissues in living organisms, distinct from growth and reproduction." * 2,
            ),
            TopicExplanationSchema(
                heading="Autotrophic Nutrition and Photosynthesis",
                explanation="Green plants convert carbon dioxide and water into glucose using chlorophyll and sunlight, regulating gas exchange via stomata and guard cells." * 2,
                visual_requirement=VisualRequirementSchema(topic="Photosynthesis", search_query="photosynthesis chloroplast diagram"),
            ),
            TopicExplanationSchema(
                heading="Heterotrophic Nutrition & Human Digestive System",
                explanation="Amoeba engulfs food via pseudopodia while humans digest carbohydrates, proteins, and fats across the alimentary canal using amylase, HCl, pepsin, bile, trypsin, lipase, and small intestine villi." * 2,
                visual_requirement=VisualRequirementSchema(topic="Digestive System", search_query="human digestive system diagram"),
            ),
            TopicExplanationSchema(
                heading="Respiration Pathways & Alveoli",
                explanation="Six-carbon glucose breaks down into 3-carbon pyruvate in cytoplasm; aerobic respiration in mitochondria yields CO2, water, and large energy, whereas anaerobic pathways in yeast/muscle produce ethanol or lactic acid." * 2,
                visual_requirement=VisualRequirementSchema(topic="Respiratory System", search_query="human respiratory system alveoli diagram"),
            ),
            TopicExplanationSchema(
                heading="Transportation (Human Heart & Xylem/Phloem)",
                explanation="The four-chambered human heart enables double circulation separating oxygenated and deoxygenated blood, while xylem moves water by transpiration pull and phloem translocates food via ATP." * 2,
                visual_requirement=VisualRequirementSchema(topic="Human Heart", search_query="human heart double circulation diagram"),
            ),
            TopicExplanationSchema(
                heading="Excretion in Humans (Nephron) & Plants",
                explanation="Each kidney contains millions of nephrons with Bowman's capsule and glomerulus for filtration and selective reabsorption of glucose, amino acids, salts, and water before urine reaches the collecting duct." * 2,
                visual_requirement=VisualRequirementSchema(topic="Nephron", search_query="nephron kidney filtration diagram"),
            ),
        ],
        definitions=[
            DefinitionSchema(term="Nutrition", definition="Intake and utilisation of nutrients."),
            DefinitionSchema(term="Respiration", definition="Cellular breakdown of food to release energy."),
            DefinitionSchema(term="Transpiration", definition="Loss of water vapour from aerial parts of plants."),
            DefinitionSchema(term="Nephron", definition="Structural and functional filtration unit of kidney."),
        ],
        reactions=[
            ReactionSchema(name="Photosynthesis", equation=r"6\mathrm{CO}_2 + 12\mathrm{H}_2\mathrm{O} \rightarrow \mathrm{C}_6\mathrm{H}_{12}\mathrm{O}_6 + 6\mathrm{O}_2 + 6\mathrm{H}_2\mathrm{O}")
        ],
        tables=[TableSchema(caption="Aerobic vs Anaerobic", headers=["Feature", "Aerobic", "Anaerobic"], rows=[["O2", "Present", "Absent"]])],
        examples=[PracticeQuestionSchema(question="Why do herbivores have longer small intestine?", answer="To digest cellulose.")],
        short_answer_questions=[
            PracticeQuestionSchema(question="Explain role of HCl in stomach.", answer="Provides acidic medium for pepsin and kills microbes."),
            PracticeQuestionSchema(question="Differentiate xylem and phloem.", answer="Xylem transports water; phloem translocates food."),
        ],
        long_answer_questions=[
            PracticeQuestionSchema(marks="5M", question="Explain double circulation in humans.", answer="Blood passes through heart twice per cycle."),
        ],
        revision_summary=["Life processes maintain tissue integrity."],
    )
    ok_rep = validate_chapter_coverage(complete, topic="Life Processes")
    assert ok_rep.is_complete is True
    assert ok_rep.coverage_score >= 0.95


def test_multistage_pipeline_repairs_missing_topics_and_embeds_images(tmp_path: Path, monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    call_idx = {"n": 0}

    def _fake_llm(prompt: str, max_tokens: int) -> tuple[str, str]:
        call_idx["n"] += 1
        n = call_idx["n"]
        if n == 1:
            # Stage 3 outline intentionally omits 1 required topic so Stage 3/6/7 repair is exercised
            return json.dumps({
                "title": "CBSE Class 10 Mathematics - Real Numbers",
                "subject": "Mathematics",
                "sub_discipline": "Number Systems",
                "chapter": "Real Numbers",
                "language": "English",
                "learning_objectives": ["Apply Fundamental Theorem of Arithmetic", "Prove irrationality by contradiction"],
                "checklist": ["Fundamental Theorem", "HCF and LCM", "Irrationality Proofs"],
                "topics": [
                    {"topic_id": "t1", "heading": "Fundamental Theorem of Arithmetic", "subtopics": ["Prime factorisation", "Factor tree"], "needs_visual": True, "visual_query": "factor_tree"},
                    {"topic_id": "t2", "heading": "HCF and LCM Using Prime Factorisation", "subtopics": ["Smallest/greatest powers", "HCF x LCM = a x b"], "needs_visual": False},
                    {"topic_id": "t3", "heading": "Trailing Zeros and Composite Numbers", "subtopics": ["4^n check"], "needs_visual": False},
                    {"topic_id": "t4", "heading": "Revisiting Irrational Numbers", "subtopics": ["Theorem p|a^2 => p|a", "Proof root 2 irrational"], "needs_visual": False},
                ],
            }), "mock-gemini"
        if n in (2, 3):
            # Intentionally return short explanation on first topic to exercise Stage 6/7 gap repair
            if n == 2:
                return json.dumps({
                    "topic_explanations": [
                        {
                            "block_id": "t1",
                            "heading": "Fundamental Theorem of Arithmetic",
                            "subtopics": ["Unique prime factorisation"],
                            "explanation": "Every composite number factorises uniquely into primes regardless of order. For example, 32760 = 2^3 * 3^2 * 5 * 7 * 13 using a factor tree." * 2,
                            "step_by_step_process": ["Divide by smallest prime", "Continue until quotient is prime"],
                            "examples": ["Factorise 140 = 2^2 * 5 * 7"],
                            "visual_requirement": {"topic": "Factor Tree", "search_query": "factor_tree", "image_type": "labelled_diagram", "required_labels": ["Composite", "Primes"]},
                        },
                        {
                            "block_id": "t2",
                            "heading": "HCF and LCM Using Prime Factorisation",
                            "subtopics": ["HCF", "LCM", "Product relation"],
                            "explanation": "HCF is the product of smallest powers of common primes, whereas LCM is the product of greatest powers of all primes involved. For two positive integers a and b, HCF(a, b) * LCM(a, b) = a * b." * 2,
                            "step_by_step_process": ["Write prime factorisations", "Multiply common smallest powers for HCF"],
                            "examples": ["HCF(6, 20)=2, LCM(6, 20)=60, 2*60 = 6*20"],
                        },
                        {
                            "block_id": "t3",
                            "heading": "Trailing Zeros and Composite Numbers",
                            "subtopics": ["4^n never ends with 0"],
                            "explanation": "Short stub.",
                        },
                    ]
                }), "mock-gemini"
            return json.dumps({
                "topic_explanations": [
                    {
                        "block_id": "t4",
                        "heading": "Revisiting Irrational Numbers",
                        "subtopics": ["Theorem p | a^2 => p | a", "Proof by contradiction"],
                        "explanation": "If prime p divides a^2, then p divides a. Assuming root 2 = a/b with coprime a and b leads to both a and b divisible by 2, contradicting coprimality." * 2,
                        "step_by_step_process": ["Assume rational a/b", "Square both sides", "Derive contradiction"],
                        "examples": ["Prove 3 + 2*sqrt(5) is irrational"],
                    }
                ]
            }), "mock-gemini"
        if n == 4:
            return json.dumps({
                "introduction": "Real Numbers in Class 10 NCERT builds on Euclid and prime factorisation to compute HCF/LCM and prove irrationality rigorously.",
                "definitions": [
                    {"term": "Prime Number", "definition": "Integer > 1 with exactly two factors: 1 and itself.", "example": "2, 3, 5"},
                    {"term": "Composite Number", "definition": "Integer > 1 with more than two factors.", "example": "4, 6, 12"},
                    {"term": "Coprime Numbers", "definition": "Two integers whose HCF is 1.", "example": "8 and 15"},
                ],
                "formulas": [
                    {"name": "Fundamental HCF-LCM Identity", "latex": r"\mathrm{HCF}(a,b) \times \mathrm{LCM}(a,b) = a \times b", "note": "Valid for two positive integers a, b"},
                ],
                "tables": [
                    {"caption": "HCF vs LCM Comparison", "headers": ["Aspect", "HCF", "LCM"], "rows": [["Prime Power", "Smallest common", "Greatest all"]]},
                ],
                "important_ncert_facts": ["1 is neither prime nor composite.", "HCF*LCM != a*b*c for 3 numbers in general."],
                "frequently_confused_concepts": ["Assuming HCF(p,q,r)*LCM(p,q,r) = p*q*r holds for 3 numbers."],
                "common_mistakes": ["Forgetting to check coprime assumption in contradiction proofs."],
                "important_exam_points": ["Always mention Fundamental Theorem of Arithmetic when justifying 4^n."],
                "examples": [{"marks": "2M", "question": "Find HCF and LCM of 26 and 91.", "steps": ["26=2*13", "91=7*13"], "answer": "HCF=13, LCM=182"}],
                "short_answer_questions": [
                    {"marks": "3M", "question": "Prove sqrt(5) is irrational.", "steps": ["Assume a/b coprime", "Show 5 divides a and b"], "answer": "Contradiction proves sqrt(5) is irrational."},
                    {"marks": "2M", "question": "Check whether 6^n can end with digit 0.", "steps": ["6^n = 2^n * 3^n", "Factor 5 is absent"], "answer": "No, 6^n cannot end with 0."},
                ],
                "long_answer_questions": [
                    {"marks": "5M", "question": "Explain composite check 7*11*13+13.", "steps": ["Factor 13 out"], "answer": "13*78 is composite."},
                ],
                "chapter_summary": ["Every composite number has a unique prime factorisation."],
                "revision_summary": ["Remember: HCF*LCM = product only for two numbers."],
            }), "mock-gemini"
        # Stage 11 repair call expanding t3
        return json.dumps({
            "topic_explanations": [
                {
                    "block_id": "t3",
                    "heading": "Trailing Zeros and Composite Numbers",
                    "subtopics": ["4^n and 6^n trailing zeros"],
                    "explanation": "Any positive integer ending with digit 0 must have both 2 and 5 in its prime factorisation. Since 4^n = 2^(2n) has only prime 2, uniqueness guarantees 5 cannot divide 4^n, so 4^n never ends with 0." * 2,
                    "step_by_step_process": ["Factorise 4^n = 2^(2n)", "Invoke uniqueness of Fundamental Theorem"],
                    "examples": ["4^1=4, 4^2=16, 4^3=64"],
                }
            ]
        }), "mock-gemini"

    with patch("image_research.pipeline.ImageAssetCache", return_value=ImageAssetCache(cache_dir=tmp_path)):
        res = run_chapter_pdf_pipeline(
            "Real Numbers",
            llm_call_fn=_fake_llm,
            enable_web_search=False,
            strict_coverage=True,
        )

    assert call_idx["n"] == 5  # Stage 3 + 2 topic chunks + supporting + Stage 11 repair
    assert res.coverage_report is not None and res.coverage_report.is_complete is True
    assert res.quality_report.ok is True
    assert res.quality_report.page_count >= 4
    assert res.quality_report.details["toc_links"] >= 4
    assert res.quality_report.details["figure_captions"] >= 1
    pdf_doc = pymupdf.open(stream=res.pdf_bytes, filetype="pdf")
    full_txt = "\n".join(p.get_text("text") for p in pdf_doc)
    assert "Factor Tree" in full_txt or "Prime Factorisation" in full_txt


def test_hindi_mixed_english_font_state_and_latex_placeholder_cleanup():
    import base64
    from ai_engine.content_generator import structured_chapter_to_study_document
    from pdf_engine.core.generator import render_study_document_pdf
    from pdf_templates import DiagramBlock, ParagraphBlock, StudySection

    schema = StructuredStudyChapterSchema(
        title="Real Numbers",
        subject="Mathematics",
        chapter="Real Numbers",
        language="English",
        introduction=r"Prove that \u00a0\sqrt{3}\u00a0 is irrational where q \u2260 0.",
        topic_explanations=[
            TopicExplanationSchema(
                heading="Irrationality Proof",
                explanation=r"Let $p/q$ have $q \neq 0$ and $2^3 \times 3^2 = 72$.",
                step_by_step_process=["1. Step 1: Assume rational", "Step 2: Square both sides"],
                visual_requirement=VisualRequirementSchema(topic="none", search_query="none", required_labels=["none"]),
            )
        ],
    )
    math_doc = structured_chapter_to_study_document(schema)
    assert r"\u00a0" not in math_doc.overview and r"\u2260" not in math_doc.overview
    assert "≠" in math_doc.overview and "√" in math_doc.overview
    all_blocks = [b for s in math_doc.sections for b in s.blocks]
    assert not any(isinstance(b, DiagramBlock) for b in all_blocks)
    bullet_texts = [it for b in all_blocks if hasattr(b, "items") for it in b.items]
    assert any(it == "1. Assume rational" for it in bullet_texts)

    # Verify mixed Hindi + English paragraph after italic DiagramBlock attribution keeps 10.8pt NotoSans
    buf = io.BytesIO()
    Image.new("RGB", (400, 200), (200, 220, 240)).save(buf, "PNG")
    uri = "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii")
    hi_doc = StudyDocument(
        title="भारत में राष्ट्रवाद",
        subject="Social Science",
        sub_discipline="History",
        document_type="Study Notes",
        overview="अध्याय परिचय",
        sections=[
            StudySection(
                "दांडी मार्च",
                [
                    DiagramBlock(
                        title="Dandi",
                        caption="दांडी मार्च",
                        image_data_uri=uri,
                        origin_type="web_verified",
                        source_name="Wikimedia Commons",
                        license_name="Public domain",
                        figure_number=1,
                    ),
                    ParagraphBlock(
                        "स्थिति को नियंत्रित करने के लिए मार्च 1931 में गांधी-इरविन समझौता हुआ, जिसके तहत "
                        "गांधीजी ने आंदोलन स्थगित कर दिया और दूसरे गोलमेज सम्मेलन (Round Table Conference) "
                        "में भाग लेने पर सहमति जताई।"
                    ),
                ],
            )
        ],
    )
    pdf_bytes, _ = render_study_document_pdf(hi_doc, validate=True, enrich_visuals=False)
    pdf_doc = pymupdf.open(stream=pdf_bytes, filetype="pdf")
    page_txt = pdf_doc[2].get_text("text")
    assert "(Round Table Conference)" in page_txt
    spans = [
        s
        for blk in pdf_doc[2].get_text("dict")["blocks"]
        for ln in blk.get("lines", [])
        for s in ln.get("spans", [])
        if "Round Table" in s["text"]
    ]
    assert spans and all(s["font"] == "NotoSans" and abs(s["size"] - 10.8) < 0.2 for s in spans)
