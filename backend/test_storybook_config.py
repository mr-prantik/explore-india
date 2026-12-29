import unittest

from dataclasses import FrozenInstanceError

from app.services.storybook_config import (
    AGE_BAND_CONFIGS,
    SUPPORTED_AGE_BANDS,
    SUPPORTED_LANGUAGES,
    DEFAULT_LANGUAGE,
    COMMON_WRITING_GUIDELINES,
    StorybookConfigurationError,
    get_age_band_config,
    validate_storybook_language,
    get_storybook_guidelines,
)


class TestStorybookConfig(unittest.TestCase):

    def test_supported_age_bands(self):

        self.assertEqual(
            SUPPORTED_AGE_BANDS,
            {"4-6", "7-8", "9-10"},
        )

    def test_age_4_6_configuration(self):

        config = get_age_band_config("4-6")

        self.assertEqual(config.min_pages, 4)
        self.assertEqual(config.max_pages, 6)
        self.assertEqual(config.max_words_per_page, 30)
        self.assertEqual(config.vocabulary_level, "simple")

    def test_age_7_8_configuration(self):

        config = get_age_band_config("7-8")

        self.assertEqual(config.min_pages, 5)
        self.assertEqual(config.max_pages, 8)
        self.assertEqual(config.max_words_per_page, 60)

    def test_age_9_10_configuration(self):

        config = get_age_band_config("9-10")

        self.assertEqual(config.min_pages, 6)
        self.assertEqual(config.max_pages, 10)
        self.assertEqual(config.max_words_per_page, 100)

    def test_invalid_age_band(self):

        with self.assertRaises(
            StorybookConfigurationError
        ):

            get_age_band_config("11-15")

    def test_invalid_age_band_type(self):

        for value in (None, 6, [], {}):

            with self.subTest(value=value):

                with self.assertRaises(
                    StorybookConfigurationError
                ):

                    get_age_band_config(value)

    def test_configuration_is_immutable(self):

        config = get_age_band_config("4-6")

        with self.assertRaises(FrozenInstanceError):

            config.max_pages = 100

    def test_configuration_mapping_is_immutable(self):

        with self.assertRaises(TypeError):

            AGE_BAND_CONFIGS["invalid"] = None

    def test_configuration_limits(self):

        for age_band in SUPPORTED_AGE_BANDS:

            with self.subTest(age_band=age_band):

                config = get_age_band_config(age_band)

                self.assertGreaterEqual(
                    config.min_pages,
                    1,
                )

                self.assertGreaterEqual(
                    config.max_pages,
                    config.min_pages,
                )

                self.assertGreater(
                    config.max_words_per_page,
                    0,
                )

                self.assertGreaterEqual(
                    config.max_context_facts,
                    config.max_facts_per_page,
                )

                self.assertGreaterEqual(
                    config.max_activities,
                    config.min_activities,
                )

    def test_default_language(self):

        self.assertEqual(DEFAULT_LANGUAGE, "en")

        self.assertIn(
            DEFAULT_LANGUAGE,
            SUPPORTED_LANGUAGES,
        )

    def test_supported_language(self):

        self.assertEqual(
            validate_storybook_language("en"),
            "en",
        )

    def test_language_normalization(self):

        self.assertEqual(
            validate_storybook_language(" EN "),
            "en",
        )

    def test_unsupported_language(self):

        with self.assertRaises(
            StorybookConfigurationError
        ):

            validate_storybook_language("invalid")

    def test_invalid_language_type(self):

        with self.assertRaises(
            StorybookConfigurationError
        ):

            validate_storybook_language(None)

    def test_shared_guidelines_preserved(self):

        for age_band in SUPPORTED_AGE_BANDS:

            guidelines = get_storybook_guidelines(
                age_band
            )

            for guideline in COMMON_WRITING_GUIDELINES:

                self.assertIn(
                    guideline,
                    guidelines,
                )

    def test_age_specific_guidelines(self):

        for age_band in SUPPORTED_AGE_BANDS:

            config = get_age_band_config(age_band)

            guidelines = get_storybook_guidelines(
                age_band
            )

            self.assertEqual(
                guidelines,
                COMMON_WRITING_GUIDELINES
                + config.writing_guidelines,
            )


if __name__ == "__main__":
    unittest.main(verbosity=2)