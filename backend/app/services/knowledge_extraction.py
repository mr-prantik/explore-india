
from dataclasses import dataclass
import re


MAX_FACT_LENGTH = 1000
MAX_EVIDENCE_LENGTH = 2000
MAX_SOURCE_LOCATOR_LENGTH = 500
MAX_FACTS_PER_PAGE = 30


@dataclass(frozen=True)
class ExtractedFact:
    fact_text: str
    evidence_excerpt: str
    source_locator: str


def normalize_text(text: str) -> str:
    """Normalize whitespace without changing meaning."""

    return re.sub(r"\s+", " ", text).strip()


def validate_candidate_fact(
    candidate: dict,
    source_text: str,
    source_url: str,
) -> ExtractedFact:
    """
    Validate an extracted fact and its supporting evidence.

    This checks structural validity and evidence presence.
    It does not establish factual accuracy.
    """

    if not isinstance(candidate, dict):
        raise ValueError(
            "Fact candidate must be a dictionary."
        )

    fact_text = candidate.get("fact_text")
    evidence = candidate.get("evidence_excerpt")

    if not isinstance(fact_text, str):
        raise ValueError("Fact text must be a string.")

    if not isinstance(evidence, str):
        raise ValueError("Evidence must be a string.")

    if not isinstance(source_text, str):
        raise ValueError("Source text must be a string.")

    if not isinstance(source_url, str):
        raise ValueError("Source URL must be a string.")

    fact_text = normalize_text(fact_text)
    evidence = normalize_text(evidence)
    normalized_source = normalize_text(source_text)

    if not fact_text:
        raise ValueError("Fact text cannot be empty.")

    if not evidence:
        raise ValueError("Evidence cannot be empty.")

    if not normalized_source:
        raise ValueError("Source text cannot be empty.")

    if not source_url.strip():
        raise ValueError("Source URL cannot be empty.")

    if len(fact_text) > MAX_FACT_LENGTH:
        raise ValueError(
            "Fact exceeds maximum allowed length."
        )

    if len(evidence) > MAX_EVIDENCE_LENGTH:
        raise ValueError(
            "Evidence exceeds maximum allowed length."
        )

    if len(source_url) > MAX_SOURCE_LOCATOR_LENGTH:
        raise ValueError(
            "Source locator exceeds maximum allowed length."
        )

    # Evidence must actually appear in the retrieved text.
    if evidence not in normalized_source:
        raise ValueError(
            "Evidence was not found in the source text."
        )

    return ExtractedFact(
        fact_text=fact_text,
        evidence_excerpt=evidence,
        source_locator=source_url,
    )


def process_fact_candidates(
    candidates: list[dict],
    source_text: str,
    source_url: str,
) -> dict:
    """
    Validate and deduplicate candidate facts.

    No database writes or automatic approvals occur here.
    """

    if not isinstance(candidates, list):
        raise ValueError(
            "Fact candidates must be provided as a list."
        )

    if len(candidates) > MAX_FACTS_PER_PAGE:
        raise ValueError(
            "Too many fact candidates for one page."
        )

    accepted = []
    rejected = []
    seen_facts = set()

    for index, candidate in enumerate(candidates):

        try:
            fact = validate_candidate_fact(
                candidate,
                source_text,
                source_url,
            )

            deduplication_key = (
                fact.fact_text.casefold()
            )

            if deduplication_key in seen_facts:
                rejected.append({
                    "index": index,
                    "reason": "Duplicate fact candidate.",
                })

                continue

            seen_facts.add(deduplication_key)

            accepted.append(fact)

        except ValueError as exc:

            rejected.append({
                "index": index,
                "reason": str(exc),
            })

    return {
        "accepted": accepted,
        "rejected": rejected,
        "total_candidates": len(candidates),
        "accepted_count": len(accepted),
        "rejected_count": len(rejected),
    }
