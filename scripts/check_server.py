"""Exercise the running server through real HTTP requests using the standard library."""

import argparse
from datetime import datetime, timezone
import json
import sys
from urllib.error import HTTPError, URLError
from urllib.request import urlopen


def fetch(base_url: str, path: str) -> tuple[str, bytes]:
    with urlopen(base_url + path, timeout=5) as response:
        if response.status != 200:
            raise ValueError(f"{path}: expected HTTP 200, got {response.status}")
        return response.headers.get("Content-Type", ""), response.read()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://127.0.0.1:8000")
    args = parser.parse_args()
    base = args.url.rstrip("/")
    if not base.startswith(("http://", "https://")):
        parser.error("--url must start with http:// or https://")

    try:
        content_type, body = fetch(base, "/health")
        health = json.loads(body)
        if "application/json" not in content_type:
            raise ValueError("/health did not return JSON")
        if health.get("status") != "ok" or health.get("service") != "mmt-server":
            raise ValueError("The server is not the expected healthy MMT server")
        timestamp = datetime.fromisoformat(health["time_utc"].replace("Z", "+00:00"))
        if timestamp.tzinfo is None:
            raise ValueError("The server timestamp must include its timezone")
        if abs((datetime.now(timezone.utc) - timestamp).total_seconds()) > 300:
            raise ValueError("Server/client clocks differ by more than five minutes")
        print(f"PASS /health: HTTP 200; version {health['version']}; UTC timestamp")

        _, body = fetch(base, "/")
        index = json.loads(body)
        if index.get("health_url") != "/health" or index.get("docs_url") != "/docs":
            raise ValueError("The index links do not match the service endpoints")
        print("PASS /: service metadata")

        _, body = fetch(base, "/openapi.json")
        schema = json.loads(body)
        if "get" not in schema.get("paths", {}).get("/health", {}):
            raise ValueError("The OpenAPI schema does not describe GET /health")
        print("PASS /openapi.json: API schema")

        content_type, _ = fetch(base, "/docs")
        if "text/html" not in content_type:
            raise ValueError("/docs did not return HTML")
        print("PASS /docs: documentation HTML (browser assets are not checked)")

        try:
            fetch(base, "/__mmt_missing_route__")
        except HTTPError as error:
            if error.code != 404:
                raise
        else:
            raise ValueError("An unknown route must return HTTP 404")
        print("PASS unknown route: HTTP 404")
    except (URLError, OSError, ValueError, KeyError, TypeError) as error:
        print(f"FAIL: {error}", file=sys.stderr)
        print("Start the server in another terminal, then retry.", file=sys.stderr)
        return 1

    print("M1 HTTP smoke check passed (5 checks).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
