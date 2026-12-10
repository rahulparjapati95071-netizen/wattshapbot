"""Phase 5 tests: multi-format RAG ingestion, deduplication, hybrid retrieval, citations, and metrics."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock

from docx import Document
from fpdf import FPDF

from database.session import get_db_session, init_database, reset_engine
from rag.citation_manager import format_insufficient_context_reply
from rag.document_parser import parse_document_file
from rag.embeddings import DeterministicHashEmbeddingProvider
from rag.ingestion import ingest_directory, ingest_file
from rag.rag_pipeline import answer_with_rag, evaluate_retrieval_metrics
from rag.retriever import hybrid_retrieve


def test_multiformat_document_parsers(tmp_path: Path):
    # TXT
    txt_p = tmp_path / "notes.txt"
    txt_p.write_text("Ohm's Law states V = IR.", encoding="utf-8")
    assert len(parse_document_file(txt_p)) == 1

    # CSV
    csv_p = tmp_path / "formulas.csv"
    csv_p.write_text("Name,Formula\nOhm's Law,V = IR\n", encoding="utf-8")
    assert "V = IR" in parse_document_file(csv_p)[0].content

    # HTML
    html_p = tmp_path / "topic.html"
    html_p.write_text("<html><head><title>Respiration</title></head><body><script>bad()</script><p>Pyruvate forms in cytoplasm.</p></body></html>", encoding="utf-8")
    parsed_html = parse_document_file(html_p)
    assert parsed_html[0].heading == "Respiration"
    assert "bad()" not in parsed_html[0].content

    # DOCX
    docx_p = tmp_path / "chapter.docx"
    d = Document()
    d.add_heading("Power Sharing", level=1)
    d.add_paragraph("Belgium accommodated linguistic diversity.")
    d.save(str(docx_p))
    parsed_docx = parse_document_file(docx_p)
    assert parsed_docx[0].heading == "Power Sharing"

    # PDF
    pdf_p = tmp_path / "sample.pdf"
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", size=12)
    pdf.cell(0, 10, "Nephron filters nitrogenous waste from blood.")
    pdf.output(str(pdf_p))
    parsed_pdf = parse_document_file(pdf_p)
    assert parsed_pdf[0].page_number == 1
    assert "Nephron" in parsed_pdf[0].content


def test_starter_pack_ingestion_dedup_hybrid_rag_citations_and_metrics(tmp_path: Path):
    db_url = f"sqlite:///{(tmp_path / 'rag.db').as_posix()}"
    reset_engine()
    init_database(db_url)
    provider = DeterministicHashEmbeddingProvider()
    kb_dir = Path(__file__).resolve().parents[1] / "knowledge_base" / "class10"

    with get_db_session(db_url) as session:
        stats1 = ingest_directory(session, kb_dir, embedding_provider=provider)
        assert stats1.documents_ingested == 5
        assert stats1.chunks_created >= 5

        # Incremental second run deduplicates all 5 files
        stats2 = ingest_directory(session, kb_dir, embedding_provider=provider)
        assert stats2.documents_ingested == 0
        assert stats2.documents_skipped_duplicate == 5

        # Hybrid retrieval finds Science Life Processes chunk
        hits = hybrid_retrieve(
            session,
            "Explain aerobic respiration pyruvate pathway in human cells",
            subject="Science",
            top_k=3,
            min_score=0.05,
            embedding_provider=provider,
        )
        assert len(hits) >= 1
        assert "pyruvate" in hits[0].content.lower()

        # Grounded RAG reply includes citations
        mock_router = MagicMock()
        mock_router.generate.return_value = MagicMock(
            text="Glucose breaks down into 3-carbon pyruvate in the cytoplasm [1].",
            model_version="gemini-2.5-flash",
        )
        res = answer_with_rag(
            session,
            "How does pyruvate form in respiration?",
            subject="Science",
            min_score=0.05,
            embedding_provider=provider,
            router=mock_router,
        )
        assert res.grounded is True
        assert "*Sources:*" in res.answer
        assert len(res.citations) >= 1

        # Ungrounded query refuses to fabricate
        no_hit = answer_with_rag(
            session,
            "Quantum chromodynamics Higgs boson lattice gauge",
            subject="Astronomy",
            min_score=0.5,
            embedding_provider=provider,
            router=mock_router,
            strict_grounding=True,
        )
        assert no_hit.grounded is False
        assert "does not establish" in no_hit.answer

    metrics = evaluate_retrieval_metrics(["c1", "c2", "c3"], {"c2", "c4"}, k=3)
    assert metrics["recall_at_k"] == 0.5
    assert metrics["mrr"] == 0.5
    assert "does not establish" in format_insufficient_context_reply("unknown")
    reset_engine()
