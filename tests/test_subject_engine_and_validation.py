"""Comprehensive multi-subject, validation, rendering, and geometry regression tests."""

from __future__ import annotations

from unittest.mock import Mock, patch
import pytest

from answer_validator import validate_and_clean_answer
from coach_client import CoachSettings, ask_study_coach_api, inspect_homework_image
from coach_formatter import format_coach_reply, split_whatsapp_message
from subject_engine import build_tutor_prompt, detect_question_profile
from telegram_bot import send_telegram_message, whatsapp_md_to_telegram_html


@pytest.mark.parametrize(
    ("question", "expected_subject", "expected_sub", "expected_qtype", "expected_lang"),
    [
        # Mathematics (3+ cases: Algebraic numerical, Geometry proof, Trigonometry)
        ("Solve the quadratic equation 2x^2 - 7x + 3 = 0 for x (3 marks)", "Mathematics Standard", "Algebra & Number Systems", "numerical", "English"),
        ("In triangle ABC, D and E are points on sides AB and AC respectively such that DE || BC. Prove that AD/DB = AE/EC.", "Mathematics Standard", "Geometry", "proof", "English"),
        ("If sin theta = 3/5, find the value of cos theta and tan theta.", "Mathematics Standard", "Trigonometry", "numerical", "English"),
        # Science (3 cases: Physics numerical, Chemistry reaction, Biology explanation)
        ("Calculate the current flowing through a 10 ohm resistor connected to a 5V battery.", "Science", "Physics", "numerical", "English"),
        ("Write the balanced chemical equation when magnesium ribbon burns in oxygen: 2Mg + O2 -> 2MgO.", "Science", "Chemistry", "explanation", "English"),
        ("Explain photosynthesis and the role of chlorophyll and stomata in autotrophic nutrition.", "Science", "Biology", "explanation", "English"),
        # Social Science (3+ cases: History, Geography, Political Science, Economics)
        ("Describe the role of Giuseppe Mazzini and Bismarck in the Rise of Nationalism in Europe (5 marks).", "Social Science", "History", "long_answer", "English"),
        ("Distinguish between Alluvial soil and Black soil in India with map reference.", "Social Science", "Geography", "map", "English"),
        ("Explain Power Sharing in Belgium and Sri Lanka with features of federalism.", "Social Science", "Political Science", "explanation", "English"),
        ("What is collateral and why do formal sector loans require terms of credit from RBI?", "Social Science", "Economics", "explanation", "English"),
        # English (3 cases: Literature, Grammar, Writing)
        ("Why did Lencho write A Letter to God in First Flight?", "English", "Literature", "literature", "English"),
        ("Change into indirect speech using reported speech rules: He said, 'I am busy.'", "English", "Grammar", "grammar", "English"),
        ("Write a formal letter to the editor highlighting irregular water supply in your locality.", "English", "Writing Skills", "writing", "English"),
        # Hindi (3 cases: Literature, Grammar, Writing)
        ("सूरदास के पद के आधार पर गोपियों की विरह-व्यथा स्पष्ट कीजिए। (क्षितिज)", "Hindi", "साहित्य (Literature)", "literature", "Hindi"),
        ("रचना के आधार पर वाक्य भेद तथा अलंकार की परिभाषा उदाहरण सहित लिखिए।", "Hindi", "व्याकरण (Grammar)", "grammar", "Hindi"),
        ("प्रदूषण की समस्या विषय पर अनुच्छेद लेखन लिखिए।", "Hindi", "लेखन (Writing Skills)", "writing", "Hindi"),
    ],
)
def test_automatic_subject_detection_all_subjects(
    question: str,
    expected_subject: str,
    expected_sub: str,
    expected_qtype: str,
    expected_lang: str,
):
    profile = detect_question_profile(question)
    assert profile.subject == expected_subject
    assert profile.sub_discipline == expected_sub
    assert profile.question_type == expected_qtype
    assert profile.language == expected_lang
    assert profile.needs_clarification is False

    prompt = build_tutor_prompt(question, profile)
    assert f"Detected Subject: {expected_subject}" in prompt
    if expected_subject == "Mathematics Standard":
        assert "*Step-by-Step Solution*" in prompt
    elif expected_subject == "Science" and expected_sub == "Physics":
        assert "*Given*" in prompt and "SI unit" in prompt
    elif expected_subject == "Science" and expected_sub == "Chemistry":
        assert "balanced chemical equation" in prompt.lower()
    elif expected_subject == "Science" and expected_sub == "Biology":
        assert "38 ATP" in prompt
    elif expected_subject == "Hindi":
        assert "देवनागरी हिंदी" in prompt


def test_ambiguous_text_asks_short_clarification():
    profile = detect_question_profile("chapter 3")
    assert profile.needs_clarification is True
    assert "subject and chapter" in profile.clarification_message.lower()

    # Does NOT assume Mathematics blindly on generic short query
    settings = CoachSettings(api_base="https://example.com/api", web_app_url="https://example.com")
    reply = ask_study_coach_api("solve this", settings)
    assert "complete question" in reply.lower() or "subject" in reply.lower()


