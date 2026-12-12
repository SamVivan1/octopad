#!/usr/bin/env python3
"""Build and sign ``latest.json``, or ``--verify`` a release directory.

Verification uses only the public keys committed to this repository, so it
also catches a CI secret that does not match them.
"""

import argparse
import base64
import datetime
import hashlib
import json
import os
import re
import sys

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from octopad_update import keys, manifest, semver  # noqa: E402


def _read(path) -> bytes:
    with open(path, "rb") as handle:
        data = handle.read()
    if not data:
        raise SystemExit(f"empty asset: {path}")
    return data


def _sign(key_path, data: bytes) -> bytes:
    key = serialization.load_pem_private_key(_read(key_path), None)
    return key.sign(data, ec.ECDSA(hashes.SHA256()))


def _firmware_public_key() -> bytes:
    with open(os.path.join(ROOT, "firmware_public_key.h"), encoding="utf-8") as handle:
        return bytes(int(value, 16) for value in re.findall(r"0x[0-9a-f]{2}", handle.read()))


def build(args) -> None:
    semver.parse(args.version)
    if args.tag != "v" + args.version:
        raise SystemExit("the tag does not match the version")

    def asset(path):
        data = _read(path)
        return data, {"url": f"{args.base_url}/{os.path.basename(path)}",
                      "sha256": hashlib.sha256(data).hexdigest(), "size": len(data)}

    image, firmware = asset(args.firmware)
    if args.version.encode() + b"\x00" not in image:
        raise SystemExit("the firmware was not built with this version")
    signature = _sign(args.firmware_key, args.version.encode() + b"\n" + image)
    firmware.update(version=args.version, min_app=args.min_app or args.version,
                    key_id=args.firmware_key_id,
                    signature=base64.b64encode(signature).decode())
    repository = args.base_url.split("/releases/")[0]
    document = {
        "schema": 1, "channel": "stable", "key_id": args.app_key_id,
        "version": args.version,
        "released": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "notes_url": f"{repository}/releases/tag/{args.tag}",
        "app": {"linux": asset(args.linux)[1], "windows": asset(args.windows)[1]},
        "firmware": firmware,
    }
    body = (json.dumps(document, sort_keys=True, separators=(",", ":")) + "\n").encode()
    os.makedirs(args.out, exist_ok=True)
    for name, data in (("latest.json", body), ("latest.json.sig", _sign(args.app_key, body))):
        with open(os.path.join(args.out, name), "wb") as handle:
            handle.write(data)


def verify(folder) -> None:
    parsed = manifest.parse(_read(os.path.join(folder, "latest.json")),
                            _read(os.path.join(folder, "latest.json.sig")),
                            keys.APP_PUBLIC_KEYS)
    for asset in [*parsed.app.values(), parsed.firmware]:
        data = _read(os.path.join(folder, os.path.basename(asset.url)))
        if len(data) != asset.size or hashlib.sha256(data).hexdigest() != asset.sha256:
            raise SystemExit(f"asset does not match the manifest: {asset.url}")
    public = serialization.load_der_public_key(_firmware_public_key())
    image = _read(os.path.join(folder, os.path.basename(parsed.firmware.url)))
    public.verify(parsed.firmware.signature,
                  parsed.firmware.version.encode() + b"\n" + image, ec.ECDSA(hashes.SHA256()))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", metavar="DIR")
    for name in ("version", "tag", "base-url", "linux", "windows", "firmware",
                 "app-key", "firmware-key", "out", "min-app"):
        parser.add_argument("--" + name)
    parser.add_argument("--app-key-id", default="app-2026")
    parser.add_argument("--firmware-key-id", default="fw-2026")
    args = parser.parse_args()

    if args.verify:
        try:
            verify(args.verify)
        except Exception as exc:  # noqa: BLE001
            print(f"verification failed: {type(exc).__name__}: {exc}", file=sys.stderr)
            return 1
        print("release verified")
        return 0
    missing = [name for name, value in vars(args).items()
               if value is None and name not in ("verify", "min_app")]
    if missing:
        parser.error("missing: " + ", ".join(missing))
    build(args)
    return 0


if __name__ == "__main__":
    sys.exit(main())
