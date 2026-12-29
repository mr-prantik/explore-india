
from datetime import datetime, timezone
from enum import Enum
from urllib.parse import urlsplit

from app.models.knowledge_source import KnowledgeSource


class SourcePermissionError(ValueError):
    """Raised when a source lacks required usage permissions."""


class SourceOperation(str, Enum):

    APPROVAL = "approval"
    RETRIEVAL = "retrieval"
    AI_PROCESSING = "ai_processing"
    FACT_STORAGE = "fact_storage"
    STORYBOOK_GENERATION = "storybook_generation"


ALL_USAGE_PERMISSIONS = (
    "automated_retrieval_allowed",
    "ai_processing_allowed",
    "evidence_storage_allowed",
    "educational_adaptation_allowed",
    "commercial_use_allowed",
)


OPERATION_PERMISSIONS = {

    SourceOperation.APPROVAL:
        ALL_USAGE_PERMISSIONS,

    SourceOperation.RETRIEVAL: (
        "automated_retrieval_allowed",
    ),

    SourceOperation.AI_PROCESSING: (
        "automated_retrieval_allowed",
        "ai_processing_allowed",
    ),

    SourceOperation.FACT_STORAGE: (
        "automated_retrieval_allowed",
        "ai_processing_allowed",
        "evidence_storage_allowed",
    ),

    SourceOperation.STORYBOOK_GENERATION:
        ALL_USAGE_PERMISSIONS,
}


def validate_policy_url(policy_url: str | None) -> bool:
    """
    Validate the format of a licensing policy URL.

    This function does not fetch the URL or verify
    the legal contents of the policy.
    """

    if not isinstance(policy_url, str):
        return False

    policy_url = policy_url.strip()

    if not policy_url or len(policy_url) > 1000:
        return False

    if any(character.isspace() for character in policy_url):
        return False

    try:

        parsed = urlsplit(policy_url)

        return (
            parsed.scheme == "https"
            and bool(parsed.hostname)
            and parsed.username is None
            and parsed.password is None
            and parsed.port in (None, 443)
        )

    except (ValueError, TypeError):

        return False


def require_documentation(
    value,
    field_name: str,
    max_length: int,
) -> str:

    if not isinstance(value, str):

        raise SourcePermissionError(
            f"{field_name} is required."
        )

    normalized = value.strip()

    if not normalized:

        raise SourcePermissionError(
            f"{field_name} is required."
        )

    if len(normalized) > max_length:

        raise SourcePermissionError(
            f"{field_name} exceeds "
            f"{max_length} characters."
        )

    return normalized


def validate_aware_datetime(
    value,
    field_name: str,
):

    if not isinstance(value, datetime):

        raise SourcePermissionError(
            f"{field_name} must be a datetime."
        )

    if (
        value.tzinfo is None
        or value.utcoffset() is None
    ):

        raise SourcePermissionError(
            f"{field_name} must include timezone information."
        )


def validate_permission_expiry(
    permission_expires_at: datetime | None,
    now: datetime | None = None,
):

    if permission_expires_at is None:

        return

    if now is None:

        now = datetime.now(timezone.utc)

    validate_aware_datetime(
        now,
        "Current time",
    )

    validate_aware_datetime(
        permission_expires_at,
        "Permission expiration",
    )

    if permission_expires_at <= now:

        raise SourcePermissionError(
            "Source usage permissions have expired."
        )


def validate_attribution(
    attribution_required: bool | None,
    attribution_text: str | None,
):

    if (
        attribution_required is not True
        and attribution_required is not False
    ):

        raise SourcePermissionError(
            "Attribution requirements are unknown."
        )

    if attribution_required is True:

        require_documentation(
            attribution_text,
            "Attribution text",
            5000,
        )

    elif attribution_text is not None:

        require_documentation(
            attribution_text,
            "Attribution text",
            5000,
        )


