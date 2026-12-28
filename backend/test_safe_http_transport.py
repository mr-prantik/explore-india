
import unittest
from unittest.mock import patch

import httpx
import httpcore
from httpcore._backends.sync import SyncBackend

from app.services.safe_http_transport import (
    PinnedNetworkBackend,
    SafeHTTPTransport,
    resolve_public_addresses,
)


class TestSafeHTTPTransport(unittest.TestCase):

    def setUp(self):
        self.backend = PinnedNetworkBackend(
            "example.com",
            ["8.8.8.8"],
        )

    @patch.object(
        SyncBackend,
        "connect_tcp",
        autospec=True,
        return_value="MOCK_STREAM",
    )
    def test_numeric_ip_pinning(self, mock_connect):
        result = self.backend.connect_tcp(
            "example.com",
            443,
        )

        self.assertEqual(result, "MOCK_STREAM")
        self.assertEqual(
            mock_connect.call_args.kwargs["host"],
            "8.8.8.8",
        )

    @patch.object(SyncBackend, "connect_tcp")
    def test_hostname_mismatch(self, mock_connect):
        with self.assertRaises(httpcore.ConnectError):
            self.backend.connect_tcp(
                "other.example",
                443,
            )

        mock_connect.assert_not_called()

    @patch.object(SyncBackend, "connect_tcp")
    def test_invalid_port(self, mock_connect):
        with self.assertRaises(httpcore.ConnectError):
            self.backend.connect_tcp(
                "example.com",
                80,
            )

        mock_connect.assert_not_called()



class TestDNSValidation(unittest.TestCase):

    @patch("socket.getaddrinfo")
    def test_public_address(self, mock_dns):
        mock_dns.return_value = [
            (2, 1, 6, "", ("8.8.8.8", 443))
        ]

        self.assertEqual(
            resolve_public_addresses("example.com"),
            ["8.8.8.8"],
        )

    @patch("socket.getaddrinfo")
    def test_private_address(self, mock_dns):
        mock_dns.return_value = [
            (2, 1, 6, "", ("192.168.1.1", 443))
        ]

        with self.assertRaises(ValueError):
            resolve_public_addresses("example.com")

    @patch("socket.getaddrinfo")
    def test_mixed_public_private_addresses(self, mock_dns):
        mock_dns.return_value = [
            (2, 1, 6, "", ("8.8.8.8", 443)),
            (2, 1, 6, "", ("127.0.0.1", 443)),
        ]

        with self.assertRaises(ValueError):
            resolve_public_addresses("example.com")

    @patch("socket.getaddrinfo")
    def test_empty_dns_response(self, mock_dns):
        mock_dns.return_value = []

        with self.assertRaises(ValueError):
            resolve_public_addresses("example.com")

    @patch("socket.getaddrinfo")
    def test_dns_failure(self, mock_dns):
        mock_dns.side_effect = OSError("DNS failure")

        with self.assertRaises(ValueError):
            resolve_public_addresses("example.com")



    @patch("socket.getaddrinfo")
    def test_prohibited_addresses(self, mock_dns):
        prohibited_addresses = [
            "0.0.0.0",
            "127.0.0.1",
            "169.254.169.254",
            "100.64.0.1",
            "192.0.2.1",
            "198.51.100.1",
            "203.0.113.1",
            "224.0.0.1",
            "239.255.255.250",
            "240.0.0.1",
            "255.255.255.255",
            "::",
            "::1",
            "fe80::1",
            "fec0::1",
            "fc00::1",
            "ff02::1",
            "ff0e::1",
            "::ffff:127.0.0.1",
        ]

        for address in prohibited_addresses:
            with self.subTest(address=address):
                mock_dns.return_value = [
                    (2, 1, 6, "", (address, 443))
                ]

                with self.assertRaises(ValueError):
                    resolve_public_addresses("example.com")



class TestTransportSecurity(unittest.TestCase):

    def setUp(self):
        with patch(
            "app.services.safe_http_transport.resolve_public_addresses",
            return_value=["8.8.8.8"],
        ):
            self.transport = SafeHTTPTransport(
                "https://example.com"
            )

        self.addCleanup(self.transport.close)

    def test_direct_private_ip_rejected(self):
        with self.assertRaises(ValueError):
            PinnedNetworkBackend(
                "example.com",
                ["127.0.0.1"],
            )

    def test_empty_ip_list_rejected(self):
        with self.assertRaises(ValueError):
            PinnedNetworkBackend(
                "example.com",
                [],
            )

    def test_direct_multicast_ip_rejected(self):
        with self.assertRaises(ValueError):
            PinnedNetworkBackend(
                "example.com",
                ["224.0.0.1"],
            )

    @patch.object(httpx.HTTPTransport, "handle_request")
    def test_invalid_requests(self, mock_request):
        invalid_urls = [
            "http://example.com",
            "https://other.example",
            "https://example.com:8443",
            "https://user:password@example.com",
        ]

        for url in invalid_urls:
            with self.subTest(url=url):
                request = httpx.Request("GET", url)

                with self.assertRaises(httpx.ConnectError):
                    self.transport.handle_request(request)

        mock_request.assert_not_called()

    @patch.object(httpx.HTTPTransport, "handle_request")
    def test_valid_https_request(self, mock_request):
        mock_request.return_value = httpx.Response(200)

        request = httpx.Request(
            "GET",
            "https://example.com",
        )

        response = self.transport.handle_request(request)

        self.assertEqual(response.status_code, 200)
        mock_request.assert_called_once_with(request)

    def test_tls_configuration(self):
        import ssl

        context = self.transport._pool._ssl_context

        self.assertTrue(context.check_hostname)

        self.assertEqual(
            context.verify_mode,
            ssl.CERT_REQUIRED,
        )



if __name__ == "__main__":
    unittest.main(verbosity=2)
