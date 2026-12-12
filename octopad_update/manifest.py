"""Verify and parse ``latest.json``.

Nothing is read from the document until its signature has verified.
"""

import base64
import json
import re
from dataclasses import dataclass
from typing import Dict, Mapping, Optional

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec

from . import semver

MAX_ASSET_SIZE = 256 * 1024 * 1024


class ManifestError(Exception):
    pass


@dataclass(frozen=True)
class Asset:
    url: str
    sha256: str
    size: int


@dataclass(frozen=True)
class FirmwareAsset(Asset):
    version: str
    min_app: str
    key_id: str
    signature: bytes


@dataclass(frozen=True)
class Manifest:
    key_id: str
    schema: int
    channel: str
    version: str
    released: str
    notes_url: str
    app: Dict[str, Asset]
    firmware: Optional[FirmwareAsset] = None


def _signed_by(data: bytes, signature: bytes, public_der: bytes) -> bool:
    try:
        key = serialization.load_der_public_key(public_der)
        key.verify(signature, data, ec.ECDSA(hashes.SHA256()))
    except Exception:
        return False
    return True


def _need(condition: bool, field: str) -> None:
    if not condition:
        raise ManifestError(f"manifest field is not valid: {field}")


def _text(doc: dict, field: str) -> str:
    value = doc.get(field)
    _need(isinstance(value, str), field)
    return value


def _url(doc: dict, field: str) -> str:
    value = _text(doc, field)
    _need(value.startswith("https://"), field)
    return value


def _version(doc: dict, field: str) -> str:
    value = _text(doc, field)
    try:
        semver.parse(value)
    except ValueError:
        _need(False, field)
    return value


def _asset_fields(doc) -> dict:
    _need(isinstance(doc, dict), "asset")
    digest, size = _text(doc, "sha256"), doc.get("size")
    _need(re.fullmatch(r"[0-9a-f]{64}", digest) is not None, "sha256")
    _need(type(size) is int and 0 < size <= MAX_ASSET_SIZE, "size")
    return {"url": _url(doc, "url"), "sha256": digest, "size": size}


def _firmware(doc) -> FirmwareAsset:
    fields = _asset_fields(doc)
    key_id = _text(doc, "key_id")
    _need(re.fullmatch(r"[0-9A-Za-z._-]{1,15}", key_id) is not None, "key_id")
    try:
        signature = base64.b64decode(_text(doc, "signature"), validate=True)
    except ValueError:
        _need(False, "signature")
    return FirmwareAsset(version=_version(doc, "version"), min_app=_version(doc, "min_app"),
                         key_id=key_id, signature=signature, **fields)


def parse(data: bytes, signature: bytes, app_keys: Mapping[str, bytes]) -> Manifest:
    signers = [key_id for key_id, public in app_keys.items()
               if _signed_by(data, signature, public)]
    if not signers:
        raise ManifestError("manifest signature is not valid")
    try:
        doc = json.loads(data.decode("utf-8"))
    except (ValueError, RecursionError):
        raise ManifestError("manifest is not valid JSON") from None
    _need(isinstance(doc, dict), "document")
    _need(doc.get("schema") == 1, "schema")
    _need(doc.get("channel") == "stable", "channel")
    _need(doc.get("key_id") in signers, "key_id")
    app = doc.get("app")
    _need(isinstance(app, dict), "app")
    firmware = doc.get("firmware")
    return Manifest(
        key_id=doc["key_id"], schema=1, channel="stable",
        version=_version(doc, "version"), released=_text(doc, "released"),
        notes_url=_url(doc, "notes_url"),
        app={name: Asset(**_asset_fields(entry)) for name, entry in app.items()},
        firmware=None if firmware is None else _firmware(firmware))
