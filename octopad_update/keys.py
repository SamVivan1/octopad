"""Public halves of the manifest signing keys (key id -> DER SubjectPublicKeyInfo).

Ship the next key here one release before signing with it.
"""

import base64

APP_PUBLIC_KEYS: dict[str, bytes] = {
    "app-2026": base64.b64decode(
        "MFkwEwYHKoZIzj0CAQYIKoZIzj0DAQcDQgAEUIwxuSiKMtpYrKiqCT1DhnhtwVvObvzUV0lIkHwwAzmxG/+2U+9xydLZ9pISNkVT1Y7rUqYpTTIH9giEUpU8tg=="),
}
