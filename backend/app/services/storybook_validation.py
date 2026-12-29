import re

from dataclasses import dataclass

from pydantic import ValidationError

from app.schemas.ai_storybook import (
    StorybookGenerationResponse,
)

from app.services.storybook_config import (
    get_age_band_config,
    validate_storybook_language,
)

from app.services.storybook_knowledge import (
    StorybookKnowledgeSelection,
)


# Basic content hygiene patterns.
#
# These are not comprehensive child-safety filters.

EXTERNAL_LINK_PATTERN = re.compile(
    r"(?:https?://|www\.)\S+",
    flags=re.IGNORECASE,
)

EMAIL_PATTERN = re.compile(
    r"\b[A-Za-z0-9._%+-]+"
    r"@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"
)


@dataclass(frozen=True)
class StorybookValidationIssue:

    code: str

    location: str

    message: str


@dataclass(frozen=True)
class StorybookValidationReport:

    is_valid: bool

    issues: tuple[StorybookValidationIssue, ...]

    page_count: int

    activity_count: int

    page_word_counts: tuple[int, ...]

    distinct_fact_count: int

    requires_human_review: bool = True


class StorybookValidationError(ValueError):
    """Raised when a storybook fails automated validation."""

    def __init__(
        self,
        report: StorybookValidationReport,
    ):

        self.report = report

        super().__init__(
            f"Storybook validation failed with "
            f"{len(report.issues)} issue(s)."
        )


def count_words(text: str) -> int:
    """Count whitespace-separated words."""

    return len(
        text.split()
    )


def normalize_content(text: str) -> str:
    """Normalize text for exact duplicate detection."""

    return " ".join(
        text.split()
    ).casefold()


def check_content_hygiene(
    value: str,
    location: str,
    issues: list[StorybookValidationIssue],
):

    if EXTERNAL_LINK_PATTERN.search(value):

        issues.append(
            StorybookValidationIssue(

                code="external_link",

                location=location,

                message=(
                    "External links are not permitted."
                ),
            )
        )

    if EMAIL_PATTERN.search(value):

        issues.append(
            StorybookValidationIssue(

                code="email_address",

                location=location,

                message=(
                    "Email addresses are not permitted."
                ),
            )
        )


