
from app.services.ai.base import AIProvider
from app.services.knowledge_extraction import (
    process_fact_candidates,
)


def extract_knowledge_facts(
    provider: AIProvider,
    source_text: str,
    source_url: str,
    destination_name: str,
    category_name: str,
) -> dict:
    """
    Extract candidate facts using an AI provider and
    validate their supporting evidence.

    This function does not write to the database
    or approve any facts.
    """

    if not isinstance(source_text, str):
        raise ValueError(
            "Source text must be a string."
        )

    if not source_text.strip():
        raise ValueError(
            "Source text cannot be empty."
        )

    if not isinstance(source_url, str):
        raise ValueError(
            "Source URL must be a string."
        )

    if not source_url.strip():
        raise ValueError(
            "Source URL cannot be empty."
        )

    if not isinstance(destination_name, str):
        raise ValueError(
            "Destination name must be a string."
        )

    if not destination_name.strip():
        raise ValueError(
            "Destination name is required."
        )

    if not isinstance(category_name, str):
        raise ValueError(
            "Category name must be a string."
        )

    if not category_name.strip():
        raise ValueError(
            "Learning category is required."
        )

    response = provider.extract_facts(
        source_text=source_text,
        destination_name=destination_name,
        category_name=category_name,
    )

    candidates = [
        fact.model_dump()
        for fact in response.facts
    ]

    result = process_fact_candidates(
        candidates=candidates,
        source_text=source_text,
        source_url=source_url,
    )

    return {
        "destination": destination_name,
        "category": category_name,
        "source_url": source_url,
        "review_status": "pending",
        **result,
    }
