
import getpass
import httpx

BASE_URL = "http://127.0.0.1:8000"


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

        response = client.get(
            "/api/admin/knowledge-sources/",
            headers={
                "Authorization": f"Bearer {token}",
            },
        )

        print("Sources endpoint status:", response.status_code)

        if response.status_code != 200:
            print(response.json())
            return

        for source in response.json():
            print("\nPublisher:", source["publisher"])
            print("Status:", source["verification_status"])
            print("Policy URL:", source["policy_url"])
            print("Robots checked:", source["robots_checked_at"])
            print("Robots allowed:", source["robots_allowed"])
            print("Reviewed by:", source["reviewed_by"])
            print("Reviewed at:", source["reviewed_at"])
            print("Review notes:", source["review_notes"])


if __name__ == "__main__":
    main()
