
from datetime import datetime, timezone
from ipaddress import ip_address
from urllib.parse import urlsplit
from urllib.robotparser import RobotFileParser
import uuid

import httpx
import trafilatura
from bs4 import BeautifulSoup
from sqlalchemy.orm import Session

from app.data.approved_sources import APPROVED_SOURCES
from app.models.knowledge_source import KnowledgeSource

from app.services.safe_http_transport import (
    SafeHTTPTransport,
    resolve_public_addresses,
)

from app.services.source_permissions import (
    SourceOperation,
    SourcePermissionError,
    validate_source_permissions,
)


USER_AGENT = "ExploreIndiaKnowledgeBot/1.0"
REQUEST_TIMEOUT = 20.0

MAX_RESPONSE_BYTES = 2_000_000
MAX_ROBOTS_BYTES = 512_000
MAX_EXTRACTED_CHARACTERS = 20_000


CONFIGURED_URLS = {
    source["source_url"]
    for source in APPROVED_SOURCES
}

ALLOWED_HOSTS = {
    urlsplit(url).hostname
    for url in CONFIGURED_URLS
}


def validate_source_url(url: str) -> bool:
    """Accept only configured HTTPS source URLs."""

    try:
        parsed = urlsplit(url)

        if url not in CONFIGURED_URLS:
            return False

        if parsed.scheme != "https":
            return False

        if not parsed.hostname:
            return False

        if parsed.hostname not in ALLOWED_HOSTS:
            return False

        if parsed.username or parsed.password:
            return False

        if parsed.port not in (None, 443):
            return False

        try:
            ip_address(parsed.hostname)
            return False

        except ValueError:
            pass

        return True

    except (ValueError, TypeError):
        return False


def host_resolves_publicly(hostname: str) -> bool:
    """
    Compatibility helper for public IP validation.

    Actual connection security is enforced independently
    by SafeHTTPTransport.
    """

    try:
        resolve_public_addresses(hostname)
        return True

    except (OSError, ValueError):
        return False


def create_safe_client(url: str) -> httpx.Client:
    """Create a dedicated client using a pinned transport."""

    return httpx.Client(
        transport=SafeHTTPTransport(url),
        timeout=REQUEST_TIMEOUT,
        follow_redirects=False,
        trust_env=False,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "text/html, text/plain",
            "Accept-Encoding": "identity",
        },
    )


def read_limited_response(
    response: httpx.Response,
    max_bytes: int,
    error_message: str,
) -> bytes:
    """Read a streamed response within its size limit."""

    content = bytearray()

    for chunk in response.iter_bytes(
        chunk_size=8192
    ):

        if len(content) + len(chunk) > max_bytes:
            raise ValueError(error_message)

        content.extend(chunk)

    return bytes(content)


def check_robots_permission(
    client: httpx.Client,
    source_url: str,
) -> tuple[bool, str]:
    """Check robots.txt using a pinned HTTP client."""

    if not validate_source_url(source_url):
        return False, "Source URL is not configured."

    parsed = urlsplit(source_url)

    robots_url = (
        f"{parsed.scheme}://"
        f"{parsed.netloc}/robots.txt"
    )

    try:

        with client.stream(
            "GET",
            robots_url,
        ) as response:

            if response.status_code == 404:

                return True, "No robots.txt file found."

            if response.status_code == 403:

                return (
                    False,
                    "robots.txt access forbidden (HTTP 403); "
                    "permission cannot be verified.",
                )

            if response.status_code != 200:

                return (
                    False,
                    f"robots.txt returned unexpected HTTP "
                    f"{response.status_code}.",
                )

            robots_bytes = read_limited_response(
                response,
                MAX_ROBOTS_BYTES,
                "robots.txt exceeds the maximum allowed size.",
            )

            robots_text = robots_bytes.decode(
                "utf-8",
                errors="replace",
            )

        parser = RobotFileParser()

        parser.set_url(robots_url)

        parser.parse(
            robots_text.splitlines()
        )

        allowed = parser.can_fetch(
            USER_AGENT,
            source_url,
        )

        if not allowed:

            return (
                False,
                "Retrieval disallowed by robots.txt.",
            )

        return True, "Allowed by robots.txt."

    except httpx.TimeoutException:

        return False, "Timed out while checking robots.txt."

    except httpx.HTTPError:

        return (
            False,
            "Could not verify robots.txt due to a network error.",
        )

    except ValueError as exc:

        return False, str(exc)


