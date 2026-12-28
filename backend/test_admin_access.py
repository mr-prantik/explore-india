
import getpass

import httpx


BASE_URL = "http://127.0.0.1:8000"


def main():
    email = input("Parent email: ").strip()
    password = getpass.getpass("Parent password: ")

    with httpx.Client(base_url=BASE_URL) as client:
        login_response = client.post(
            "/api/auth/login",
            json={
                "email": input("Parent email: ").strip(),
                "password": password,
            },
        )

        print("\nLogin status:", login_response.status_code)

        if login_response.status_code != 200:
            print("Login failed:", login_response.json())
            return

        token = login_response.json()["access_token"]

        response = client.get(
            "/api/admin/knowledge-sources/",
            headers={
                "Authorization": f"Bearer {token}"
            },
        )

        print("Admin endpoint status:", response.status_code)
        print("Response:", response.json())


if __name__ == "__main__":
    main()
