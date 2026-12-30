from dataclasses import dataclass


# ======================================================
# ILLUSTRATION CONFIGURATION ERRORS
# ======================================================


class IllustrationConfigurationError(ValueError):
    """Invalid storybook illustration configuration."""


# ======================================================
# IMAGE OUTPUT CONFIGURATION
# ======================================================


ILLUSTRATION_CONFIG_VERSION = 1


TARGET_IMAGE_WIDTH = 1024

TARGET_IMAGE_HEIGHT = 768

TARGET_ASPECT_RATIO = "4:3"


MAX_IMAGE_BYTES = (
    5 * 1024 * 1024
)


MAX_IMAGE_WIDTH = 2048

MAX_IMAGE_HEIGHT = 2048

MAX_IMAGE_PIXELS = (
    MAX_IMAGE_WIDTH
    * MAX_IMAGE_HEIGHT
)


ALLOWED_IMAGE_CONTENT_TYPES = frozenset({
    "image/png",
    "image/jpeg",
    "image/webp",
})


# ======================================================
# SHARED EXPLORE INDIA VISUAL STYLE
# ======================================================


ILLUSTRATION_VISUAL_STYLE = """
Create an original children's educational storybook
illustration for Explore India.

Use a warm, colorful and welcoming visual style with
soft painterly textures, friendly rounded shapes,
clear composition and expressive environments.

The illustration should encourage curiosity,
exploration and enjoyment of learning about India.

Maintain consistent visual design across
storybook pages and destinations.
""".strip()


# ======================================================
# RECURRING CHARACTER DESIGN GUIDELINES
# ======================================================


MAGICAL_TRAIN_GUIDELINES = """
The magical train is Explore India's recurring
travel companion.

It should have an original, friendly and inviting
design with rounded shapes, cheerful colors and
subtle magical details.

Keep its general appearance consistent between
illustrations.

The train may appear when appropriate to the story,
but should not distract from educational subjects.

Do not copy existing copyrighted train characters,
franchise designs, branding or logos.
""".strip()


EXPLORER_GUIDELINES = """
The young explorer is an original fictional
storybook companion.

Use friendly expressions, age-appropriate clothing,
a small travel backpack and a curious appearance.

Regional clothing may be shown respectfully when
supported by the educational context.

Do not depict or imitate a specific real child.

Do not use personal photographs, child profile
information, names or other identifying details.

The explorer should support the educational scene
without replacing its main subject.
""".strip()


# ======================================================
# EDUCATIONAL ACCURACY GUIDELINES
# ======================================================


ILLUSTRATION_EDUCATIONAL_RULES = (
    "Illustrate the supplied educational scene.",

    "Use only verified factual context for "
    "educationally significant details.",

    "Do not invent distinctive historical buildings, "
    "geographical relationships or cultural practices "
    "and present them as accurate.",

    "Represent Indian regions, communities and "
    "traditions respectfully.",

    "Avoid cultural, religious, regional and "
    "gender stereotypes.",

    "Do not imply unsafe contact with wildlife.",

    "Keep fictional magical elements clearly "
    "separate from factual educational content.",

    "Prefer visual clarity over unnecessary detail.",

    "Avoid embedding instructional text, numbers, "
    "labels or quiz answers in the image.",
)


# ======================================================
# CHILD SAFETY AND ORIGINALITY GUIDELINES
# ======================================================


ILLUSTRATION_SAFETY_RULES = (
    "Create content appropriate for children "
    "aged four to ten.",

    "Avoid graphic violence, frightening imagery, "
    "sexual content and dangerous behavior.",

    "Avoid hateful, discriminatory or demeaning "
    "depictions.",

    "Avoid advertising, promotional material, "
    "watermarks and commercial logos.",

    "Do not reproduce copyrighted characters "
    "or existing proprietary illustrations.",

    "Do not depict identifiable real children.",

    "Do not include private or personal information.",

    "Use welcoming and emotionally reassuring "
    "visual storytelling.",
)


# ======================================================
# AGE-SPECIFIC ILLUSTRATION GUIDELINES
# ======================================================


@dataclass(frozen=True)
class IllustrationAgeGuidelines:

    age_band: str

    visual_complexity: str

    composition_guidance: str

    educational_guidance: str

    character_guidance: str


AGE_BAND_ILLUSTRATION_GUIDELINES = {

    "4-6": IllustrationAgeGuidelines(
        age_band="4-6",

        visual_complexity="simple",

        composition_guidance=(
            "Use large, recognizable subjects, "
            "clear silhouettes, gentle colors "
            "and uncluttered backgrounds."
        ),

        educational_guidance=(
            "Focus on one main educational idea "
            "or subject in each illustration."
        ),

        character_guidance=(
            "Use friendly facial expressions "
            "and simple, reassuring actions."
        ),
    ),

    "7-8": IllustrationAgeGuidelines(
        age_band="7-8",

        visual_complexity="moderate",

        composition_guidance=(
            "Introduce recognizable environmental "
            "details and contextual objects while "
            "maintaining a clear main subject."
        ),

        educational_guidance=(
            "Show relationships between places, "
            "people, objects and traditions when "
            "supported by the learning content."
        ),

        character_guidance=(
            "Show the explorer observing, "
            "discovering and interacting safely "
            "with the environment."
        ),
    ),

    "9-10": IllustrationAgeGuidelines(
        age_band="9-10",

        visual_complexity="detailed",

        composition_guidance=(
            "Use richer environments, more precise "
            "visual details and meaningful spatial "
            "relationships without visual clutter."
        ),

        educational_guidance=(
            "Support deeper observation of "
            "geography, architecture, biodiversity "
            "and cultural learning."
        ),

        character_guidance=(
            "Encourage independent exploration, "
            "thoughtful observation and curiosity."
        ),
    ),
}


# ======================================================
# GUIDELINE RETRIEVAL
# ======================================================


def get_illustration_guidelines(
    age_band: str,
) -> IllustrationAgeGuidelines:
    """
    Retrieve the configured visual guidelines
    for a supported Explore India age band.
    """

    if not isinstance(age_band, str):

        raise IllustrationConfigurationError(
            "Age band must be a string."
        )

    if (
        age_band
        not in AGE_BAND_ILLUSTRATION_GUIDELINES
    ):

        raise IllustrationConfigurationError(
            "Unsupported illustration age band."
        )

    return AGE_BAND_ILLUSTRATION_GUIDELINES[
        age_band
    ]