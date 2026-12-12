"""Fetch the signed release feed."""

import http.client
import urllib.request

from . import manifest
from .keys import APP_PUBLIC_KEYS

FEED_URL = "https://github.com/SamVivan1/octopad/releases/latest/download/latest.json"
SIGNATURE_URL = FEED_URL + ".sig"
USER_AGENT = "OctoPad-Updater"


class FeedError(Exception):
    pass


def open_url(url: str, timeout: float):
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    return urllib.request.urlopen(request, timeout=timeout)


def is_https(url: str, response) -> bool:
    """True when the request, and wherever it was redirected to, used HTTPS."""
    final = getattr(response, "geturl", lambda: url)()
    return url.startswith("https://") and final.startswith("https://")


def fetch(url: str, timeout: float = 15.0, limit: int = 65536, opener=None) -> bytes:
    if not url.startswith("https://"):
        raise FeedError("the update feed must use HTTPS")
    with (opener or open_url)(url, timeout) as response:
        if not is_https(url, response):
            raise FeedError("the update feed redirected away from HTTPS")
        declared = response.headers.get("Content-Length")
        if declared and int(declared) > limit:
            raise FeedError("the update feed is too large")
        body = response.read(limit + 1)
    if len(body) > limit:
        raise FeedError("the update feed is too large")
    return body


def load_manifest(fetcher=fetch) -> manifest.Manifest:
    try:
        body, signature = fetcher(FEED_URL), fetcher(SIGNATURE_URL)
        return manifest.parse(body, signature, APP_PUBLIC_KEYS)
    except manifest.ManifestError as exc:
        raise FeedError(str(exc)) from None
    except (OSError, ValueError, http.client.HTTPException) as exc:
        raise FeedError(f"could not reach the update feed: {exc}") from None
