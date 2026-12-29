from abc import ABC, abstractmethod

from app.schemas.ai_storybook import (
    StorybookGenerationResponse,
)

from app.services.storybook_knowledge import (
    StorybookKnowledgeSelection,
)


class StorybookAIProvider(ABC):
    """
    Common interface for AI storybook generation providers.

    Providers generate structured storybook candidates
    using selected educational knowledge facts.

    Generated content is not automatically approved
    or published.
    """

    @abstractmethod
    def generate_storybook(
        self,
        selection: StorybookKnowledgeSelection,
    ) -> StorybookGenerationResponse:
        """
        Generate an age-adaptive educational storybook.

        Implementations must:

        - Use only the supplied knowledge facts for
          real-world factual claims.

        - Follow age-specific writing guidelines.

        - Preserve supporting fact identifiers.

        - Return a validated structured response.

        - Avoid database writes.

        - Avoid automatically approving or publishing
          generated content.
        """

        raise NotImplementedError