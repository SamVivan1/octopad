import json

import pytest

from octopad_update import feed


def _resp(body, headers=None, final_url="https://example.com/x"):
    class Resp:
        def __init__(self):
            self.headers = headers or {}

        def read(self, n):
            return body[:n]

        def geturl(self):
            return final_url

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    return lambda url, timeout: Resp()


def _fetcher(body, signature):
    return lambda url, **kw: signature if url.endswith(".sig") else body


def test_loads_and_verifies_manifest(signing_key, monkeypatch):
    sign, pub = signing_key
    body = json.dumps({
        "schema": 1, "channel": "stable", "key_id": "app-2026", "version": "2.9.0",
        "released": "2026-12-20T10:00:00Z", "notes_url": "https://x/y",
        "app": {"linux": {"url": "https://x/a.deb", "sha256": "a" * 64, "size": 1}},
    }).encode()
    monkeypatch.setattr(feed, "APP_PUBLIC_KEYS", {"app-2026": pub})
    assert feed.load_manifest(fetcher=_fetcher(body, sign(body))).version == "2.9.0"


@pytest.mark.parametrize("body,signed", [(b"{}", b"other"),
                                         (b"<html>portal</html>", None)])
def test_rejects_bad_feeds(signing_key, monkeypatch, body, signed):
    sign, pub = signing_key
    monkeypatch.setattr(feed, "APP_PUBLIC_KEYS", {"app-2026": pub})
    with pytest.raises(feed.FeedError):
        feed.load_manifest(fetcher=_fetcher(body, sign(signed or body)))


def test_network_errors_become_feed_errors():
    def offline(url, **kw):
        raise OSError("offline")
    with pytest.raises(feed.FeedError):
        feed.load_manifest(fetcher=offline)


@pytest.mark.parametrize("opener", [
    _resp(b"x", headers={"Content-Length": "10000000"}),
    _resp(b"x" * 70000),
    _resp(b"x", final_url="http://example.com/x"),
])
def test_fetch_refuses_bad_responses(opener):
    with pytest.raises(feed.FeedError):
        feed.fetch("https://example.com/x", opener=opener)


def test_fetch_refuses_plain_http():
    with pytest.raises(feed.FeedError):
        feed.fetch("http://example.com/x", opener=_resp(b"x"))
