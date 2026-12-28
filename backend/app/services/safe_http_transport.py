
import socket
from ipaddress import ip_address
from urllib.parse import urlsplit

import httpcore
import httpx
from httpcore._backends.sync import SyncBackend


def validate_public_ip(address: str) -> str:
    """Validate and normalize a public IP address."""

    parsed_ip = ip_address(address)

    if (
        not parsed_ip.is_global
        or parsed_ip.is_private
        or parsed_ip.is_loopback
        or parsed_ip.is_link_local
        or parsed_ip.is_multicast
        or parsed_ip.is_reserved
        or parsed_ip.is_unspecified
        or getattr(parsed_ip, "is_site_local", False)
        or getattr(parsed_ip, "scope_id", None) is not None
    ):
        raise ValueError(
            "Prohibited connection IP address."
        )

    return str(parsed_ip)


class PinnedNetworkBackend(SyncBackend):
    """
    Connect only to validated IP addresses for a specific hostname.

    Preserve the original hostname for TLS certificate
    verification and SNI.
    """

    def __init__(
        self,
        hostname: str,
        validated_ips: list[str],
    ):
        self.hostname = hostname.lower().rstrip(".")

        if not validated_ips:
            raise ValueError(
                "At least one public IP is required."
            )

        addresses = [
            validate_public_ip(address)
            for address in validated_ips
        ]

        self.validated_ips = tuple(
            dict.fromkeys(addresses)
        )

    def connect_tcp(
        self,
        host: str,
        port: int,
        timeout: float | None = None,
        local_address: str | None = None,
        socket_options=None,
    ):
        requested_host = host.lower().rstrip(".")

        if requested_host != self.hostname:
            raise httpcore.ConnectError(
                "Connection hostname does not match "
                "validated hostname."
            )

        if port != 443:
            raise httpcore.ConnectError(
                "Only HTTPS connections on port 443 "
                "are permitted."
            )

        last_error = None

        for address in self.validated_ips:
            try:
                return super().connect_tcp(
                    host=address,
                    port=port,
                    timeout=timeout,
                    local_address=local_address,
                    socket_options=socket_options,
                )

            except (
                httpcore.ConnectError,
                httpcore.ConnectTimeout,
            ) as exc:
                last_error = exc

        raise httpcore.ConnectError(
            "Could not connect to any validated IP address."
        ) from last_error


def resolve_public_addresses(
    hostname: str,
) -> list[str]:
    """
    Resolve a hostname and reject it if any returned
    IP address is prohibited.
    """

    try:
        results = socket.getaddrinfo(
            hostname,
            443,
            type=socket.SOCK_STREAM,
        )

    except OSError as exc:
        raise ValueError(
            "Hostname resolution failed."
        ) from exc

    addresses = list(
        dict.fromkeys(
            result[4][0]
            for result in results
        )
    )

    if not addresses:
        raise ValueError(
            "Hostname did not resolve to an IP address."
        )

    validated_addresses = [
        validate_public_ip(address)
        for address in addresses
    ]

    return list(
        dict.fromkeys(validated_addresses)
    )


class SafeHTTPTransport(httpx.HTTPTransport):
    """
    HTTPX transport restricted to one validated HTTPS hostname.

    Create a new instance for each individual request.
    Do not share instances across concurrent requests
    or different hostnames.
    """

    def __init__(self, url: str):
        parsed = urlsplit(url)

        if (
            parsed.scheme != "https"
            or not parsed.hostname
            or parsed.username
            or parsed.password
            or parsed.port not in (None, 443)
        ):
            raise ValueError(
                "Only valid public HTTPS URLs are permitted."
            )

        hostname = parsed.hostname.lower().rstrip(".")

        # Resolve and validate before creating the transport.
        validated_ips = resolve_public_addresses(hostname)

        # Initialize HTTPX's standard TLS configuration.
        super().__init__(
            verify=True,
            trust_env=False,
            limits=httpx.Limits(
                max_connections=1,
                max_keepalive_connections=0,
            ),
        )

        # Preserve HTTPX's SSL context.
        ssl_context = self._pool._ssl_context

        # Close the original connection pool.
        self._pool.close()

        # Create a pool using the validated network backend.
        self._pool = httpcore.ConnectionPool(
            ssl_context=ssl_context,
            max_connections=1,
            max_keepalive_connections=0,
            keepalive_expiry=0,
            network_backend=PinnedNetworkBackend(
                hostname,
                validated_ips,
            ),
        )

        self.hostname = hostname

    def handle_request(
        self,
        request: httpx.Request,
    ) -> httpx.Response:

        url = request.url

        if url.scheme != "https":
            raise httpx.ConnectError(
                "Only HTTPS requests are permitted.",
                request=request,
            )

        if url.host.lower().rstrip(".") != self.hostname:
            raise httpx.ConnectError(
                "Request hostname does not match "
                "validated hostname.",
                request=request,
            )

        if url.port not in (None, 443):
            raise httpx.ConnectError(
                "Only HTTPS port 443 is permitted.",
                request=request,
            )

        if url.username or url.password:
            raise httpx.ConnectError(
                "URL credentials are not permitted.",
                request=request,
            )

        return super().handle_request(request)
