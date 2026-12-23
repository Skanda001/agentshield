import hashlib
import hmac
import secrets
import time


def sign(request, key):
    stamp = str(int(time.time()))
    nonce = secrets.token_hex(16)
    digest = hashlib.sha256(request.headers["authorization"].encode()).hexdigest()
    prefix = f"POST {request.url.path}\n{stamp}\n{nonce}\n{digest}\n".encode()
    request.headers.update({
        "x-shield-time": stamp,
        "x-shield-nonce": nonce,
        "x-shield-signature": hmac.digest(key.encode(), prefix + request.content, "sha256").hex(),
    })
