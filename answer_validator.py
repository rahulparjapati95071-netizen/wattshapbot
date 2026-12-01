"""Academic validation, self-correction scrubbing, and response hygiene for CBSE Class 10 replies."""

from __future__ import annotations

from dataclasses import dataclass, field
import re

from coach_formatter import format_coach_reply
from subject_engine import QuestionClassification

_THINKING_TAG_RE = re.compile(
    r"<(?:internal_check|thinking|reasoning|scratchpad)>.*?</(?:internal_check|thinking|reasoning|scratchpad)>",
    re.DOTALL | re.IGNORECASE,
)

_SELF_CORRECTION_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\bwait,?\s+(?:let\s+us|let's|we\s+should|i\s+need\s+to)\s+(?:try\s+again|recheck|re-evaluate|recalculate|check)\b", re.IGNORECASE),
    re.compile(r"\bactually,?\s+(?:let's|let\s+us|we\s+can)\s+(?:use\s+another\s+method|try\s+a\s+different|re-do|start\s+over)\b", re.IGNORECASE),
    re.compile(r"\blet\s+me\s+correct\s+myself\b", re.IGNORECASE),
    re.compile(r"\bthis\s+(?:is\s+not|isn't)\s+working\b", re.IGNORECASE),
    re.compile(r"\blet's\s+use\s+the\s+standard\s+ratio\b", re.IGNORECASE),
    re.compile(r"\bmaybe\s+this\s+equation\s+is\s+correct\b", re.IGNORECASE),
    re.compile(r"\bon\s+second\s+thought\b", re.IGNORECASE),
    re.compile(r"\bhold\s+on,?\s+let\s+me\b", re.IGNORECASE),
    re.compile(r"\bi\s+made\s+a\s+mistake\s+above\b", re.IGNORECASE),
)

_HEADING_ONLY_RE = re.compile(r"^\s*\*[^*\n]{2,80}\*\s*:?\s*$")


@dataclass(frozen=True)
class ValidationResult:
    """Result of validating and cleaning a generated Study Coach answer."""

    ok: bool
    cleaned_text: str
    issues: list[str] = field(default_factory=list)


def _strip_meta_and_self_corrections(text: str) -> tuple[str, list[str]]:
    """Remove exposed scratchpad tags and internal self-correction sentences."""
    issues: list[str] = []
    cleaned = _THINKING_TAG_RE.sub("", text or "").strip()

    kept_lines: list[str] = []
    for line in cleaned.splitlines():
        matched_meta = any(pat.search(line) for pat in _SELF_CORRECTION_PATTERNS)
        if matched_meta:
            issues.append(f"Removed exposed self-correction: {line.strip()[:80]}")
            continue
        kept_lines.append(line)

    return "\n".join(kept_lines).strip(), issues


def _remove_duplicate_paragraphs(text: str) -> tuple[str, list[str]]:
    """Remove repeated identical or near-identical paragraphs."""
    issues: list[str] = []
    blocks = [b.strip() for b in re.split(r"\n{2,}", text or "") if b.strip()]
    seen_norm: set[str] = set()
    unique_blocks: list[str] = []

    for blk in blocks:
        norm = re.sub(r"[\s*_`•\-]+", " ", blk).strip().lower()
        # Only deduplicate substantive blocks (len >= 25) so short labels like "OR" are untouched
        if len(norm) >= 25 and norm in seen_norm:
            issues.append(f"Removed duplicate explanation block: {blk[:60]}")
            continue
        if len(norm) >= 25:
            seen_norm.add(norm)
        unique_blocks.append(blk)

    return "\n\n".join(unique_blocks), issues


def _prune_empty_sections(text: str) -> tuple[str, list[str]]:
    """Drop headings that have no body content before the next heading or EOF."""
    issues: list[str] = []
    lines = (text or "").splitlines()
    pruned: list[str] = []

    for idx, line in enumerate(lines):
        if _HEADING_ONLY_RE.match(line):
            # Look ahead to see if next non-empty line is another heading or EOF
            has_body = False
            for nxt in lines[idx + 1 :]:
                if not nxt.strip():
                    continue
                if not _HEADING_ONLY_RE.match(nxt):
                    has_body = True
                break
            if not has_body:
                issues.append(f"Pruned empty section heading: {line.strip()}")
                continue
        pruned.append(line)

    out = re.sub(r"\n{3,}", "\n\n", "\n".join(pruned)).strip()
    return out, issues


