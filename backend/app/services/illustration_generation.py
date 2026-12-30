import uuid

from sqlalchemy.orm import Session

from app.models import StoryPage

from app.schemas.illustration import (
    IllustrationGenerationRequest,
    IllustrationGenerationResponse,
)

from app.services.ai.illustration_base import (
    IllustrationProvider,
    IllustrationProviderRequest,
    IllustrationProviderResult,
)

from app.services.illustration_context import (
    load_illustration_page_context,
    IllustrationPageNotFoundError,
)

from app.services.illustration_prompt import (
    IllustrationPageContext,
    IllustrationPromptResult,
    build_illustration_prompt,
)

from app.services.illustration_validation import (
    normalize_provider_illustration,
)

from app.services.illustration_persistence import (
    persist_generated_illustration,
    IllustrationContextChangedError,
)

from app.services.media.storage import (
    LocalMediaStorage,
    get_media_storage,
)

from app.services.storybook_lifecycle import (
    require_administrator,
    lock_storybook_version,
)


class IllustrationGenerationError(ValueError):
    """Raised when illustration generation cannot begin."""


def prepare_illustration_generation(
    db: Session,
    administrator_id: uuid.UUID,
    story_page_id: uuid.UUID,
) -> tuple[
    IllustrationPageContext,
    IllustrationPromptResult,
]:
    """
    Validate and prepare a consistent illustration
    generation context.

    Database locks are released before returning.

    Use a dedicated database session.
    """

    try:

        # 1. Reverify administrator identity.

        require_administrator(

            db,

            administrator_id,
        )

        # 2. Locate the target page.

        page = db.get(

            StoryPage,

            story_page_id,

            populate_existing=True,
        )

        if page is None:

            raise IllustrationPageNotFoundError(
                "Storybook page was not found."
            )

        version_id = page.story_version_id

        # 3. Acquire publication-compatible locks.

        storybook, version = lock_storybook_version(

            db=db,

            version_id=version_id,

            validate_dependencies=True,
        )

        if version.status != "draft":

            raise IllustrationGenerationError(
                "Illustrations can be generated only "
                "for draft storybook versions."
            )

        # 4. Load trusted educational context.

        context = load_illustration_page_context(

            db=db,

            story_page_id=story_page_id,

            require_draft=True,
        )

        if (

            context.story_version_id != version.id

            or context.storybook_id != storybook.id

        ):

            raise IllustrationContextChangedError(
                "Storybook page association "
                "changed during preparation."
            )

        # 5. Construct the immutable prompt result.

        prompt = build_illustration_prompt(
            context
        )

        return context, prompt

    finally:

        # Always release database locks before
        # the external image generation request.

        db.rollback()


def generate_storybook_illustration(
    db: Session,
    provider: IllustrationProvider,
    administrator_id: uuid.UUID,
    story_page_id: uuid.UUID,
    storage: LocalMediaStorage | None = None,
) -> IllustrationGenerationResponse:
    """
    End-to-end illustration candidate generation.

    This service:

    - Verifies administrator authorization.
    - Loads trusted educational context.
    - Builds an illustration prompt.
    - Generates an image using an AI provider.
    - Validates and normalizes the image.
    - Revalidates database context and permissions.
    - Stores the illustration privately.
    - Persists a pending illustration candidate.

    It does not approve, attach or publish illustrations.

    The caller owns the provider's lifecycle and is
    responsible for closing it.

    Use a dedicated database session.
    """

    request = IllustrationGenerationRequest(

        story_page_id=story_page_id,
    )

    if not isinstance(
        administrator_id,
        uuid.UUID,
    ):

        raise IllustrationGenerationError(
            "Valid administrator identifier required."
        )

    if not isinstance(
        provider,
        IllustrationProvider,
    ):

        raise IllustrationGenerationError(
            "Valid illustration provider required."
        )

    # 1. Prepare and validate educational context.
    #
    # This function releases its database transaction
    # before returning.

    context, prompt = prepare_illustration_generation(

        db=db,

        administrator_id=administrator_id,

        story_page_id=request.story_page_id,
    )

    # 2. Verify the storage configuration before
    # performing an external paid generation request.

    if storage is None:

        storage = get_media_storage()

    # 3. Convert the grounded prompt to a
    # provider-independent request.

    provider_request = (
        IllustrationProviderRequest.from_prompt_result(
            prompt
        )
    )

    # 4. Generate the image without database row locks.

    provider_result = provider.generate_illustration(
        provider_request
    )

    if not isinstance(
        provider_result,
        IllustrationProviderResult,
    ):

        raise IllustrationGenerationError(
            "Illustration provider returned "
            "an invalid result."
        )

    # 5. Perform independent image validation
    # and normalization.

    normalized = normalize_provider_illustration(
        provider_result
    )

    # 6. Reverify authorization and educational
    # context under the existing locking strategy.
    #
    # The persistence service owns the final
    # database transaction.

    return persist_generated_illustration(

        db=db,

        administrator_id=administrator_id,

        initial_context=context,

        initial_prompt=prompt,

        provider_result=provider_result,

        normalized=normalized,

        storage=storage,
    )