def validate_required_permissions(
    source,
    operation: SourceOperation,
):

    try:

        operation = SourceOperation(operation)

    except (ValueError, TypeError):

        raise SourcePermissionError(
            "Unsupported source operation."
        ) from None

    required_permissions = (
        OPERATION_PERMISSIONS[operation]
    )

    for field_name in required_permissions:

        permission = getattr(
            source,
            field_name,
            None,
        )

        if permission is False:

            raise SourcePermissionError(
                f"{field_name} is explicitly denied."
            )

        if permission is not True:

            raise SourcePermissionError(
                f"{field_name} is unknown or invalid."
            )


def validate_permission_documentation(
    source,
    now: datetime | None = None,
):

    require_documentation(
        getattr(source, "license_name", None),
        "License name",
        200,
    )

    require_documentation(
        getattr(source, "license_info", None),
        "License information",
        5000,
    )

    if not validate_policy_url(
        getattr(source, "policy_url", None)
    ):

        raise SourcePermissionError(
            "Policy URL must be a valid HTTPS URL."
        )

    validate_attribution(
        getattr(source, "attribution_required", None),
        getattr(source, "attribution_text", None),
    )

    validate_permission_expiry(
        getattr(source, "permission_expires_at", None),
        now=now,
    )


def validate_approval_permissions(
    source,
    now: datetime | None = None,
):
    """
    Validate proposed licensing declarations before
    performing the secure robots.txt approval check.

    This does not approve or modify a database record.
    """

    validate_permission_documentation(
        source,
        now=now,
    )

    require_documentation(
        getattr(source, "review_notes", None),
        "Review notes",
        5000,
    )

    validate_required_permissions(
        source,
        SourceOperation.APPROVAL,
    )


def validate_source_permissions(
    source: KnowledgeSource | None,
    operation: SourceOperation,
    now: datetime | None = None,
):
    """
    Enforce usage permissions on an existing
    approved knowledge source.

    Unknown permissions fail closed.
    """

    if source is None:

        raise SourcePermissionError(
            "Knowledge source not found."
        )

    if now is None:

        now = datetime.now(timezone.utc)

    validate_aware_datetime(
        now,
        "Current time",
    )

    if source.verification_status != "approved":

        raise SourcePermissionError(
            "Knowledge source is not approved."
        )

    if source.robots_allowed is not True:

        raise SourcePermissionError(
            "Source robots permission is not confirmed."
        )

    validate_permission_documentation(
        source,
        now=now,
    )

    # Stored review notes may contain an appended
    # robots audit message, so they can exceed the
    # original request's 5000-character limit.

    notes = getattr(source, "review_notes", None)

    if not isinstance(notes, str) or not notes.strip():

        raise SourcePermissionError(
            "Source review notes are missing."
        )

    required_timestamps = {
        "permission_reviewed_at":
            getattr(source, "permission_reviewed_at", None),

        "reviewed_at":
            getattr(source, "reviewed_at", None),

        "robots_checked_at":
            getattr(source, "robots_checked_at", None),
    }

    for field_name, timestamp in (
        required_timestamps.items()
    ):

        validate_aware_datetime(
            timestamp,
            field_name,
        )

        if timestamp > now:

            raise SourcePermissionError(
                f"{field_name} cannot be in the future."
            )

    if (
        source.permission_expires_at is not None
        and source.permission_expires_at
        <= source.permission_reviewed_at
    ):

        raise SourcePermissionError(
            "Permission expiration precedes "
            "the permission review."
        )

    validate_required_permissions(
        source,
        operation,
    )


def is_source_permitted(
    source: KnowledgeSource | None,
    operation: SourceOperation,
    now: datetime | None = None,
) -> bool:
    """
    Boolean permission check for filtering
    and eligibility calculations.
    """

    try:

        validate_source_permissions(
            source,
            operation,
            now=now,
        )

        return True

    except SourcePermissionError:

        return False
