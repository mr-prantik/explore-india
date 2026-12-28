
import getpass
import httpx

BASE_URL = "http://127.0.0.1:8000"

SOURCE_ID = "cda4e55d-fc15-49b8-989e-8264356c9164"


def main():
    email = input("Admin email: ").strip()
    password = getpass.getpass("Admin password: ")

    with httpx.Client(base_url=BASE_URL) as client:
        login = client.post(
            "/api/auth/login",
            json={
                "email": email,
                "password": password,
            },
        )

        print("Login status:", login.status_code)

        if login.status_code != 200:
            print("Login failed.")
            return

        token = login.json()["access_token"]

        response = client.patch(
            f"/api/admin/knowledge-sources/{SOURCE_ID}/review",
            headers={
                "Authorization": f"Bearer {token}",
            },
            json={
                "decision": "approved",
                "license_info": "Reuse permitted for educational purposes.",
                "policy_url": "https://admin:password@culture.gov.in/",
                "review_notes": "Testing policy URL validation only.",
            },
        )

        print("Incomplete approval status:", response.status_code)
        print("Response:", response.json())

        sources = client.get(
            "/api/admin/knowledge-sources/",
            headers={
                "Authorization": f"Bearer {token}",
            },
        )

        if sources.status_code == 200:
            source = next(
                item for item in sources.json()
                if item["id"] == SOURCE_ID
            )

            print("Source status after test:",
                  source["verification_status"])


if __name__ == "__main__":
    main()