def extract_page_metadata(
    html: str,
    source_url: str,
) -> dict:
    """Extract metadata and readable webpage content."""

    soup = BeautifulSoup(
        html,
        "html.parser",
    )

    title = (
        soup.title.get_text(" ", strip=True)
        if soup.title
        else None
    )

    description_tag = soup.find(
        "meta",
        attrs={"name": "description"},
    )

    description = (
        description_tag.get("content", "").strip()
        if description_tag
        else None
    )

    extracted_text = trafilatura.extract(
        html,
        include_comments=False,
        include_tables=False,
        favor_precision=True,
    )

    if not extracted_text:
        extracted_text = ""

    return {
        "page_title": title,
        "description": description,
        "source_url": source_url,
        "extracted_text": extracted_text[
            :MAX_EXTRACTED_CHARACTERS
        ],
        "fetched_at": datetime.now(
            timezone.utc
        ).isoformat(),
    }


def validate_retrieval_permission(
    db: Session,
    source: KnowledgeSource,
    expected_url: str,
) -> None:
    """
    Refresh the source's database state and verify
    that automated retrieval remains permitted.

    This function does not explicitly modify or commit
    database records.
    """

    db.refresh(source)

    if source.source_url != expected_url:

        raise SourcePermissionError(
            "Source URL changed during retrieval."
        )

    if not validate_source_url(source.source_url):

        raise SourcePermissionError(
            "Source URL is not configured or invalid."
        )

    validate_source_permissions(
        source,
        SourceOperation.RETRIEVAL,
    )


