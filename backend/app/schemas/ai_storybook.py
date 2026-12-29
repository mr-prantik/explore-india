from typing import Annotated, Literal
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)


# Global structural limits.
#
# Age-specific restrictions will be enforced
# separately using storybook_config.py.

MAX_STORY_PAGES = 10

MAX_STORY_ACTIVITIES = 4

MAX_FACT_REFERENCES = 4


StoryTitle = Annotated[
    str,
    StringConstraints(
        strict=True,
        strip_whitespace=True,
        min_length=1,
        max_length=200,
    ),
]


StoryDescription = Annotated[
    str,
    StringConstraints(
        strict=True,
        strip_whitespace=True,
        min_length=1,
        max_length=1000,
    ),
]


PageText = Annotated[
    str,
    StringConstraints(
        strict=True,
        strip_whitespace=True,
        min_length=1,
        max_length=2000,
    ),
]


IllustrationPrompt = Annotated[
    str,
    StringConstraints(
        strict=True,
        strip_whitespace=True,
        min_length=1,
        max_length=2000,
    ),
]


AlternativeText = Annotated[
    str,
    StringConstraints(
        strict=True,
        strip_whitespace=True,
        min_length=1,
        max_length=500,
    ),
]


ActivityQuestion = Annotated[
    str,
    StringConstraints(
        strict=True,
        strip_whitespace=True,
        min_length=1,
        max_length=500,
    ),
]


ActivityOption = Annotated[
    str,
    StringConstraints(
        strict=True,
        strip_whitespace=True,
        min_length=1,
        max_length=200,
    ),
]


ActivityExplanation = Annotated[
    str,
    StringConstraints(
        strict=True,
        strip_whitespace=True,
        min_length=1,
        max_length=500,
    ),
]


PageNumber = Annotated[
    int,
    Field(
        strict=True,
        ge=1,
        le=MAX_STORY_PAGES,
    ),
]


ActivitySequence = Annotated[
    int,
    Field(
        strict=True,
        ge=1,
        le=MAX_STORY_ACTIVITIES,
    ),
]


CorrectOptionIndex = Annotated[
    int,
    Field(
        strict=True,
        ge=0,
        le=3,
    ),
]


FactReferences = Annotated[
    list[UUID],
    Field(
        min_length=1,
        max_length=MAX_FACT_REFERENCES,
    ),
]


class StorybookPageCandidate(BaseModel):
    """
    One AI-generated educational story page.

    All pages require at least one supporting fact.
    """

    model_config = ConfigDict(
        extra="forbid",
    )

    page_number: PageNumber

    page_text: PageText

    illustration_prompt: IllustrationPrompt

    alt_text: AlternativeText

    fact_ids: FactReferences

    @field_validator("fact_ids")
    @classmethod
    def validate_unique_fact_ids(
        cls,
        fact_ids: list[UUID],
    ) -> list[UUID]:

        if len(fact_ids) != len(set(fact_ids)):

            raise ValueError(
                "Duplicate supporting fact IDs."
            )

        return fact_ids


class StorybookActivityCandidate(BaseModel):
    """
    One AI-generated educational activity.

    Correct answers use zero-based option indexes.

    A null page_number represents an end-of-story
    activity.
    """

    model_config = ConfigDict(
        extra="forbid",
    )

    sequence: ActivitySequence

    page_number: PageNumber | None

    activity_type: Literal[
        "multiple_choice",
        "true_false",
    ]

    question: ActivityQuestion

    options: Annotated[
        list[ActivityOption],
        Field(
            min_length=2,
            max_length=4,
        ),
    ]

    correct_option_index: CorrectOptionIndex

    explanation: ActivityExplanation

    fact_ids: FactReferences

    @field_validator("fact_ids")
    @classmethod
    def validate_unique_fact_ids(
        cls,
        fact_ids: list[UUID],
    ) -> list[UUID]:

        if len(fact_ids) != len(set(fact_ids)):

            raise ValueError(
                "Duplicate supporting fact IDs."
            )

        return fact_ids

    @field_validator("options")
    @classmethod
    def validate_unique_options(
        cls,
        options: list[str],
    ) -> list[str]:

        normalized = [
            " ".join(option.split()).casefold()
            for option in options
        ]

        if len(normalized) != len(set(normalized)):

            raise ValueError(
                "Activity options must be distinct."
            )

        return options

    @model_validator(mode="after")
    def validate_activity_format(self):

        if self.correct_option_index >= len(
            self.options
        ):

            raise ValueError(
                "Correct option index is out of range."
            )

        if self.activity_type == "true_false":

            if self.options != ["True", "False"]:

                raise ValueError(
                    "True/false activities must use "
                    "the options ['True', 'False']."
                )

        return self


class StorybookGenerationResponse(BaseModel):
    """
    Structured response from an AI storybook provider.

    This response is an unverified candidate,
    not a published storybook.
    """

    model_config = ConfigDict(
        extra="forbid",
    )

    title: StoryTitle

    description: StoryDescription

    pages: Annotated[
        list[StorybookPageCandidate],
        Field(
            min_length=1,
            max_length=MAX_STORY_PAGES,
        ),
    ]

    activities: Annotated[
        list[StorybookActivityCandidate],
        Field(
            min_length=1,
            max_length=MAX_STORY_ACTIVITIES,
        ),
    ]

    @model_validator(mode="after")
    def validate_storybook_structure(self):

        # Page numbering must be consecutive
        # and follow the returned page order.

        page_numbers = [
            page.page_number
            for page in self.pages
        ]

        expected_page_numbers = list(
            range(
                1,
                len(self.pages) + 1,
            )
        )

        if page_numbers != expected_page_numbers:

            raise ValueError(
                "Story pages must be numbered "
                "consecutively starting from 1."
            )

        # Activity sequencing must also follow
        # consecutive numbering.

        activity_sequences = [
            activity.sequence
            for activity in self.activities
        ]

        expected_sequences = list(
            range(
                1,
                len(self.activities) + 1,
            )
        )

        if activity_sequences != expected_sequences:

            raise ValueError(
                "Activity sequences must be consecutive "
                "starting from 1."
            )

        # Every page-linked activity must reference
        # an existing page.

        existing_pages = set(page_numbers)

        for activity in self.activities:

            if (
                activity.page_number is not None
                and activity.page_number not in existing_pages
            ):

                raise ValueError(
                    "Activity references a nonexistent page."
                )

        return self