def _apply_ncert_fact_guards(text: str, profile: QuestionClassification) -> tuple[str, list[str]]:
    """Normalize known CBSE Class 10 NCERT factual pitfalls in chat answers."""
    issues: list[str] = []
    out = text

    if profile.subject in {"Science", "Auto-Detect from Attached File", "General CBSE Class 10"}:
        if re.search(r"\b38\s*ATP\b", out, re.IGNORECASE):
            out = re.sub(
                r"\b38\s*ATP\b",
                "a large amount of energy (note: NCERT Class 10 does not prescribe 38 ATP)",
                out,
                flags=re.IGNORECASE,
            )
            issues.append("Normalized '38 ATP' to NCERT Class 10 aerobic respiration treatment.")

    if profile.subject in {"Social Science", "General CBSE Class 10"}:
        if "dukes of 1848" in out.lower():
            out = re.sub(
                r"\(?\s*banned\s+by\s+(?:the\s+)?dukes\s+of\s+1848\s*\)?",
                "in 1848, banned by the Dukes of the German states",
                out,
                flags=re.IGNORECASE,
            )
            issues.append("Fixed garbled 1848 German Dukes historical phrase.")

    return out, issues


def _check_residual_formatting(text: str) -> list[str]:
    issues: list[str] = []
    if re.search(r"\\(?:frac|text|parallel|triangle|sqrt|left|right)\b", text):
        issues.append("Residual raw LaTeX command detected after formatting.")
    if re.search(r"\$\$", text):
        issues.append("Residual $$ LaTeX delimiter detected.")
    if re.search(r"=\s*$", text):
        issues.append("Response ends with an incomplete trailing '='.")
    return issues


def validate_and_clean_answer(
    raw_answer: str,
    profile: QuestionClassification,
    question: str = "",
) -> ValidationResult:
    """Validate, scrub, and format a Study Coach answer before Telegram delivery."""
    if not (raw_answer or "").strip():
        return ValidationResult(
            ok=False,
            cleaned_text="Sorry, I received an empty response. Please send your question again.",
            issues=["Empty response"],
        )

    issues: list[str] = []

    # 1. Strip internal check / thinking tags and exposed self-corrections
    step1, meta_issues = _strip_meta_and_self_corrections(raw_answer)
    issues.extend(meta_issues)

    # 2. Format JSON / LaTeX / Markdown / tables into clean chat text
    step2 = format_coach_reply(step1)

    # 3. Remove duplicate paragraphs
    step3, dup_issues = _remove_duplicate_paragraphs(step2)
    issues.extend(dup_issues)

    # 4. Prune empty headings/sections
    step4, empty_issues = _prune_empty_sections(step3)
    issues.extend(empty_issues)

    # 5. Apply NCERT Class 10 fact guards
    step5, fact_issues = _apply_ncert_fact_guards(step4, profile)
    issues.extend(fact_issues)

    # 6. Check residual formatting defects
    res_issues = _check_residual_formatting(step5)
    issues.extend(res_issues)

    # If a geometry proof had multiple self-corrections AND became too short/broken, ask for clarification instead of delivering junk
    if (
        profile.subject == "Mathematics Standard"
        and profile.question_type == "proof"
        and len(meta_issues) >= 2
        and len(step5) < 80
    ):
        return ValidationResult(
            ok=False,
            cleaned_text=(
                "I could not verify a complete, contradiction-free proof from the given information. "
                "Please upload a clearer photo of the diagram or confirm all given parallel lines and point positions."
            ),
            issues=issues + ["Unverified geometry proof withheld."],
        )

    return ValidationResult(
        ok=len(res_issues) == 0,
        cleaned_text=step5,
        issues=issues,
    )