def retrieve_approved_sources(
    db: Session,
    knowledge_source_id: uuid.UUID | None = None,
) -> list[dict]:
    """
    Retrieve configured and approved knowledge sources.

    Security controls:
    - Mandatory database approval.
    - Explicit automated retrieval permission.
    - Valid licensing documentation.
    - Documented attribution requirements.
    - Permission expiration enforcement.
    - Database permission refresh before network access.
    - Permission revalidation after robots verification.
    - Permission revalidation before returning content.
    - Exact configured URL allowlist.
    - HTTPS-only connections.
    - Validated IP pinning.
    - TLS certificate verification.
    - No redirects or environment proxies.
    - robots.txt permission checks.
    - Bounded response sizes.

    This function does not approve sources,
    create knowledge facts, crawl external links,
    or store complete webpages.
    """

    query = db.query(
        KnowledgeSource
    ).populate_existing()

    if knowledge_source_id is not None:

        query = query.filter(
            KnowledgeSource.id == knowledge_source_id
        )

    registered_sources = query.all()

    results = []

    for source in registered_sources:

        source_url = source.source_url

        result = {
            "source_id": str(source.id),
            "publisher": source.publisher,
            "source_title": source.source_title,
            "source_url": source_url,
        }

        # -----------------------------------------
        # 1. Database approval is mandatory.
        # -----------------------------------------

        if source.verification_status != "approved":

            results.append({
                **result,
                "status": "skipped_pending_approval",
            })

            continue

        # -----------------------------------------
        # 2. Exact configured URL is mandatory.
        # -----------------------------------------

        if source_url not in CONFIGURED_URLS:

            results.append({
                **result,
                "status": "skipped_not_configured",
            })

            continue

        if not validate_source_url(source_url):

            results.append({
                **result,
                "status": "skipped_invalid_url",
            })

            continue

        # -----------------------------------------
        # 3. First permission checkpoint.
        #
        # No network client may be created before
        # documented retrieval permissions pass.
        # -----------------------------------------

        try:

            validate_retrieval_permission(
                db,
                source,
                source_url,
            )

        except SourcePermissionError as exc:

            results.append({
                **result,
                "status": "skipped_source_permissions",
                "details": str(exc),
            })

            continue

        # -----------------------------------------
        # 4. Create a dedicated pinned robots client.
        # -----------------------------------------

        try:

            robots_client = create_safe_client(
                source_url
            )

        except ValueError as exc:

            results.append({
                **result,
                "status": (
                    "skipped_non_public_or_unreachable_host"
                ),
                "details": str(exc),
            })

            continue

        # -----------------------------------------
        # 5. Verify current robots.txt permission.
        # -----------------------------------------

        with robots_client as client:

            robots_allowed, robots_message = (
                check_robots_permission(
                    client,
                    source_url,
                )
            )

        if not robots_allowed:

            results.append({
                **result,
                "status": "skipped_robots_policy",
                "details": robots_message,
            })

            continue

        # -----------------------------------------
        # 6. Second permission checkpoint.
        #
        # Permissions may have changed or expired
        # during robots.txt verification.
        # -----------------------------------------

        try:

            validate_retrieval_permission(
                db,
                source,
                source_url,
            )

        except SourcePermissionError as exc:

            results.append({
                **result,
                "status": "skipped_source_permissions",
                "details": str(exc),
            })

            continue

        # -----------------------------------------
        # 7. Resolve and pin the webpage connection.
        # -----------------------------------------

        try:

            page_client = create_safe_client(
                source_url
            )

        except ValueError as exc:

            results.append({
                **result,
                "status": (
                    "skipped_non_public_or_unreachable_host"
                ),
                "details": str(exc),
            })

            continue

        # -----------------------------------------
        # 8. Retrieve and extract webpage content.
        # -----------------------------------------

        try:

            with page_client as client:

                with client.stream(
                    "GET",
                    source_url,
                ) as response:

                    # Never follow redirects.

                    if 300 <= response.status_code < 400:

                        results.append({
                            **result,
                            "status": "skipped_redirect",
                        })

                        continue

                    response.raise_for_status()

                    content_type = response.headers.get(
                        "content-type",
                        "",
                    ).lower()

                    if "text/html" not in content_type:

                        results.append({
                            **result,
                            "status": (
                                "skipped_unsupported_content_type"
                            ),
                            "content_type": content_type,
                        })

                        continue

                    html_bytes = read_limited_response(
                        response,
                        MAX_RESPONSE_BYTES,
                        "Page exceeds the maximum allowed response size.",
                    )

                    encoding = (
                        response.encoding or "utf-8"
                    )

                    html = html_bytes.decode(
                        encoding,
                        errors="replace",
                    )

            page_data = extract_page_metadata(
                html,
                source_url,
            )

            if not page_data[
                "extracted_text"
            ].strip():

                results.append({
                    **result,
                    "status": "no_readable_content",
                })

                continue

            # -------------------------------------
            # 9. Final permission checkpoint.
            #
            # Do not release extracted content if
            # permissions changed during retrieval.
            # -------------------------------------

            try:

                validate_retrieval_permission(
                    db,
                    source,
                    source_url,
                )

            except SourcePermissionError as exc:

                results.append({
                    **result,
                    "status": "skipped_source_permissions",
                    "details": str(exc),
                })

                continue

            # -------------------------------------
            # 10. Return permitted retrieved content.
            # -------------------------------------

            results.append({
                **result,
                "status": "retrieved",
                "page": page_data,
            })

        except (
            httpx.HTTPError,
            ValueError,
            UnicodeError,
            LookupError,
        ) as exc:

            results.append({
                **result,
                "status": "retrieval_failed",
                "details": str(exc),
            })

    return results
