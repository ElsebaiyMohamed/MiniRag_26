"""Generate a random API key and its SHA-256 digest."""

import hashlib
import secrets


def main() -> None:
    api_key = secrets.token_urlsafe(32)
    digest = hashlib.sha256(api_key.encode("utf-8")).hexdigest()
    print(f"API key (store securely; show to clients once): {api_key}")
    print(f"SHA-256 hash (store in API_KEYS): {digest}")


if __name__ == "__main__":
    main()
