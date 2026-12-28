
from app.services.ai.provider import get_ai_provider

from app.services.ai_fact_extraction import (
    extract_knowledge_facts,
)


# Developer-written sample material for testing only.
# This is not an approved educational source.

SOURCE_TEXT = """
Rajasthan is a state in northwestern India.
Jaipur is the capital of Rajasthan.

The Thar Desert covers a large part of western
Rajasthan.

The Aravalli Range extends across Rajasthan.

Rajasthan shares an international border with
Pakistan.

Mount Abu is a hill station located in Rajasthan.
"""

SOURCE_URL = "https://example.com/simulated-source"


def main():

    provider = get_ai_provider()

    try:

        print("=" * 60)
        print("EXPLORE INDIA - LIVE AI EXTRACTION")
        print("=" * 60)

        print("Provider:", type(provider).__name__)
        print("Model:", provider.model_name)
        print("Destination: Rajasthan")
        print("Category: Geography")

        print("\nSending extraction request to Gemini...")

        result = extract_knowledge_facts(
            provider=provider,
            source_text=SOURCE_TEXT,
            source_url=SOURCE_URL,
            destination_name="Rajasthan",
            category_name="Geography",
        )

        print("\n" + "=" * 60)
        print("EXTRACTION RESULTS")
        print("=" * 60)

        print(
            "Total candidates:",
            result["total_candidates"],
        )

        print(
            "Accepted candidates:",
            result["accepted_count"],
        )

        print(
            "Rejected candidates:",
            result["rejected_count"],
        )

        print(
            "Review status:",
            result["review_status"],
        )

        print("\nACCEPTED CANDIDATE FACTS")
        print("-" * 60)

        for index, fact in enumerate(
            result["accepted"],
            start=1,
        ):

            print(f"\nFact {index}:")
            print(fact.fact_text)

            print("Supporting evidence:")
            print(fact.evidence_excerpt)

            print("Source locator:")
            print(fact.source_locator)

        if result["rejected"]:

            print("\nREJECTED CANDIDATES")
            print("-" * 60)

            for rejected in result["rejected"]:
                print(rejected)

        if result["accepted_count"] == 0:

            raise RuntimeError(
                "No valid candidate facts were extracted."
            )

        print("\n" + "=" * 60)
        print("LIVE EXTRACTION SUCCESSFUL")
        print("Database writes: None")
        print("Facts approved: None")
        print("=" * 60)

    finally:

        provider.close()


if __name__ == "__main__":
    main()