def test_mandatory_geometry_regression_mnop_parallelogram():
    settings = CoachSettings(
        api_base="https://example.com/api",
        web_app_url="https://cbse-ai-study-coach-cbqj.vercel.app",
        gemini_api_key="gem_test_key",
    )

    # 1. Text-only with "In the given figure": must NOT call Gemini to fabricate a proof
    q_with_fig_ref = "In the given figure, MNOP is a parallelogram and AB || MP. Prove that QC || PO."
    with patch("coach_client._call_gemini") as mock_gem:
        reply1 = ask_study_coach_api(q_with_fig_ref, settings)
        mock_gem.assert_not_called()
    assert "diagram" in reply1.lower() or "figure" in reply1.lower()

    # 2. Text-only WITHOUT "In the given figure": still catches unspecified points A, B, C, Q
    q_without_fig_ref = "MNOP is a parallelogram and AB || MP. Prove that QC || PO."
    with patch("coach_client._call_gemini") as mock_gem:
        reply2 = ask_study_coach_api(q_without_fig_ref, settings)
        mock_gem.assert_not_called()
    assert "missing" in reply2.lower()
    assert "A, B, C, Q" in reply2

    # 3. With an uploaded diagram image, Vision inspects the figure using strict diagram rules
    valid_image_proof = (
        "*Given Information*\n"
        "• MNOP is a parallelogram (so MN ∥ PO and MP ∥ NO).\n"
        "• AB ∥ MP, where M lies on AO, P lies on BO, Q lies on MN extended, and C lies on AB.\n\n"
        "*To Prove*\n"
        "QC ∥ PO\n\n"
        "*Step-by-Step Solution*\n"
        "1. In △AOB, since MP ∥ AB, by BPT: OM/MA = OP/PB.\n"
        "2. From the diagram's intersection at Q and C, applying Converse of BPT gives QC ∥ PO.\n\n"
        "*Final Answer*\n"
        "Hence proved: QC ∥ PO."
    )
    with patch("coach_client._call_gemini", return_value=valid_image_proof) as mock_gem:
        img_reply = inspect_homework_image(b"fake_diagram", "image/jpeg", q_without_fig_ref, settings)
        prompt_sent = mock_gem.call_args.args[0][0]["text"]
        assert "Attached Media Inspection" in prompt_sent
        assert "NEVER infer geometric relationships from appearance alone" in prompt_sent
        assert "Hence proved: QC ∥ PO." in img_reply


def test_answer_validator_strips_self_corrections_duplicates_empty_sections_and_facts():
    profile = detect_question_profile("Explain aerobic respiration in humans (3 marks)")
    dirty = (
        "<internal_check>Checking ATP count</internal_check>\n"
        "*Definition*\n"
        "Aerobic respiration occurs in the presence of oxygen in mitochondria.\n\n"
        "*Definition*\n"
        "Aerobic respiration occurs in the presence of oxygen in mitochondria.\n\n"
        "*Empty Section*\n\n"
        "*Process*\n"
        "Wait, let us try again with another explanation.\n"
        "Actually, let's use another method to explain this.\n"
        "Glucose (6-C) breaks into pyruvate (3-C) in cytoplasm and yields 38 ATP in mitochondria.\n\n"
        "*Verification*\n"
    )
    res = validate_and_clean_answer(dirty, profile)
    assert "Checking ATP count" not in res.cleaned_text
    assert "Wait, let us try again" not in res.cleaned_text
    assert "Actually, let's use another method" not in res.cleaned_text
    assert "*Empty Section*" not in res.cleaned_text
    assert "*Verification*" not in res.cleaned_text
    assert res.cleaned_text.count("Aerobic respiration occurs in the presence of oxygen") == 1
    assert "38 ATP" not in res.cleaned_text or "does not prescribe 38 ATP" in res.cleaned_text


def test_markdown_table_hindi_unicode_telegram_html_and_section_splitting():
    table_and_hindi = (
        "### **तुलनात्मक तालिका (Alluvial vs Black Soil)**\n\n"
        "| Soil | Colour |\n"
        "| :--- | :--- |\n"
        "| Alluvial | Light grey |\n"
        "| Black | Deep black |\n\n"
        "*निष्कर्ष:* भारत में जलोढ़ मिट्टी सर्वाधिक उपजाऊ है।"
    )
    formatted = format_coach_reply(table_and_hindi)
    assert "```" in formatted
    assert "Alluvial" in formatted and "Light grey" in formatted
    assert "भारत में जलोढ़ मिट्टी सर्वाधिक उपजाऊ है।" in formatted

    html_out = whatsapp_md_to_telegram_html(formatted)
    assert "<pre>" in html_out
    assert "<b>निष्कर्ष:</b>" in html_out
    assert "<b>तुलनात्मक तालिका (Alluvial vs Black Soil)</b>" in html_out

    # Section-aware splitting preserves numbered steps / blocks intact
    sec1 = "1. *Step One*\n" + ("Equation x² + 2x + 1 = 0. " * 10)
    sec2 = "2. *Step Two*\n" + ("Therefore x = -1. " * 10)
    chunks = split_whatsapp_message(f"{sec1}\n\n{sec2}", max_chars=300)
    assert len(chunks) == 2
    assert chunks[0] == sec1.strip()
    assert chunks[1] == sec2.strip()

    # Telegram 400 fallback retries cleanly without HTML parse_mode
    bad_html_resp = Mock(status_code=400)
    ok_resp = Mock(status_code=200)
    ok_resp.raise_for_status.return_value = None
    ok_resp.json.return_value = {"ok": True}
    with patch("telegram_bot.requests.post", side_effect=[bad_html_resp, ok_resp]) as mock_post:
        res = send_telegram_message("tok", "123", "*Hello* <tag>")
        assert res == [{"ok": True}]
        assert mock_post.call_count == 2
        assert "parse_mode" not in mock_post.call_args_list[1].kwargs["json"]
