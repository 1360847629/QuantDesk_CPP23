"""Private entitlement probe. Never prints keys, account identifiers or quotes.
Requires cryptography; run with MOOMOO_APP_KEY and MOOMOO_PRIVATE_KEY.
"""
import base64
import json
import os
import time
import uuid
import urllib.request
import urllib.error
from cryptography.hazmat.primitives.serialization import load_pem_private_key, load_der_private_key
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

def signed_headers(app_key, key, path, query="", timestamp=None):
    timestamp = str(int(time.time()*1000) if timestamp is None else timestamp)
    message = "\n".join((timestamp, "GET", path, query, "")).encode()
    return {"X-Api-Key": app_key, "X-Timestamp": timestamp,
            "X-Nonce": uuid.uuid4().hex,
            "Authorization": base64.b64encode(key.sign(message)).decode()}

def main():
    try:
        app_key = os.environ["MOOMOO_APP_KEY"].strip()
        raw = os.environ["MOOMOO_PRIVATE_KEY"].strip().replace("\\n", "\n")
        if raw.startswith("-----BEGIN "):
            key = load_pem_private_key(raw.encode(), password=None)
        else:
            key = load_der_private_key(base64.b64decode(raw, validate=True), password=None)
        if not app_key or not isinstance(key, Ed25519PrivateKey):
            raise ValueError("invalid credentials")
    except Exception:
        print("Credential configuration invalid or unsupported PEM or Base64 DER format")
        return 1
    path = "/api/v1.0/quote/permissions"
    try:
        req = urllib.request.Request("https://webapi.moomoo.com"+path,
                                     headers=signed_headers(app_key,key,path))
        with urllib.request.urlopen(req, timeout=15) as response:
            result = json.loads(response.read(1000000))
        if result.get("ret_code") != 0:
            print("Provider rejected entitlement request")
            return 1
        data = result["data"]
        flags = data.get("us_lv2_books", {})
        print(json.dumps({"open_api_granted": data.get("open_api_granted") is True,
                          "nasdaq_totalview": flags.get("nasdaq_totalview") is True,
                          "arca": flags.get("arca") is True,
                          "live_order_book_verified": False}))
        return 0 if data.get("open_api_granted") is True and any(flags.get(k) is True for k in ("nasdaq_totalview","arca")) else 1
    except urllib.error.HTTPError as exc:
        print("Provider HTTP status:", exc.code)
    except Exception:
        print("Request or response validation failed")
    return 1

if __name__ == "__main__":
    raise SystemExit(main())
