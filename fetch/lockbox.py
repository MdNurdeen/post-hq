"""Password lock for the data files (the repo is public, so data is stored encrypted).
AES-256-GCM with a key from PBKDF2-SHA256. The phone app decrypts the same format in the browser."""
import base64
import json
import os

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

ITERATIONS = 250_000


def _key(password, salt):
    kdf = PBKDF2HMAC(algorithm=hashes.SHA256(), length=32, salt=salt, iterations=ITERATIONS)
    return kdf.derive(password.encode("utf-8"))


def lock(obj, password):
    salt, iv = os.urandom(16), os.urandom(12)
    ct = AESGCM(_key(password, salt)).encrypt(iv, json.dumps(obj, ensure_ascii=False).encode("utf-8"), None)
    b = lambda x: base64.b64encode(x).decode()
    return json.dumps({"v": 1, "iter": ITERATIONS, "salt": b(salt), "iv": b(iv), "data": b(ct)})


def unlock(text, password):
    box = json.loads(text)
    d = lambda k: base64.b64decode(box[k])
    key = _key(password, d("salt"))
    return json.loads(AESGCM(key).decrypt(d("iv"), d("data"), None))
