"""Create local settings once. Never overwrite credentials for an existing volume."""
from getpass import getpass
from pathlib import Path
from secrets import token_hex

from werkzeug.security import generate_password_hash


def main():
    path = Path(__file__).with_name(".env")
    if path.exists():
        print("Existing .env kept unchanged.")
        return
    password = getpass("New LOCAL admin password (12+ characters, input hidden): ")
    if len(password) < 12 or password != password.strip():
        raise SystemExit("Use 12+ characters without leading or trailing spaces.")
    if getpass("Repeat password: ") != password:
        raise SystemExit("Passwords do not match. Run setup again.")
    settings = {
        "SECRET_KEY": token_hex(32),
        "ADMIN_HASH_HEX": generate_password_hash(password).encode().hex(),
        "POSTGRES_PASSWORD": token_hex(24),
    }
    with path.open("x", encoding="ascii") as f:
        for key, value in settings.items():
            f.write(f"{key}={value}\n")
    print("Created .env. Local admin username: admin")


if __name__ == "__main__":
    main()
