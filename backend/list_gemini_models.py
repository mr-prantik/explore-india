
from google import genai
from google.genai import types

from app.services.ai.config import get_ai_settings


def main():

    settings = get_ai_settings()

    client = genai.Client(
        api_key=(
            settings.GEMINI_API_KEY.get_secret_value()
        ),
        http_options=types.HttpOptions(
            timeout=30_000,
        ),
    )

    try:

        print("Available Gemini generation models:")
        print("-" * 60)

        count = 0

        for model in client.models.list():

            actions = model.supported_actions or []

            if "generateContent" not in actions:
                continue

            if "gemini" not in (model.name or "").lower():
                continue

            count += 1

            print("Model:", model.name)
            print("Display name:", model.display_name)
            print("Input token limit:", model.input_token_limit)
            print("Output token limit:", model.output_token_limit)
            print("Supported actions:", actions)
            print("-" * 60)

        print("Total generation models:", count)

    except Exception as exc:

        print("Model discovery failed.")
        print("Error type:", type(exc).__name__)

    finally:

        client.close()


if __name__ == "__main__":
    main()
