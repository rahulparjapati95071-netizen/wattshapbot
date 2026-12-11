"""Official NCERT CBSE Class 10 chapter outlines and Pydantic coverage validator."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

from ai_engine.schemas import ChapterCoverageReport, StructuredStudyChapterSchema
from image_research.chapter_detector import detect_subject_and_chapter
from image_research.types import SubjectChapterInfo


@dataclass(frozen=True)
class SubtopicSpec:
    label: str
    keywords: tuple[str, ...]
    needs_visual: bool = False
    visual_query: str = ""


@dataclass(frozen=True)
class ChapterOutlineSpec:
    subject: str
    sub_discipline: str
    chapter: str
    required_subtopics: tuple[SubtopicSpec, ...]
    min_topics: int = 4
    min_explanation_chars: int = 120
    min_definitions: int = 3
    min_questions: int = 3
    require_diagrams: bool = True
    require_timeline: bool = False
    require_formulas: bool = False
    require_reactions: bool = False
    require_tables: bool = True


_CHAPTER_OUTLINES: dict[str, ChapterOutlineSpec] = {
    "Life Processes": ChapterOutlineSpec(
        subject="Science",
        sub_discipline="Biology",
        chapter="Life Processes",
        required_subtopics=(
            SubtopicSpec(
                "Maintenance Life Processes Overview",
                ("maintenance", "life process", "nutrition", "respiration", "transportation", "excretion"),
            ),
            SubtopicSpec(
                "Autotrophic Nutrition & Photosynthesis",
                ("photosynthesis", "autotrophic", "chlorophyll", "stomata", "guard cell"),
                needs_visual=True,
                visual_query="photosynthesis chloroplast stomata diagram",
            ),
            SubtopicSpec(
                "Heterotrophic Nutrition & Human Digestive System",
                ("heterotrophic", "amoeba", "alimentary", "digestive", "stomach", "small intestine", "villi", "bile"),
                needs_visual=True,
                visual_query="human digestive system alimentary canal labelled diagram",
            ),
            SubtopicSpec(
                "Respiration Pathways & Human Respiratory System",
                ("respiration", "pyruvate", "aerobic", "anaerobic", "alveoli", "haemoglobin"),
                needs_visual=True,
                visual_query="human respiratory system alveoli diagram",
            ),
            SubtopicSpec(
                "Transportation in Humans (Heart & Double Circulation) and Plants",
                ("heart", "double circulation", "artery", "vein", "xylem", "phloem", "transpiration"),
                needs_visual=True,
                visual_query="human heart chambers double circulation labelled diagram",
            ),
            SubtopicSpec(
                "Excretion in Humans (Nephron) and Plants",
                ("excretion", "kidney", "nephron", "reabsorption", "urine", "bowman"),
                needs_visual=True,
                visual_query="nephron kidney filtration labelled diagram",
            ),
        ),
        min_topics=5,
        min_explanation_chars=140,
        min_definitions=4,
        min_questions=4,
        require_diagrams=True,
        require_reactions=True,
        require_tables=True,
    ),
    "Nationalism in India": ChapterOutlineSpec(
        subject="Social Science",
        sub_discipline="History",
        chapter="Nationalism in India",
        required_subtopics=(
            SubtopicSpec(
                "First World War, Idea of Satyagraha & Rowlatt / Jallianwala Bagh",
                ("first world war", "satyagraha", "champaran", "kheda", "rowlatt", "jallianwala",
                 "प्रथम विश्व युद्ध", "सत्याग्रह", "चंपारण", "रॉलेट", "जलियाँवाला", "जलियांवाला"),
                needs_visual=True,
                visual_query="Jallianwala Bagh Amritsar 1919",
            ),
            SubtopicSpec(
                "Khilafat Issue & Non-Cooperation Movement (1920-1922)",
                ("khilafat", "non-cooperation", "nagpur", "chauri chaura", "खिलाफत", "असहयोग", "चौरी-चौरा", "चौरी चौरा"),
            ),
            SubtopicSpec(
                "Differing Strands within the Movement (Towns, Awadh, Tribals, Assam Plantations)",
                ("baba ramchandra", "awadh", "alluri sitaram raju", "gudem", "plantation", "inland emigration", "town",
                 "अवध", "बाबा रामचंद्र", "अल्लूरी सीताराम राजू", "बागान", "शहर", "ग्रामीण", "आदिवासी"),
            ),
            SubtopicSpec(
                "Civil Disobedience Movement & Dandi Salt March (1930)",
                ("simon commission", "lahore", "purna swaraj", "dandi", "salt march", "civil disobedience", "gandhi-irwin",
                 "साइमन", "पूर्ण स्वराज", "दांडी", "नमक यात्रा", "सविनय अवज्ञा", "गांधी-इरविन"),
                needs_visual=True,
                visual_query="Mahatma Gandhi Salt March Dandi 1930",
            ),
            SubtopicSpec(
                "Participation of Social Groups & Limits (Dalits, Poona Pact, Muslim League)",
                ("patidar", "dalit", "ambedkar", "poona pact", "muslim", "women", "limits",
                 "दलित", "अंबेडकर", "पूना पैक्ट", "सीमाएँ", "सीमाएं", "महिला", "मुस्लिम"),
            ),
            SubtopicSpec(
                "Sense of Collective Belonging (Bharat Mata, Folklore, Swaraj Flag)",
                ("collective belonging", "bharat mata", "abanindranath", "vande mataram", "folklore", "flag", "tricolour",
                 "सामूहिक", "भारत माता", "अवनींद्रनाथ", "वंदे मातरम", "लोक कथा", "लोककथा", "झंडा", "तिरंगा"),
                needs_visual=True,
                visual_query="Bharat Mata Abanindranath Tagore painting 1905",
            ),
        ),
        min_topics=4,
        min_explanation_chars=140,
        min_definitions=3,
        min_questions=4,
        require_diagrams=True,
        require_timeline=True,
        require_tables=True,
    ),
    "The Rise of Nationalism in Europe": ChapterOutlineSpec(
        subject="Social Science",
        sub_discipline="History",
        chapter="The Rise of Nationalism in Europe",
        required_subtopics=(
            SubtopicSpec(
                "French Revolution & Idea of the Nation (Sorrieu 1789-1804)",
                ("sorrieu", "french revolution", "napoleon", "civil code", "फ्रांसीसी क्रांति", "सोरियू", "नेपोलियन"),
                needs_visual=True,
                visual_query="Sorrieu Democratic Social Republics 1848",
            ),
            SubtopicSpec(
                "Making of Nationalism, Liberalism & Treaty of Vienna (1815)",
                ("liberalism", "zollverein", "treaty of vienna", "metternich", "mazzini", "यंग इटली", "वियना संधि"),
            ),
            SubtopicSpec(
                "Age of Revolutions (1830-1848) & Romanticism",
                ("romanticism", "greek", "frankfurt", "1848", "1830", "रूमानीवाद", "फ्रैंकफर्ट"),
            ),
            SubtopicSpec(
                "Unification of Germany and Italy",
                ("bismarck", "cavour", "garibaldi", "1871", "1861", "जर्मनी", "इटली", "बिस्मार्क"),
                needs_visual=True,
                visual_query="German Empire 1871 unification historical map",
            ),
            SubtopicSpec(
                "Visualising the Nation (Marianne & Germania) and Balkan Imperialism",
                ("marianne", "germania", "allegory", "balkan", "मारियान", "जर्मेनिया", "बाल्कन"),
                needs_visual=True,
                visual_query="Germania Philipp Veit painting 1848",
            ),
        ),
        min_topics=4,
        min_explanation_chars=130,
        min_definitions=3,
        min_questions=3,
        require_diagrams=True,
        require_timeline=True,
        require_tables=True,
    ),
    "Real Numbers": ChapterOutlineSpec(
        subject="Mathematics",
        sub_discipline="Number Systems",
        chapter="Real Numbers",
        required_subtopics=(
            SubtopicSpec(
                "Fundamental Theorem of Arithmetic & Prime Factorisation",
                ("fundamental theorem of arithmetic", "prime factor", "composite", "factor tree", "अंकगणित की आधारभूत प्रमेय"),
                needs_visual=True,
                visual_query="prime factorization factor tree diagram",
            ),
            SubtopicSpec(
                "HCF, LCM and Product Identity HCF(a, b) × LCM(a, b) = a × b",
                ("hcf", "lcm", "smallest power", "greatest power", "product", "म.स.", "ल.स."),
            ),
            SubtopicSpec(
                "Trailing Zeros & Composite Number Proofs (4^n, 6^n)",
                ("end with", "digit 0", "trailing zero", "4^n", "6^n", "composite"),
            ),
            SubtopicSpec(
                "Theorem p | a² => p | a and Irrationality Proofs (√2, √3, √5)",
                ("irrational", "contradiction", "coprime", "divides a", "अपरिमेय"),
            ),
        ),
        min_topics=4,
        min_explanation_chars=120,
        min_definitions=3,
        min_questions=4,
        require_diagrams=True,
        require_formulas=True,
        require_tables=True,
    ),
}


def get_chapter_outline_spec(topic: str, info: SubjectChapterInfo | None = None) -> ChapterOutlineSpec:
    """Return official chapter outline spec or a subject-adaptive spec for any CBSE Class 10 chapter."""
    det = info or detect_subject_and_chapter(topic)
    if det.chapter in _CHAPTER_OUTLINES:
        return _CHAPTER_OUTLINES[det.chapter]

    subj = det.subject or "CBSE Class 10"
    sub = det.sub_discipline or ""
    return ChapterOutlineSpec(
        subject=subj,
        sub_discipline=sub,
        chapter=det.chapter or topic,
        required_subtopics=(),
        min_topics=4,
        min_explanation_chars=110,
        min_definitions=2,
        min_questions=3,
        require_diagrams=(not det.is_math_problem_specific),
        require_timeline=(sub == "History"),
        require_formulas=(subj == "Mathematics" or sub == "Physics"),
        require_reactions=(sub == "Chemistry"),
        require_tables=True,
    )


def _chapter_searchable_text(chapter: StructuredStudyChapterSchema) -> str:
    parts: list[str] = [
        chapter.title,
        chapter.introduction,
        " ".join(chapter.learning_objectives),
        " ".join(chapter.chapter_checklist),
        " ".join(chapter.important_ncert_facts),
        " ".join(chapter.chapter_summary),
        " ".join(chapter.revision_summary),
    ]
    for t in chapter.topic_explanations:
        parts.extend([t.heading, t.explanation, " ".join(t.subtopics), " ".join(t.step_by_step_process), " ".join(t.examples)])
    for d in [*chapter.definitions, *chapter.important_terminology]:
        parts.extend([d.term, d.definition, d.example])
    for tl in chapter.timelines:
        parts.append(tl.title)
        parts.extend(f"{e.year} {e.event}" for e in tl.events)
    for tbl in chapter.tables:
        parts.append(tbl.caption)
        parts.extend(tbl.headers)
        for r in tbl.rows:
            parts.extend(r)
    for q in [*chapter.examples, *chapter.mcqs, *chapter.short_answer_questions, *chapter.long_answer_questions]:
        parts.extend([q.question, q.answer, " ".join(q.steps)])
    return " ".join(p for p in parts if p).lower()


def validate_chapter_coverage(
    chapter: StructuredStudyChapterSchema,
    *,
    topic: str = "",
    info: SubjectChapterInfo | None = None,
) -> ChapterCoverageReport:
    """Validate topic/subtopic completeness, explanation depth, visuals, and exam questions."""
    det = info or detect_subject_and_chapter(topic or chapter.title)
    spec = get_chapter_outline_spec(topic or chapter.title, det)
    full_low = _chapter_searchable_text(chapter)

    matched_subtopics: list[str] = []
    missing_subtopics: list[str] = []
    missing_diagrams: list[str] = []

    for sub in spec.required_subtopics:
        if any(kw.lower() in full_low for kw in sub.keywords):
            matched_subtopics.append(sub.label)
        else:
            missing_subtopics.append(sub.label)
            if sub.needs_visual:
                missing_diagrams.append(sub.label)

    weak_sections: list[str] = []
    for t in chapter.topic_explanations:
        total_len = len((t.explanation or "").strip()) + sum(len(s) for s in t.step_by_step_process) + sum(len(e) for e in t.examples)
        if total_len < spec.min_explanation_chars:
            weak_sections.append(t.heading)

    missing_requirements: list[str] = []
    if len(chapter.topic_explanations) < spec.min_topics:
        missing_requirements.append(
            f"Too few topic sections ({len(chapter.topic_explanations)} < {spec.min_topics} required)"
        )
    if not chapter.introduction or len(chapter.introduction.strip()) < 60:
        missing_requirements.append("Missing or overly brief chapter introduction")
    if len(chapter.learning_objectives) < 2:
        missing_requirements.append("Missing learning objectives")
    if len(chapter.definitions) + len(chapter.important_terminology) < spec.min_definitions:
        missing_requirements.append(
            f"Insufficient definitions/terminology ({len(chapter.definitions) + len(chapter.important_terminology)} < {spec.min_definitions})"
        )

    total_qs = (
        len(chapter.examples)
        + len(chapter.mcqs)
        + len(chapter.short_answer_questions)
        + len(chapter.long_answer_questions)
    )
    missing_questions: list[str] = []
    if total_qs < spec.min_questions:
        missing_questions.append(f"Need at least {spec.min_questions} solved questions/examples (found {total_qs})")

    visual_count = len(chapter.image_requirements) + sum(
        1 for t in chapter.topic_explanations if t.visual_requirement is not None
    )
    if spec.require_diagrams and visual_count == 0 and not missing_diagrams:
        missing_diagrams.append("At least 1 educational diagram/visual requirement")

    if spec.require_timeline and not chapter.timelines and not any(
        "timeline" in (tbl.caption or "").lower() or any("year" in h.lower() for h in tbl.headers)
        for tbl in chapter.tables
    ):
        missing_requirements.append("Missing History chronological timeline")

    if spec.require_formulas and not chapter.formulas:
        missing_requirements.append("Missing mathematical/scientific formulas")

    if spec.require_reactions and not chapter.reactions and "6co" not in full_low:
        missing_requirements.append("Missing balanced chemical/biological reactions")

    if not chapter.revision_summary and not chapter.chapter_summary:
        missing_requirements.append("Missing chapter summary / revision sheet")

    # Compute weighted coverage score (0.0 .. 1.0)
    checks_total = max(1, len(spec.required_subtopics) + 5)
    checks_passed = len(matched_subtopics)
    if len(chapter.topic_explanations) >= spec.min_topics:
        checks_passed += 1
    if not weak_sections and chapter.topic_explanations:
        checks_passed += 1
    if len(chapter.definitions) + len(chapter.important_terminology) >= spec.min_definitions:
        checks_passed += 1
    if not missing_questions:
        checks_passed += 1
    if (not spec.require_diagrams) or (visual_count > 0):
        checks_passed += 1

    coverage_score = round(min(1.0, checks_passed / checks_total), 3)
    is_complete = (
        not missing_subtopics
        and not weak_sections
        and not missing_questions
        and not missing_requirements
        and (not spec.require_diagrams or visual_count > 0)
    )

    recs: list[str] = []
    if missing_subtopics:
        recs.append("Add detailed topic explanations for: " + ", ".join(missing_subtopics))
    if weak_sections:
        recs.append("Expand short explanations with examples/steps for: " + ", ".join(weak_sections))
    if missing_questions:
        recs.extend(missing_questions)
    if missing_requirements:
        recs.extend(missing_requirements)
    if missing_diagrams:
        recs.append("Include educational diagrams/images for: " + ", ".join(missing_diagrams))

    return ChapterCoverageReport(
        is_complete=is_complete,
        coverage_score=coverage_score,
        chapter=spec.chapter,
        subject=spec.subject,
        matched_subtopics=matched_subtopics,
        missing_subtopics=missing_subtopics,
        weak_sections=weak_sections,
        missing_diagrams=missing_diagrams,
        missing_questions=missing_questions,
        missing_requirements=missing_requirements,
        recommendations=recs,
    )
