import uuid

from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.models import (
    StoryPage,
    IllustrationAsset,
)

from app.schemas.illustration import (
    IllustrationAssetResponse,
    IllustrationGenerationResponse,
)

from app.services.ai.illustration_base import (
    IllustrationProviderResult,
)

from app.services.illustration_prompt import (
    IllustrationPageContext,
    IllustrationPromptResult,
    build_illustration_prompt,
)

from app.services.illustration_context import (
    load_illustration_page_context,
    IllustrationPageNotFoundError,
)

from app.services.illustration_validation import (
    NormalizedIllustration,
)

from app.services.illustration_integrity import (
    verify_illustration_asset,
)

from app.services.media.storage import (
    LocalMediaStorage,
)

from app.services.storybook_lifecycle import (
    require_administrator,
    lock_storybook_version,
)


class IllustrationPersistenceError(ValueError):
    """Raised when an illustration cannot be persisted."""


class IllustrationContextChangedError(
    IllustrationPersistenceError
):
    """Raised when context changes during generation."""


def persist_generated_illustration(
    db: Session,
    administrator_id: uuid.UUID,
    initial_context: IllustrationPageContext,
    initial_prompt: IllustrationPromptResult,
    provider_result: IllustrationProviderResult,
    normalized: NormalizedIllustration,
    storage: LocalMediaStorage,
) -> IllustrationGenerationResponse:
    """
    Persist a validated candidate illustration.

    This internal service must receive data from the
    trusted illustration generation workflow.

    This function owns its database transaction.
    Use a dedicated database session.

    It does not approve, attach or publish illustrations.
    """

    try:

        # 1. Validate internal service inputs.

        if not isinstance(
            initial_context,
            IllustrationPageContext,
        ):

            raise IllustrationPersistenceError(
                "Valid initial illustration context required."
            )

        if not isinstance(
            initial_prompt,
            IllustrationPromptResult,
        ):

            raise IllustrationPersistenceError(
                "Valid initial illustration prompt required."
            )

        if not isinstance(
            provider_result,
            IllustrationProviderResult,
        ):

            raise IllustrationPersistenceError(
                "Valid illustration provider result required."
            )

        if not isinstance(
            normalized,
            NormalizedIllustration,
        ):

            raise IllustrationPersistenceError(
                "Normalized illustration required."
            )

        if (
            initial_prompt.story_page_id
            != initial_context.story_page_id
        ):

            raise IllustrationPersistenceError(
                "Initial illustration page association "
                "is inconsistent."
            )

        if (
            provider_result.generated_at
            > datetime.now(timezone.utc)
        ):

            raise IllustrationPersistenceError(
                "Illustration generation timestamp "
                "is invalid."
            )

        # 2. Reverify administrator authorization.

        require_administrator(

            db,

            administrator_id,
        )

        # 3. Acquire existing storybook lifecycle locks.

        storybook, version = lock_storybook_version(

            db=db,

            version_id=(
                initial_context.story_version_id
            ),

            validate_dependencies=True,
        )

        if version.status != "draft":

            raise IllustrationContextChangedError(
                "Storybook version is no longer "
                "an editable draft."
            )

        if (
            storybook.id
            != initial_context.storybook_id
        ):

            raise IllustrationContextChangedError(
                "Parent storybook association changed."
            )

        # 4. Reload all trusted educational context
        # while the database locks are active.

        current_context = load_illustration_page_context(

            db=db,

            story_page_id=(
                initial_context.story_page_id
            ),

            require_draft=True,
        )

        if (
            current_context.story_version_id
            != initial_context.story_version_id
        ):

            raise IllustrationContextChangedError(
                "Storybook page association changed."
            )

        if (
            current_context.storybook_id
            != initial_context.storybook_id
        ):

            raise IllustrationContextChangedError(
                "Storybook association changed."
            )

        # 5. Rebuild the current generation prompt.

        current_prompt = build_illustration_prompt(
            current_context
        )

        if (

            current_prompt.page_context_fingerprint

            != initial_prompt.page_context_fingerprint

        ):

            raise IllustrationContextChangedError(
                "Illustration generation context changed "
                "while the image was being generated."
            )

        if current_prompt.prompt != initial_prompt.prompt:

            raise IllustrationContextChangedError(
                "Illustration generation prompt changed."
            )

        if (

            current_prompt.config_version

            != initial_prompt.config_version

        ):

            raise IllustrationContextChangedError(
                "Illustration configuration changed."
            )

        # 6. Reload the target story page.

        page = db.get(

            StoryPage,

            current_context.story_page_id,

            populate_existing=True,
        )

        if page is None:

            raise IllustrationPageNotFoundError(
                "Storybook page no longer exists."
            )

        if page.story_version_id != version.id:

            raise IllustrationContextChangedError(
                "Storybook page belongs to "
                "a different version."
            )

        # 7. Store the normalized illustration.

        stored = storage.store_illustration(
            normalized
        )

        # 8. Revalidate current permissions after
        # completing the filesystem operation.

        final_context = load_illustration_page_context(

            db=db,

            story_page_id=(
                current_context.story_page_id
            ),

            require_draft=True,
        )

        final_prompt = build_illustration_prompt(
            final_context
        )

        if (

            final_prompt.page_context_fingerprint

            != initial_prompt.page_context_fingerprint

            or final_prompt.prompt
            != initial_prompt.prompt

        ):

            raise IllustrationContextChangedError(
                "Illustration context changed "
                "before final persistence."
            )

        # 9. Construct the illustration asset.

        asset = IllustrationAsset(

            id=uuid.uuid4(),

            story_page_id=page.id,

            storage_backend=stored.storage_backend,

            storage_key=stored.storage_key,

            sha256_digest=stored.sha256_digest,

            content_type=stored.content_type,

            size_bytes=stored.size_bytes,

            width=normalized.width,

            height=normalized.height,

            provider_name=(
                provider_result.provider_name
            ),

            model_name=(
                provider_result.model_name
            ),

            prompt_snapshot=initial_prompt.prompt,

            page_context_fingerprint=(
                initial_prompt.page_context_fingerprint
            ),

            config_version=(
                initial_prompt.config_version
            ),

            # The storybook's proposed alternative
            # text still requires human verification.

            alt_text=page.alt_text,

            review_status="pending",

            reviewed_by=None,

            reviewed_at=None,

            review_notes=None,

            is_attached=False,

            generated_at=(
                provider_result.generated_at
            ),

            created_at=datetime.now(
                timezone.utc
            ),
        )

        # 10. Verify metadata and stored image integrity
        # before inserting the database record.

        verify_illustration_asset(

            asset=asset,

            context=final_context,

            storage=storage,
        )

        # 11. Persist as an unattached pending candidate.

        db.add(asset)

        db.flush()

        # Construct the API-safe response before commit.
        # No private filesystem paths are returned.

        response = IllustrationGenerationResponse(

            asset=(
                IllustrationAssetResponse.model_validate(
                    asset
                )
            ),
        )

        # 12. Commit the complete database transaction.

        db.commit()

        return response

    except Exception:

        db.rollback()

        raise