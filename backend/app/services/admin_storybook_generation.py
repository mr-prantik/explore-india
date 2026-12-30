from typing import Any
from uuid import UUID

from sqlalchemy.orm import Session

from app.schemas.admin_storybook import (
    StorybookGenerationRequest,
)

from app.services.storybook_lifecycle import (
    require_administrator,
)

from app.services.storybook_generation import (
    generate_storybook_candidate,
)

from app.services.storybook_persistence import (
    persist_storybook,
)


def generate_admin_storybook(
    db: Session,
    provider: Any,
    administrator_id: UUID,
    destination_id: UUID,
    category_id: UUID,
    age_band: str,
    language_code: str = "en",
) -> dict:
    """
    Generate and persist a new administrator-controlled
    storybook draft.

    Workflow:

    1. Validate generation request parameters.
    2. Verify administrator authorization.
    3. End the authorization read transaction.
    4. Select eligible knowledge and generate a candidate.
    5. Validate the generated storybook.
    6. Recheck administrator authorization.
    7. Revalidate and persist the candidate as a draft.

    The existing generation and persistence services
    enforce knowledge eligibility, content validation,
    source permissions, traceability and version numbering.

    This service does not approve or publish storybooks.

    Use a dedicated database session because the
    generation and persistence services own their
    transaction boundaries.

    The caller owns the injected AI provider and
    is responsible for releasing its resources.
    """

    try:

        # ------------------------------------------------
        # 1. Validate generation request
        # ------------------------------------------------

        request = StorybookGenerationRequest(
            destination_id=destination_id,

            category_id=category_id,

            age_band=age_band,

            language_code=language_code,
        )

        # ------------------------------------------------
        # 2. Verify administrator authorization
        # ------------------------------------------------

        administrator = require_administrator(
            db=db,
            administrator_id=administrator_id,
        )

        # Preserve identity before ending the
        # authorization transaction.

        verified_administrator_id = (
            administrator.id
        )

        # ------------------------------------------------
        # 3. End the authorization read transaction
        # ------------------------------------------------

        # Do not keep database locks open while
        # waiting for an external AI provider.

        db.rollback()

        # ------------------------------------------------
        # 4. Generate and validate a candidate
        # ------------------------------------------------

        generation = generate_storybook_candidate(
            db=db,

            provider=provider,

            destination_id=request.destination_id,

            category_id=request.category_id,

            age_band=request.age_band,

            language_code=request.language_code,
        )

        # The generation service independently handles:
        #
        # - Eligible knowledge selection.
        # - Source permission checks.
        # - Gemini-compatible structured generation.
        # - Age-specific storybook validation.
        # - Supporting knowledge fact validation.
        # - Post-generation knowledge revalidation.

        # ------------------------------------------------
        # 5. Recheck administrator authorization
        # ------------------------------------------------

        # AI generation can take time. Administrator
        # access may have changed during that period.

        require_administrator(
            db=db,

            administrator_id=(
                verified_administrator_id
            ),
        )

        # Keep the administrator row lock during
        # the following persistence transaction.

        # ------------------------------------------------
        # 6. Persist the verified draft
        # ------------------------------------------------

        result = persist_storybook(
            db=db,
            generation=generation,
        )

        # Persistence owns the commit and independently
        # revalidates all knowledge dependencies.
        #
        # Return its existing response contract without
        # altering lifecycle status or approval metadata.

        return result

    except Exception:

        db.rollback()

        raise