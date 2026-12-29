from dataclasses import dataclass
from types import MappingProxyType


class StorybookConfigurationError(ValueError):
    """Raised when a storybook configuration is unsupported."""


@dataclass(frozen=True)
class AgeBandConfig:

    age_band: str

    min_pages: int
    max_pages: int

    max_words_per_page: int

    max_facts_per_page: int
    max_context_facts: int

    min_activities: int
    max_activities: int

    vocabulary_level: str

    permitted_activity_types: tuple[str, ...]

    writing_guidelines: tuple[str, ...]


AGE_BAND_CONFIGS = MappingProxyType({

    "4-6": AgeBandConfig(
        age_band="4-6",

        min_pages=4,
        max_pages=6,

        max_words_per_page=30,

        max_facts_per_page=2,
        max_context_facts=12,

        min_activities=1,
        max_activities=2,

        vocabulary_level="simple",

        permitted_activity_types=(
            "multiple_choice",
            "true_false",
        ),

        writing_guidelines=(
            "Use short and simple sentences.",
            "Use familiar everyday words.",
            "Introduce one main idea at a time.",
            "Use warm and encouraging language.",
            "Make learning playful and imaginative.",
            "Explain unfamiliar names and concepts simply.",
            "Encourage curiosity without overwhelming the child.",
        ),
    ),

    "7-8": AgeBandConfig(
        age_band="7-8",

        min_pages=5,
        max_pages=8,

        max_words_per_page=60,

        max_facts_per_page=3,
        max_context_facts=18,

        min_activities=2,
        max_activities=3,

        vocabulary_level="developing",

        permitted_activity_types=(
            "multiple_choice",
            "true_false",
        ),

        writing_guidelines=(
            "Use clear and engaging sentences.",
            "Introduce new vocabulary with simple explanations.",
            "Connect unfamiliar concepts to everyday experiences.",
            "Describe important geographical and cultural details.",
            "Encourage observation and curiosity.",
            "Include simple comparisons where supported by facts.",
        ),
    ),

    "9-10": AgeBandConfig(
        age_band="9-10",

        min_pages=6,
        max_pages=10,

        max_words_per_page=100,

        max_facts_per_page=4,
        max_context_facts=24,

        min_activities=2,
        max_activities=4,

        vocabulary_level="intermediate",

        permitted_activity_types=(
            "multiple_choice",
            "true_false",
        ),

        writing_guidelines=(
            "Use engaging and age-appropriate explanations.",
            "Introduce subject-specific vocabulary with definitions.",
            "Explain relationships between verified concepts.",
            "Encourage independent thinking and observation.",
            "Include comparisons supported by supplied facts.",
            "Use questions that encourage reasoning.",
        ),
    ),
})


SUPPORTED_AGE_BANDS = frozenset(
    AGE_BAND_CONFIGS.keys()
)


# English is the initial generation language.
# Additional languages will be introduced
# after translation and validation support.

SUPPORTED_LANGUAGES = frozenset({
    "en",
})


DEFAULT_LANGUAGE = "en"


COMMON_WRITING_GUIDELINES = (

    "Write original educational content.",

    "Use only the supplied verified facts "
    "for real-world factual claims.",

    "Do not invent geographical, historical, "
    "cultural or scientific information.",

    "Use the magical travel train and child "
    "explorer as fictional storytelling guides.",

    "Clearly distinguish fictional storytelling "
    "from real-world educational information.",

    "Respect all Indian regions, languages, "
    "communities, traditions and cultures.",

    "Avoid stereotypes and discriminatory language.",

    "Avoid frightening, graphic or otherwise "
    "age-inappropriate content.",

    "Do not request personal information from children.",

    "Do not include advertisements, external links "
    "or purchasing instructions.",

    "Ensure activities can be answered using "
    "the supplied educational facts.",

    "Never present guesses as verified information.",
)


def get_age_band_config(
    age_band: str,
) -> AgeBandConfig:
    """Return the configuration for a supported age band."""

    if not isinstance(age_band, str):

        raise StorybookConfigurationError(
            "Age band must be a string."
        )

    if age_band not in SUPPORTED_AGE_BANDS:

        raise StorybookConfigurationError(
            "Unsupported age band."
        )

    return AGE_BAND_CONFIGS[age_band]


def validate_storybook_language(
    language_code: str,
) -> str:
    """Validate and normalize a generation language."""

    if not isinstance(language_code, str):

        raise StorybookConfigurationError(
            "Language code must be a string."
        )

    normalized = language_code.strip().lower()

    if normalized not in SUPPORTED_LANGUAGES:

        raise StorybookConfigurationError(
            "Unsupported storybook language."
        )

    return normalized


def get_storybook_guidelines(
    age_band: str,
) -> tuple[str, ...]:
    """Return shared and age-specific writing guidelines."""

    config = get_age_band_config(age_band)

    return (
        COMMON_WRITING_GUIDELINES
        + config.writing_guidelines
    )