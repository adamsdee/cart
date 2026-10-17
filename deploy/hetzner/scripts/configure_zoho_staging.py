#!/usr/bin/env python3
"""Apply only staging OIDC settings from deployment secrets passed over stdin."""

import json
import os
from pathlib import Path
import sys
from urllib.parse import urlparse


def configure(path: Path, config: dict) -> None:
    # This helper is deliberately scoped to the one-account staging pilot.
    if str(path) != "/srv/cart-titan-staging/deploy/hetzner/backend.env":
        raise ValueError("staging backend.env required")
    enabled = config.get("enabled") == "true"
    updates = {"CART_TITAN_ZOHO_ENABLED": "true" if enabled else "false"}
    if enabled:
        for key in ("client_id", "client_secret", "metadata_url"):
            if not isinstance(config.get(key), str) or not config[key].strip():
                raise ValueError("Missing Zoho staging configuration: " + key)
        url = urlparse(config["metadata_url"])
        if url.scheme != "https" or not url.hostname or url.username or url.password:
            raise ValueError("HTTPS discovery URL required")
        updates.update(
            {
                "CART_TITAN_ZOHO_CLIENT_ID": config["client_id"],
                "CART_TITAN_ZOHO_CLIENT_SECRET": config["client_secret"],
                "CART_TITAN_ZOHO_SERVER_METADATA_URL": config["metadata_url"],
                "CART_TITAN_ZOHO_ALLOWED_EMAILS": "admin@buybetter.ng",
                "CART_TITAN_ZOHO_REDIRECT_URI": "https://orders-staging.buybetter.ng/api/auth/zoho/callback",
                "CART_TITAN_APP_BASE_URL": "https://orders-staging.buybetter.ng/",
                "CART_TITAN_AUTH_COOKIE_SECURE": "true",
            }
        )
    lines = [
        line
        for line in path.read_text().splitlines()
        if line.split("=", 1)[0].strip() not in updates
    ]
    # Compose expands dollar signs inside double-quoted env values; escape them.
    lines.extend(
        key + "=" + json.dumps(value.replace("$", "$$"))
        for key, value in updates.items()
    )
    temp = path.with_suffix(".env.zoho.tmp")
    fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as handle:
        handle.write("\n".join(lines) + "\n")
    temp.chmod(0o600)
    os.replace(temp, path)
    print("Staging Zoho configuration applied; enabled=" + str(enabled).lower())


if __name__ == "__main__":
    configure(Path(sys.argv[1]), json.load(sys.stdin))
