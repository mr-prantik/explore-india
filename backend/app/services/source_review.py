
from datetime import datetime, timezone
from urllib.parse import urlsplit

import httpx
from sqlalchemy.orm import Session

from app.models.knowledge_source import KnowledgeSource
from app.services.knowledge_retrieval import (
    create_safe_client,
    check_robots_permission,
    validate_source_url,
)


VALID_STATUSES = {"pending", "approved", "rejected"}


def list_knowledge_sources(
    db: Session,
    status: str | None = None,
) -> list[KnowledgeSource]:
    """List registered knowledge sources."""

    if status is not None and status not in VALID_STATUSES:
        raise ValueError(
            "Invalid source verification status."
        )

    query = db.query(KnowledgeSource)

    if status is not None:
        query = query.filter(
            KnowledgeSource.verification_status == status
        )

    return query.order_by(
        KnowledgeSource.publisher
    ).all()


def check_source_robots_permission(
    source_url: str,
) -> tuple[bool, str]:
    """
    Check robots.txt using the shared secure retrieval service.

    Security controls:
    - Exact configured URL allowlist.
    - HTTPS-only connections.
    - Public IP validation.
    - DNS pinning.
    - TLS certificate verification.
    - No redirects.
    - No environment proxies.
    - Bounded robots.txt response size.
    """

    if not validate_source_url(source_url):
        return False, "Source URL is not configured or invalid."

    try:
        with create_safe_client(source_url) as client:

            return check_robots_permission(
                client,
                source_url,
            )

    except httpx.TimeoutException:
        return False, "Timed out while checking robots.txt."

    except httpx.HTTPError:
        return (
            False,
            "Could not verify robots.txt due to a network error.",
        )

    except (ValueError, OSError) as exc:
        return False, str(exc)


def review_knowledge_source(
    db: Session,
    source_id,
    decision: str,
    license_info: str | None = None,
    policy_url: str | None = None,
    review_notes: str | None = None,
    reviewed_by=None,
) -> KnowledgeSource:
    """
    Approve or reject a registered knowledge source.

    Approval requires:
    - Documented licensing or reuse policy.
    - Valid HTTPS policy URL.
    - Administrator review notes.
    - Successful secure robots.txt permission check.

    Source approval does not approve extracted knowledge facts.
    """

    if decision not in {"approved", "rejected"}:
        raise ValueError(
            "Decision must be approved or rejected."
        )

    source = db.query(KnowledgeSource).filter(
        KnowledgeSource.id == source_id
    ).first()

    if source is None:
        raise ValueError(
            "Knowledge source not found."
        )

    now = datetime.now(timezone.utc)

    if decision == "approved":

        if not license_info or not license_info.strip():
            raise ValueError(
                "Document the source's license or reuse policy."
            )

        if not policy_url or not policy_url.strip():
            raise ValueError(
                "Provide the URL of the source's terms or licensing policy."
            )

        try:
            parsed_policy_url = urlsplit(
                policy_url.strip()
            )

            valid_policy_url = (
                parsed_policy_url.scheme == "https"
                and bool(parsed_policy_url.hostname)
                and not parsed_policy_url.username
                and not parsed_policy_url.password
                and parsed_policy_url.port in (None, 443)
            )

        except (ValueError, TypeError):
            valid_policy_url = False

        if not valid_policy_url:
            raise ValueError(
                "Policy URL must be a valid HTTPS URL."
            )

        if not review_notes or not review_notes.strip():
            raise ValueError(
                "Record the evidence and restrictions in review notes."
            )

        robots_allowed, robots_message = (
            check_source_robots_permission(
                source.source_url
            )
        )

        source.robots_checked_at = now
        source.robots_allowed = robots_allowed

        if not robots_allowed:

            source.review_notes = (
                review_notes.strip()
                + "\nRobots check: "
                + robots_message
            )

            source.reviewed_by = reviewed_by
            source.reviewed_at = now
            source.verification_status = "pending"

            db.commit()
            db.refresh(source)

            raise ValueError(
                "Source was not approved: "
                + robots_message
            )

        source.license_info = license_info.strip()
        source.policy_url = policy_url.strip()

        source.review_notes = (
            review_notes.strip()
            + "\nRobots check: "
            + robots_message
        )

    else:

        source.review_notes = (
            review_notes.strip()
            if review_notes and review_notes.strip()
            else "Source rejected during administrator review."
        )

    source.verification_status = decision
    source.reviewed_by = reviewed_by
    source.reviewed_at = now

    db.commit()
    db.refresh(source)

    return source
