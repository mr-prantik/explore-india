
from abc import ABC, abstractmethod

from app.schemas.ai_extraction import (
    FactExtractionResponse,
)


class AIProviderError(RuntimeError):
    """Raised when an AI provider cannot complete a request."""


class AIProvider(ABC):
    """Common interface for AI knowledge extraction providers."""

    @abstractmethod
    def extract_facts(
        self,
        source_text: str,
        destination_name: str,
        category_name: str,
    ) -> FactExtractionResponse:
        """
        Extract candidate facts from supplied source material.

        Returned facts are unverified and must undergo
        evidence validation and human review.
        """

        raise NotImplementedError
