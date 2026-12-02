"""Appels HTTP vers des services tiers.

Tout appel sortant passe par ce module afin d'appliquer systématiquement un
timeout : sans cela, une API externe lente peut immobiliser un worker ou un
endpoint de l'application.
"""

import json
import os
from urllib.error import URLError
from urllib.request import Request, urlopen

DEFAULT_TIMEOUT = float(os.getenv("EXTERNAL_HTTP_TIMEOUT", "5"))


def post_json(
    url: str,
    payload: dict,
    timeout: float = DEFAULT_TIMEOUT,
    headers: dict[str, str] | None = None,
) -> str:
    body = json.dumps(payload).encode("utf-8")
    request = Request(
        url,
        data=body,
        method="POST",
        headers={
            "Content-Type": "application/json",
            "User-Agent": "MboaConnect/1.0",
            **(headers or {}),
        },
    )
    try:
        with urlopen(request, timeout=timeout) as response:
            return response.read().decode("utf-8", errors="replace")
    except (URLError, TimeoutError) as exc:  # pragma: no cover - dépend du réseau
        raise RuntimeError(f"API externe indisponible ({url}): {exc}") from exc