def inspect_storybook_candidate(
    candidate: StorybookGenerationResponse,
    selection: StorybookKnowledgeSelection,
) -> StorybookValidationReport:
    """
    Perform deterministic automated validation.

    This service does not approve content, verify semantic
    factual correctness, guarantee child safety or check
    current database source permissions.

    No database writes or AI requests are performed.
    """

    if not isinstance(
        candidate,
        StorybookGenerationResponse,
    ):

        raise ValueError(
            "Invalid storybook candidate."
        )

    if not isinstance(
        selection,
        StorybookKnowledgeSelection,
    ):

        raise ValueError(
            "Invalid storybook knowledge selection."
        )

    config = get_age_band_config(
        selection.age_band
    )

    validate_storybook_language(
        selection.language_code
    )

    issues = []

    # 1. Revalidate the candidate structure.
    #
    # Pydantic models may have been modified after
    # their initial construction.

    try:

        candidate = (
            StorybookGenerationResponse.model_validate(
                candidate.model_dump(
                    mode="python"
                )
            )
        )

    except ValidationError:

        return StorybookValidationReport(

            is_valid=False,

            issues=(
                StorybookValidationIssue(

                    code="invalid_structure",

                    location="storybook",

                    message=(
                        "Storybook structure is invalid."
                    ),
                ),
            ),

            page_count=0,

            activity_count=0,

            page_word_counts=(),

            distinct_fact_count=0,
        )

    # 2. Validate the selected knowledge context.

    allowed_fact_ids = {
        fact.fact_id
        for fact in selection.facts
    }

    if not allowed_fact_ids:

        issues.append(
            StorybookValidationIssue(

                code="empty_knowledge",

                location="knowledge",

                message="No supporting knowledge facts.",
            )
        )

    if len(allowed_fact_ids) != len(selection.facts):

        issues.append(
            StorybookValidationIssue(

                code="duplicate_context_fact",

                location="knowledge",

                message=(
                    "The selected knowledge contains "
                    "duplicate fact identifiers."
                ),
            )
        )

    if len(selection.facts) > config.max_context_facts:

        issues.append(
            StorybookValidationIssue(

                code="context_limit",

                location="knowledge",

                message=(
                    "Knowledge selection exceeds "
                    "the age-specific fact limit."
                ),
            )
        )

    # 3. Validate storybook page count.

    page_count = len(candidate.pages)

    if not (
        config.min_pages
        <= page_count
        <= config.max_pages
    ):

        issues.append(
            StorybookValidationIssue(

                code="page_count",

                location="pages",

                message=(
                    f"Expected between "
                    f"{config.min_pages} and "
                    f"{config.max_pages} pages."
                ),
            )
        )

    # 4. Validate activity count.

    activity_count = len(candidate.activities)

    if not (
        config.min_activities
        <= activity_count
        <= config.max_activities
    ):

        issues.append(
            StorybookValidationIssue(

                code="activity_count",

                location="activities",

                message=(
                    f"Expected between "
                    f"{config.min_activities} and "
                    f"{config.max_activities} activities."
                ),
            )
        )

    # 5. Inspect storybook metadata.

    check_content_hygiene(
        candidate.title,
        "title",
        issues,
    )

    check_content_hygiene(
        candidate.description,
        "description",
        issues,
    )

    # 6. Validate individual pages.

    page_word_counts = []

    seen_page_texts = set()

    presented_fact_ids = set()

    facts_available_by_page = {}

    for page in candidate.pages:

        location = (
            f"page[{page.page_number}]"
        )

        word_count = count_words(
            page.page_text
        )

        page_word_counts.append(
            word_count
        )

        if word_count > config.max_words_per_page:

            issues.append(
                StorybookValidationIssue(

                    code="page_word_limit",

                    location=location,

                    message=(
                        f"Page contains {word_count} words; "
                        f"limit is {config.max_words_per_page}."
                    ),
                )
            )

        if (
            len(page.fact_ids)
            > config.max_facts_per_page
        ):

            issues.append(
                StorybookValidationIssue(

                    code="page_fact_limit",

                    location=location,

                    message=(
                        "Page contains too many "
                        "supporting fact references."
                    ),
                )
            )

        unknown_fact_ids = (
            set(page.fact_ids)
            - allowed_fact_ids
        )

        if unknown_fact_ids:

            issues.append(
                StorybookValidationIssue(

                    code="unknown_page_fact",

                    location=location,

                    message=(
                        "Page references knowledge facts "
                        "outside the selected context."
                    ),
                )
            )

        normalized_text = normalize_content(
            page.page_text
        )

        if normalized_text in seen_page_texts:

            issues.append(
                StorybookValidationIssue(

                    code="duplicate_page_text",

                    location=location,

                    message="Duplicate story page text.",
                )
            )

        seen_page_texts.add(
            normalized_text
        )

        presented_fact_ids.update(
            set(page.fact_ids) & allowed_fact_ids
        )

        facts_available_by_page[
            page.page_number
        ] = frozenset(
            presented_fact_ids
        )

        check_content_hygiene(
            page.page_text,
            f"{location}.page_text",
            issues,
        )

        check_content_hygiene(
            page.illustration_prompt,
            f"{location}.illustration_prompt",
            issues,
        )

        check_content_hygiene(
            page.alt_text,
            f"{location}.alt_text",
            issues,
        )

    # 7. Validate individual learning activities.

    seen_questions = set()

    for activity in candidate.activities:

        location = (
            f"activity[{activity.sequence}]"
        )

        if (
            activity.activity_type
            not in config.permitted_activity_types
        ):

            issues.append(
                StorybookValidationIssue(

                    code="activity_type",

                    location=location,

                    message="Activity type is not permitted.",
                )
            )

        if (
            len(activity.fact_ids)
            > config.max_facts_per_page
        ):

            issues.append(
                StorybookValidationIssue(

                    code="activity_fact_limit",

                    location=location,

                    message=(
                        "Too many supporting fact references "
                        "for this age band."
                    ),
                )
            )

        unknown_fact_ids = (
            set(activity.fact_ids)
            - allowed_fact_ids
        )

        if unknown_fact_ids:

            issues.append(
                StorybookValidationIssue(

                    code="unknown_activity_fact",

                    location=location,

                    message=(
                        "Activity references knowledge facts "
                        "outside the selected context."
                    ),
                )
            )

        # Page-linked activities may use facts
        # introduced on that page or earlier pages.
        #
        # End-of-story activities may use facts
        # from the entire storybook.

        if activity.page_number is None:

            available_facts = presented_fact_ids

        else:

            available_facts = facts_available_by_page.get(
                activity.page_number,
                frozenset(),
            )

        if not set(activity.fact_ids).issubset(
            available_facts
        ):

            issues.append(
                StorybookValidationIssue(

                    code="untaught_activity_fact",

                    location=location,

                    message=(
                        "Activity references facts not yet "
                        "cited in the available story pages."
                    ),
                )
            )

        normalized_question = normalize_content(
            activity.question
        )

        if normalized_question in seen_questions:

            issues.append(
                StorybookValidationIssue(

                    code="duplicate_activity_question",

                    location=location,

                    message="Duplicate learning question.",
                )
            )

        seen_questions.add(
            normalized_question
        )

        check_content_hygiene(
            activity.question,
            f"{location}.question",
            issues,
        )

        check_content_hygiene(
            activity.explanation,
            f"{location}.explanation",
            issues,
        )

        for index, option in enumerate(
            activity.options
        ):

            check_content_hygiene(
                option,
                f"{location}.options[{index}]",
                issues,
            )

    # 8. Return an immutable validation report.

    return StorybookValidationReport(

        is_valid=not issues,

        issues=tuple(issues),

        page_count=page_count,

        activity_count=activity_count,

        page_word_counts=tuple(
            page_word_counts
        ),

        distinct_fact_count=len(
            presented_fact_ids
        ),

        requires_human_review=True,
    )


def validate_storybook_candidate(
    candidate: StorybookGenerationResponse,
    selection: StorybookKnowledgeSelection,
) -> StorybookValidationReport:
    """
    Fail closed when automated validation fails.

    A successful report permits subsequent draft
    processing, not approval or publication.
    """

    report = inspect_storybook_candidate(
        candidate,
        selection,
    )

    if not report.is_valid:

        raise StorybookValidationError(
            report
        )

    return report