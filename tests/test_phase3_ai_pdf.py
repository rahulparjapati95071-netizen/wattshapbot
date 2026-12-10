"""Phase 3 tests: AI model router fallback, structured JSON chapter generation, >12MB file upload, and PDF QA."""

from __future__ import annotations

import json
from unittest.mock import MagicMock, patch

from ai_engine import (
    ModelRouter,
    StructuredStudyChapterSchema,
    classify_intent,
    enforce_pyq_honesty,
    generate_structured_chapter,
    structured_chapter_to_study_document,
)
from coach_client import CoachSettings, inspect_homework_file
from config import AppConfig
from pdf_engine.image_placement import place_diagram_inline
from pdf_engine.pdf_builder import render_study_document_pdf
from pdf_engine.pdf_metadata import build_pdf_metadata
from pdf_engine.pdf_quality_check import validate_pdf_bytes
from pdf_templates import DiagramBlock


def test_model_router_fallback_chain_and_configurable_models(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "gem_1")
    monkeypatch.setenv("NVIDIA_KEY", "nv_1")
    monkeypatch.setenv("GEMINI_TEXT_MODEL", "gemini-custom-test")
    monkeypatch.setenv("NVIDIA_MODEL", "nvidia/custom-test")

    cfg = AppConfig.from_env()
    router = ModelRouter(cfg)

    nv_resp = MagicMock(
        status_code=200,
        json=lambda: {
            "choices": [{"message": {"content": "Answer via NVIDIA fallback"}}],
            "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
        },
    )
    nv_resp.raise_for_status = lambda: None

    def _fake_post(url: str, **kwargs):
        if "generativelanguage.googleapis.com" in url:
            raise RuntimeError("Gemini temporary failure")
        if "integrate.api.nvidia.com" in url:
            assert kwargs["json"]["model"] == "nvidia/custom-test"
            return nv_resp
        raise AssertionError(f"Unexpected URL {url}")

    with patch("ai_engine.model_router.requests.post", side_effect=_fake_post):
        out = router.generate("Explain Ohm's Law")
        assert out.provider == "nvidia_nim"
        assert out.model_version == "nvidia/custom-test"
        assert "NVIDIA fallback" in out.text


def test_structured_chapter_generation_pyq_honesty_and_hindi_pdf(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    sample_json = {
        "title": "CBSE Class 10 Science - जैव प्रक्रम (Life Processes)",
        "subject": "Science",
        "sub_discipline": "Biology",
        "chapter": "Life Processes",
        "language": "Hindi",
        "learning_objectives": ["पोषण और श्वसन को समझना"],
        "introduction": "जीवित रहने के लिए आवश्यक अनुरक्षण प्रक्रम जैव प्रक्रम कहलाते हैं।",
        "topic_explanations": [
            {
                "heading": "प्रकाश संश्लेषण (Photosynthesis)",
                "explanation": "हरे पौधे सूर्य के प्रकाश और क्लोरोफिल की उपस्थिति में ग्लूकोज़ बनाते हैं।",
                "step_by_step_process": ["प्रकाश ऊर्जा का अवशोषण", "जल का विघटन", "CO₂ का अपचयन"],
                "visual_requirement": {
                    "topic": "Photosynthesis",
                    "search_query": "photosynthesis chloroplast diagram",
                    "image_type": "labelled_diagram",
                    "placement": "after_topic_explanation",
                    "required_labels": ["Chloroplast", "Sunlight", "CO2"],
                    "priority": "high",
                },
            }
        ],
        "reactions": [
            {
                "name": "Photosynthesis Equation",
                "equation": r"6\mathrm{CO}_2 + 6\mathrm{H}_2\mathrm{O} \rightarrow \mathrm{C}_6\mathrm{H}_{12}\mathrm{O}_6 + 6\mathrm{O}_2",
                "conditions": "Sunlight, Chlorophyll",
            }
        ],
        "short_answer_questions": [
            {
                "question_type": "short_answer",
                "marks": "3M",
                "question": "वायवीय और अवायवीय श्वसन में अंतर लिखिए।",
                "answer": "वायवीय श्वसन ऑक्सीजन की उपस्थिति में होता है और अधिक ऊर्जा मुक्त करता है।",
                "is_verified_pyq": False,
                "source_reference": "AI-generated CBSE Class 10 practice question",
            }
        ],
        "revision_summary": ["जैव प्रक्रम केवल अनुरक्षण कार्य हैं।"],
    }
    mock_router = MagicMock()
    mock_router.generate.return_value = MagicMock(
        text=json.dumps(sample_json),
        model_version="gemini-2.5-flash",
    )

    schema, prompt_ver, model_ver = generate_structured_chapter("Life Processes", subject="Science", language="Hindi", router=mock_router)
    assert isinstance(schema, StructuredStudyChapterSchema)
    assert prompt_ver == "v2.1-cbse10"
    assert model_ver == "gemini-2.5-flash"

    doc = structured_chapter_to_study_document(schema)
    doc = place_diagram_inline(
        doc,
        DiagramBlock(title="Human Heart", diagram_key="human_heart", caption="Human Heart"),
        section_hint="प्रकाश संश्लेषण",
    )
    pdf_bytes, filename = render_study_document_pdf(doc, validate=True, enrich_visuals=False)
    assert filename.endswith(".pdf")
    report = validate_pdf_bytes(pdf_bytes).to_dict()
    assert report["ok"] is True
    assert report["page_count"] >= 3

    meta = build_pdf_metadata(doc, pdf_bytes, page_count=report["page_count"], model_version=model_ver, prompt_version=prompt_ver)
    assert meta.image_count >= 1
    assert meta.to_dict()["prompt_version"] == "v2.1-cbse10"

    assert classify_intent("draw a human heart diagram") == "diagram_generation"
    assert classify_intent("/pdf Electricity") == "pdf_generation"
    honest = enforce_pyq_honesty("CBSE Board 2023: State Ohm's Law.", verified_source=False)
    assert "practice question" in honest.lower()


def test_large_homework_pdf_uses_gemini_files_api():
    settings = CoachSettings(
        api_base="https://example.com/api",
        web_app_url="https://example.com",
        gemini_api_key="gem_key",
    )
    big_pdf = b"%PDF-1.4\n" + (b"0" * (13 * 1024 * 1024))
    with (
        patch("coach_client._upload_gemini_media_file", return_value="https://files.example/123") as mock_upload,
        patch("coach_client._call_gemini", return_value="*Solved*\nStep 1: Done.") as mock_gem,
    ):
        reply = inspect_homework_file(big_pdf, "application/pdf", "Solve Q1", settings, filename="big.pdf")
        assert "Solved" in reply
        mock_upload.assert_called_once()
        parts = mock_gem.call_args.args[0]
        assert parts[1]["file_data"]["file_uri"] == "https://files.example/123"
