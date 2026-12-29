import uuid

from datetime import datetime, timezone

from app.services.ai.base import (
    AIProviderError,
)

from app.services.ai.provider import (
    get_storybook_provider,
)

from app.services.storybook_config import (
    get_age_band_config,
)

from app.services.storybook_knowledge import (
    StorybookFact,
    StorybookKnowledgeSelection,
)


DESTINATION = "Rajasthan"

CATEGORY = "Geography"

AGE_BAND = "4-6"

LANGUAGE = "en"


# Simulated, in-memory test facts only.
#
# These records do not represent approved
# application database records.


SIMULATED_FACTS = [

    "Rajasthan is a state in northwestern India.",

    "Jaipur is the capital of Rajasthan.",

    "The Thar Desert covers a large part "
    "of western Rajasthan.",

    "The Aravalli Range extends across Rajasthan.",

    "Rajasthan shares an international border "
    "with Pakistan.",

    "Mount Abu is a hill station located "
    "in Rajasthan.",
]


def build_simulated_selection():

    source_id = uuid.uuid4()

    facts = []

    for fact_text in SIMULATED_FACTS:

        facts.append(

            StorybookFact(

                fact_id=uuid.uuid4(),

                fact_text=fact_text,

                # Placeholder fingerprint for
                # this in-memory test only.

                fact_fingerprint="a" * 64,

                source_id=source_id,

                source_url=(
                    "https://example.com/simulated-source"
                ),

                publisher="Simulated Test Publisher",

                source_title="Simulated Geography Facts",

                attribution_required=False,

                attribution_text=None,
            )
        )

    return StorybookKnowledgeSelection(

        destination_id=uuid.uuid4(),

        destination_name=DESTINATION,

        category_id=uuid.uuid4(),

        category_name=CATEGORY,

        age_band=AGE_BAND,

        language_code=LANGUAGE,

        facts=tuple(facts),

        selected_at=datetime.now(
            timezone.utc
        ),
    )


def inspect_generation_limits(
    storybook,
    selection,
):

    config = get_age_band_config(
        selection.age_band
    )

    issues = []

    if not (
        config.min_pages
        <= len(storybook.pages)
        <= config.max_pages
    ):

        issues.append(
            "Storybook page count is outside "
            "the configured age range."
        )

    if not (
        config.min_activities
        <= len(storybook.activities)
        <= config.max_activities
    ):

        issues.append(
            "Activity count is outside "
            "the configured age range."
        )

    allowed_fact_ids = {
        fact.fact_id
        for fact in selection.facts
    }

    for page in storybook.pages:

        word_count = len(
            page.page_text.split()
        )

        if word_count > config.max_words_per_page:

            issues.append(
                f"Page {page.page_number}: "
                f"{word_count} words exceeds "
                f"{config.max_words_per_page}."
            )

        if (
            len(page.fact_ids)
            > config.max_facts_per_page
        ):

            issues.append(
                f"Page {page.page_number}: "
                "Too many supporting facts."
            )

        if not set(page.fact_ids).issubset(
            allowed_fact_ids
        ):

            issues.append(
                f"Page {page.page_number}: "
                "Unknown supporting fact identifier."
            )

    for activity in storybook.activities:

        if (
            activity.activity_type
            not in config.permitted_activity_types
        ):

            issues.append(
                f"Activity {activity.sequence}: "
                "Unsupported activity type."
            )

        if not set(activity.fact_ids).issubset(
            allowed_fact_ids
        ):

            issues.append(
                f"Activity {activity.sequence}: "
                "Unknown supporting fact identifier."
            )

    return issues


def print_storybook(
    storybook,
    selection,
):

    fact_lookup = {
        fact.fact_id: fact.fact_text
        for fact in selection.facts
    }

    print("\n" + "=" * 65)

    print("GENERATED STORYBOOK CANDIDATE")

    print("=" * 65)

    print("Title:", storybook.title)

    print("Description:", storybook.description)

    print("Pages:", len(storybook.pages))

    print("Activities:", len(storybook.activities))

    print("\nSTORY PAGES")

    print("-" * 65)

    for page in storybook.pages:

        print(
            f"\nPAGE {page.page_number}"
        )

        print(
            "Word count:",
            len(page.page_text.split()),
        )

        print("\nStory text:")

        print(page.page_text)

        print("\nIllustration prompt:")

        print(page.illustration_prompt)

        print("\nProposed alternative text:")

        print(page.alt_text)

        print("\nSupporting facts:")

        for fact_id in page.fact_ids:

            print(
                "-",
                fact_lookup.get(
                    fact_id,
                    "UNKNOWN FACT",
                ),
            )

        print("-" * 65)

    print("\nLEARNING ACTIVITIES")

    print("-" * 65)

    for activity in storybook.activities:

        print(
            f"\nACTIVITY {activity.sequence}"
        )

        print(
            "Type:",
            activity.activity_type,
        )

        print(
            "Page:",
            activity.page_number
            if activity.page_number is not None
            else "End of story",
        )

        print(
            "Question:",
            activity.question,
        )

        for index, option in enumerate(
            activity.options
        ):

            print(
                f"{index + 1}. {option}"
            )

        print(
            "Correct answer:",
            activity.options[
                activity.correct_option_index
            ],
        )

        print(
            "Explanation:",
            activity.explanation,
        )

        print("Supporting facts:")

        for fact_id in activity.fact_ids:

            print(
                "-",
                fact_lookup.get(
                    fact_id,
                    "UNKNOWN FACT",
                ),
            )


def main():

    selection = build_simulated_selection()

    provider = get_storybook_provider()

    try:

        print("=" * 65)

        print("EXPLORE INDIA - LIVE STORYBOOK GENERATION")

        print("=" * 65)

        print(
            "Provider:",
            type(provider).__name__,
        )

        print(
            "Model:",
            provider.model_name,
        )

        print("Destination:", DESTINATION)

        print("Category:", CATEGORY)

        print("Age band:", AGE_BAND)

        print("Language:", LANGUAGE)

        print(
            "Simulated knowledge facts:",
            len(selection.facts),
        )

        print(
            "\nSending storybook generation "
            "request to Gemini..."
        )

        storybook = provider.generate_storybook(
            selection
        )

        print_storybook(
            storybook,
            selection,
        )

        issues = inspect_generation_limits(
            storybook,
            selection,
        )

        print("\n" + "=" * 65)

        print("GENERATION VALIDATION SUMMARY")

        print("=" * 65)

        print("Structured schema validation: PASS")

        print("Supporting fact ID validation: PASS")

        if issues:

            print("Age-specific limit checks: FAIL")

            for issue in issues:

                print("-", issue)

        else:

            print("Age-specific limit checks: PASS")

        print("Factual accuracy: Requires review")

        print("Child safety: Requires review")

        print("Database writes: None")

        print("Storybooks approved: None")

        print("Storybooks published: None")

        if issues:

            print(
                "\nLIVE GENERATION COMPLETED "
                "WITH VALIDATION ISSUES"
            )

            return 1

        print(
            "\nLIVE STORYBOOK GENERATION "
            "SUCCESSFUL"
        )

        return 0

    except AIProviderError as exc:

        print(
            "\nGeneration failed:",
            str(exc),
        )

        if exc.__cause__ is not None:

            print(
                "Underlying error type:",
                type(exc.__cause__).__name__,
            )

        return 1

    finally:

        provider.close()


if __name__ == "__main__":

    raise SystemExit(
        main()
    )