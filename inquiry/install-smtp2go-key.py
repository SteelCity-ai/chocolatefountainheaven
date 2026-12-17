#!/usr/bin/env python3
"""Install the SMTP2GO API key for the Chocolate Fountain Heaven inquiry service.

Run as root on the VPS. The script asks for the key without echoing it, writes
/etc/cfh-inquiry/smtp2go-api-key with owner root and mode 0600, and never
prints the key.
"""

import getpass
import os
import sys
from pathlib import Path

TARGET = Path("/etc/cfh-inquiry/smtp2go-api-key")


def main() -> int:
    if os.geteuid() != 0:
        print("Run this script as root.")
        return 1

    key = getpass.getpass("Paste the SMTP2GO API key (it will not be shown): ").strip()
    if not key:
        print("No key entered. Nothing changed.")
        return 1
    if any(character.isspace() for character in key):
        print("The key contains a space. Copy the key again. Nothing changed.")
        return 1

    TARGET.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    os.chmod(TARGET.parent, 0o700)

    temporary = TARGET.with_name(TARGET.name + ".tmp")
    descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
        handle.write(key + "\n")
    os.chown(temporary, 0, 0)
    os.chmod(temporary, 0o600)
    os.replace(temporary, TARGET)

    print(f"Saved the SMTP2GO API key to {TARGET} with mode 0600, owner root.")
    print("You can close this terminal.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
