
import unittest

import httpx

from app.services.safe_http_transport import SafeHTTPTransport


class TestLiveHTTPS(unittest.TestCase):

    def test_valid_https_certificate(self):
        url = "https://example.com/"

        with httpx.Client(
            transport=SafeHTTPTransport(url),
            timeout=20.0,
            follow_redirects=False,
            trust_env=False,
        ) as client:

            response = client.get(url)

            print("HTTPS status:", response.status_code)

            self.assertEqual(response.status_code, 200)

    def test_expired_certificate(self):
        url = "https://expired.badssl.com/"

        with httpx.Client(
            transport=SafeHTTPTransport(url),
            timeout=20.0,
            follow_redirects=False,
            trust_env=False,
        ) as client:

            with self.assertRaises(httpx.ConnectError) as error:
                client.get(url)

            self.assertIn(
                "CERTIFICATE_VERIFY_FAILED",
                str(error.exception),
            )

    def test_wrong_hostname_certificate(self):
        url = "https://wrong.host.badssl.com/"

        with httpx.Client(
            transport=SafeHTTPTransport(url),
            timeout=20.0,
            follow_redirects=False,
            trust_env=False,
        ) as client:

            with self.assertRaises(httpx.ConnectError) as error:
                client.get(url)

            self.assertIn(
                "CERTIFICATE_VERIFY_FAILED",
                str(error.exception),
            )

    
    def test_actual_socket_destination(self):
        from ipaddress import ip_address

        url = "https://example.com/"
        transport = SafeHTTPTransport(url)

        validated_ips = {
            ip_address(address)
            for address in
            transport._pool._network_backend.validated_ips
        }

        with httpx.Client(
            transport=transport,
            timeout=20.0,
            follow_redirects=False,
            trust_env=False,
        ) as client:

            with client.stream("GET", url) as response:
                response.raise_for_status()

                network_stream = response.extensions.get(
                    "network_stream"
                )

                self.assertIsNotNone(network_stream)

                connected_socket = (
                    network_stream.get_extra_info("socket")
                )

                self.assertIsNotNone(connected_socket)

                peer_address = ip_address(
                    connected_socket.getpeername()[0]
                )

                print("Validated IPs:", validated_ips)
                print("Connected IP:", peer_address)
                print(
                    "IP pinning verified:",
                    peer_address in validated_ips,
                )

                self.assertIn(
                    peer_address,
                    validated_ips,
                )



if __name__ == "__main__":
    unittest.main(verbosity=2)
