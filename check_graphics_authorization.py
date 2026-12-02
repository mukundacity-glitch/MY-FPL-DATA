"""Read-only input authorization and Telegram identity checks, never log secrets."""
import os
import sys
import requests

DRIVE_TRIO = ("GOOGLE_OAUTH_CLIENT_ID", "GOOGLE_OAUTH_CLIENT_SECRET", "GOOGLE_OAUTH_REFRESH_TOKEN")


def main():
    errors = []
    if not os.getenv("GOOGLE_DRIVE_OAUTH_JSON") and not all(os.getenv(name) for name in DRIVE_TRIO):
        print("::error::Missing Google model-input authorization: GOOGLE_DRIVE_OAUTH_JSON or the complete GOOGLE_OAUTH_* trio")
        errors.append("drive")
    else:
        try:
            from google_credentials import google_credentials
            credentials = google_credentials()
            # Verify that the authorization actually permits reading the Drive
            # metadata. Do not print file names or OAuth response bodies.
            result = requests.get("https://www.googleapis.com/drive/v3/files",
                                  headers={"Authorization": "Bearer " + credentials.token},
                                  params={"pageSize": 1, "fields": "files(id)"},
                                  timeout=(8, 20), allow_redirects=False)
            if result.status_code != 200:
                raise RuntimeError("Drive read permission not confirmed")
            print("PASS: model-input OAuth refresh and Drive metadata access")
        except Exception as exc:
            print("::error::Google model-input read authorization failed (" + type(exc).__name__ + ")")
            errors.append("drive")
    absent = [name for name in ("TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID") if not os.getenv(name)]
    for name in absent:
        print("::error::Missing " + name)
        errors.append(name)
    if not absent:
        try:
            base = "https://api.telegram.org/bot" + os.environ["TELEGRAM_BOT_TOKEN"]
            for method, params in (("getMe", {}), ("getChat", {"chat_id": os.environ["TELEGRAM_CHAT_ID"]})):
                response = requests.get(base + "/" + method, params=params, timeout=(8, 20),
                                        allow_redirects=False)
                if response.status_code != 200 or not response.json().get("ok"):
                    raise RuntimeError(method + " rejected")
                if method == "getMe" and response.json()["result"]["username"].casefold() != "fplvortexdailybot":
                    raise ValueError("Wrong configured bot")
                if method == "getChat" and response.json()["result"]["type"] not in ("channel", "private", "group", "supergroup"):
                    raise ValueError("Unsupported chat type")
            print("PASS: Telegram bot identity and configured chat read access (no send)")
        except Exception as exc:
            print("::error::Telegram read-only authorization failed (" + type(exc).__name__ + ")")
            errors.append("telegram")
    return bool(errors)


if __name__ == "__main__":
    sys.exit(main())
