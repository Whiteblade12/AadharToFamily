from flask import Flask, jsonify, request
import json
import base64
import random
import time
import os
import uuid
import threading
import traceback
from datetime import datetime
from collections import OrderedDict

from Crypto.Cipher import AES, PKCS1_OAEP
from Crypto.Hash import SHA256
from Crypto.PublicKey import RSA
from Crypto.Util.Padding import pad, unpad
from Crypto.Random import get_random_bytes
import requests

try:
    from curl_cffi import requests as curl_requests
    HAS_CURL_CFFI = True
except ImportError:
    HAS_CURL_CFFI = False

app = Flask(__name__)

API_KEY = os.environ.get("UMANG_API_KEY", "VKE9PnbY5k1ZYapR5PyYQ33I26sXTX569Ed7eqyg")

POST_URL = "https://apigw.umangapp.in/onorcApi/ws1/getrationcard"
AADHAAR_URL = "https://meraration.nic.in/onorc/v1/verifyAadharNumber"

POST_DEPTID = "317"
POST_FORTRKR = "0"
POST_SRVID = "1519"
POST_SUBSID = "0"
POST_SUBSID2 = "0"
POST_TENANTID = ""

IS_VERCEL = os.environ.get("VERCEL", "") == "1" or os.environ.get("VERCEL_ENV", "") != ""

if IS_VERCEL:
    CACHE_DIR = "/tmp"
else:
    CACHE_DIR = os.path.join(os.path.expanduser("~"), ".umang_cache")

try:
    os.makedirs(CACHE_DIR, exist_ok=True)
    _tf = os.path.join(CACHE_DIR, ".write_test")
    with open(_tf, "w") as f:
        f.write("ok")
    os.remove(_tf)
except Exception:
    CACHE_DIR = "/tmp"
    try:
        os.makedirs(CACHE_DIR, exist_ok=True)
    except Exception:
        pass

SESSION_FILE        = os.path.join(CACHE_DIR, "session.json")
COOLDOWN_FILE       = os.path.join(CACHE_DIR, "cooldown.json")
AADHAAR_CACHE_FILE  = os.path.join(CACHE_DIR, "aadhaar_cache.json")
RATION_CACHE_FILE   = os.path.join(CACHE_DIR, "ration_cache.json")

if IS_VERCEL:
    REQUEST_TIMEOUT = 8
    CONNECT_TIMEOUT = 4
    RATION_RETRIES  = 1
    AADHAAR_RETRIES = 1
else:
    REQUEST_TIMEOUT = 15
    CONNECT_TIMEOUT = 8
    RATION_RETRIES  = 3
    AADHAAR_RETRIES = 2

AADHAAR_COOLDOWN   = 1
AADHAAR_CACHE_TTL  = 86400
RATION_CACHE_TTL   = 86400

PUBLIC_KEY_PEM = os.environ.get("UMANG_PUBLIC_KEY", """-----BEGIN PUBLIC KEY-----
MIIBIjANBgkqhkiG9w0BAQEFAAOCAQ8AMIIBCgKCAQEArpgmSqIv/3zYAxoNK/6e
LqjeBEHFsiGJCia5wdQuhCw54ceg6EyKc5mPrkEnK7CYgbJxSQO37HbnWIROMN6k
RQqxa1kZFFS+xQPZ9z4Gs+njypX8HNKcse2/kbwbIX4y8kcCENVVOV8URK8+znEs
uN/UCzJXv2Pg0KII5ofb8wAvYNXkZ44DhcWnyxO6JohbuMvpt096NBkdq8lWtRra
ppL3HqpTG4Fd5H4v9b7fD8rAhBB8cAbiM2nyBz51VDovS/SZheIemKjwGLGMDiMe
NcQGryOTZASX+jxe69NoFR9bQ8+5jN/88x5k53UzV8en+HRKbYjgUJzZOVfu3fL/
WQIDAQAB
-----END PUBLIC KEY-----""")

PRIVATE_KEY_PEM = os.environ.get("UMANG_PRIVATE_KEY", """-----BEGIN PRIVATE KEY-----
MIIEvgIBADANBgkqhkiG9w0BAQEFAASCBKgwggSkAgEAAoIBAQCumCZKoi//fNgD
Gg0r/p4uqN4EQcWyIYkKJrnB1C6ELDnhx6DoTIpzmY+uQScrsJiBsnFJA7fsdudY
hE4w3qRFCrFrWRkUVL7FA9n3Pgaz6ePKlfwc0pyx7b+RvBshfjLyRwIQ1VU5XxRE
rz7OcSy439QLMle/Y+DQogjmh9vzAC9g1eRnjgOFxafLE7omiFu4y+m3T3o0GR2r
yVa1GtqmkvceqlMbgV3kfi/1vt8PysCEEHxwBuIzafIHPnVUOi9L9JmF4h6YqPAY
sYwOIx41xAavI5NkBJf6PF7r02gVH1tDz7mM3/zzHmTndTNXx6f4dEptiOBQnNk5V
+7d8v9ZAgMBAAECggEActY8iWZ4L5GL+y5Nb5x/qq0DqsUgJXQNURH7qFPJbMIyKC
FH4sNFZZehe7n666+x/8zA2oeJmAz1SbFsRJSMc6T+4V6vMkIzYB6SZR71Ba1XWM6
iDsswqY95K4AQUE1TcSvnXe8TqTKygCLMKrkh80+1hs/MC2TEYDXTqN2/e+qOBq6
/RQ4A7E+Qd1R6/mFEHZJfmvMVl0lBmowHk060/JAgeSxE5VPnP2pQXad21w/nBtS
oQDOKpAzbcSIgn4vLavtUlS87XYQ8bq3Mc4sPQe9RZ9o89aQrau0SmdgNeGYVi0t
WhP2lm3b8C3XcgDQi6LwnZpzwCo9m5fEcJM4IyQKBgQD//t26TkBC2h4trvbOID2S
N2hPiBySxjb3Eoaiy58ryF/d4Im56Xf61ksuy0od52vgNzW03As6vPjTJpqy/EeJ
rOZHLdZSOiFZzqcgXUcir2O6gM/WIU/0x/Ge7nnp0DfwTYgTNzpJA+csR9aDFhOu
9e+xogJ0lV4eCEBjjC+Q+wKBgQCumOxDZkaH9uuXSbrGTsrEMO0439oLM+Er6L+P
dpy8qY0Q5ZYp2C1ZZBz8DwH6NwwKY/JcvrVVS5D90mmqsm39ubeIrmv7C04TWBQq
YRp9dgRkUkVo9BGM6EqA2q/D2JT/sr/72h5FEsMblHSVEXbCo/QLYvCglxSs7jhx
5tDIuwKBgQC/W2epJWc50cvvQDNzP3xm+Q37LXaWbJ6Xr/x+YpFX7A9lTrwFAbVT
Bq7qisGbeusTjpGR4U5vmOSzCc9n7dcX3evA102254cYl7YsJi3PiqWUu0cg/IPF
KVS/BeqR0biO45XNL2JdRBKg8g4yrOUHywVilgUZ2rGg53AiOZ8w0wKBgQCpby/A
jI0fvwiLrXo6nhX55H0hd2LTAkqe4OSdJX8fOu7xmctq2iXQHO5f0XSazDa8EpgN
VukEWCvhlgMDKtrAoiyw0ItreWIQNaaEJe2eGRxT+t7u5gPuGTLL7u0pApI9vcq/
bsF3SKjcp+mnC+aTJqZbMm3Pei4PT7KpHlQ4pwKBgDeLXCwO6cCa+4nV4t5ktCEzQ
Piu/yEMAL0hf3RwPr7WuckwyHm3cUt7DFCEf+6bJj+hpxVXGcdgVxDZjyh4s8YE8
AAd+2iv8I61gF475KAOOMbkt21TzTI0y2R2BN3JvB1iTmf6CkV6C82b4UELlKjEO
X342756ZWQbhB8Yld1T
-----END PRIVATE KEY-----""")

DEFAULT_ENCRYPTED_PAYLOAD = os.environ.get("UMANG_PAYLOAD", 
    "P2RtYKXr7H5qiF/bpOumAn8/wJMdABf12CM1teUxsVXTc6hH1hnHtScp3DEPTQS3vJmAvA63UQ+ErD0DnJy1e7zYSnQf02sxuzGjmoSpE0wnXZcejWbXIkTkT//xo/qxe+jSBFUSiWdagyBP5fnnVM79+fCp6Kmfk9jGLnqtzmhvLwBaSRK8eE+DOD4HRw3iN6royhCE4ZmDIp6uOpn1sUVYhX2DEJrOFHEB+/d3wuz8kEVD94Z8IMBjAxQ+4LrUMEpe1wbzFeaJ31EkUcjpF0xvhdwodwJ1HC8LpJ2hz/TQehpA01Fm96ieCUb/5x5YaVq5d6v3qnNXlvTzWXzgdA=="
    ":"
    "OWDmAbtgfCMSBljuiASIBUtp8zVgwhm7iukjImnL2WPvquVmZ6g6do15c1yYH3KW1vjUatL/y3/F4cF9PxUCrwtrdMwuzsI5hEoubRVAyKJjO8a/C+5PpSWyI7IxW7ePB42QcWO0l8Ivx4kMi4eU740g6BlhrqPkconCGw38JcstpcEiDit+Tf3qR24gFxD+UEeOBVGN6ESm2l+79Hg5b8Jt9QLPemqJo/2nWskW2qq6BCuVbyOkIS8XJm50af/XCTdu45IplqT2rQir7wF+lFPiPCa4s3i8dNyTRstD+GRaXnAgokIASU+9ckTe1JGDr2WIwrIYMFKfEULS2pkrWw=="
    ":"
    "auOLeemlc52SJ+cdrVjAmQFRSGrSn9UpA1EluuibUWBegCkWzlOA3vKxMIE0dpfwdF9ifTqPtH+VolR/qYCReOtlhjZqmx5XVeW/+4qij3o/17ChpKhQaymshv8GmAFNis7JxUtrkwcJUY4Tds6Zsg+N9LYhSTtS3M6kzx1dqCKFep785SytZdpnMV4mh/6zPnC4d7ngMc/Sn1fXlctk84tyhD/hfpmXhPtzeBHMcHNmlyGa1OGYACfQzgNzfqAHw6G72vEiML2GKByBSw2n8dY99wcOmynB5HYAgMlF+FyXqHqWXaEaxDrGvZMtalp6sLwhdKc4nnokE2i0pTh23JxbNVOVh/9rS9Zt/zIit/mp+2pRCn/3+J+xZE0zMLri1MLusXxHKKbIvrSnPlOQGna0SowFKcw34d5hFF9sxlpaDJ7e8Y+0E1YEE0mgNuE8/pK0uxbfwcGE7o5/T3PLixIPZYBqOag6o6xbfh6PFKjpASKfY2H44ARV/4akN+preu6q+PTc1L6JK/LqEZ9PTA=="
)

USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/153.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/152.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/153.0.0.0 Safari/537.36",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/153.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:128.0) Gecko/20100101 Firefox/128.0",
    "Mozilla/5.0 (iPhone; CPU iPhone OS 17_5 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.5 Mobile/15E148 Safari/604.1",
    "Mozilla/5.0 (Linux; Android 14; SM-S918B) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/153.0.0.0 Mobile Safari/537.36",
]

ACCEPT_LANGS = [
    "en-US,en;q=0.9",
    "en-GB,en;q=0.9",
    "en-IN,en;q=0.9,hi;q=0.8",
    "en;q=0.9",
]

PLATFORMS = ["linux", "android", "ios", "windows", "macos"]

CREDIT = {}


def respond(data, status_code=200):
    return jsonify(data), status_code


def get_random_ua():
    return random.choice(USER_AGENTS)


def get_random_lang():
    return random.choice(ACCEPT_LANGS)


def random_device_id():
    return str(random.randint(10**14, 10**15 - 1))


def random_india_location():
    return {
        "lat": f"{random.uniform(8.0, 35.0):.6f}",
        "lon": f"{random.uniform(68.0, 97.0):.6f}",
    }


def fast_delay(min_s, max_s):
    time.sleep(random.uniform(min_s, max_s))


class DecryptError(Exception):
    pass


def _clean(s):
    if not s or not isinstance(s, str):
        raise DecryptError("Input empty")
    return s.replace("\n", "").replace("\r", "").replace("\t", "").replace(" ", "").strip()


def crypto_decrypt(encrypted_string):
    cleaned = _clean(encrypted_string)
    parts = cleaned.split(":")
    if len(parts) != 3:
        raise DecryptError(f"3 parts chahiye, {len(parts)} mile")
    ek, eiv, ed = map(base64.b64decode, parts)
    pk = RSA.import_key(PRIVATE_KEY_PEM)
    rs = PKCS1_OAEP.new(pk, hashAlgo=SHA256)
    aes_key = rs.decrypt(ek)
    aes_iv = rs.decrypt(eiv)
    aes = AES.new(aes_key, AES.MODE_CBC, iv=aes_iv)
    d = aes.decrypt(ed)
    d = unpad(d, AES.block_size)
    return d.decode("utf-8")


def crypto_encrypt(payload_dict):
    ak = get_random_bytes(32)
    aiv = get_random_bytes(16)
    aes = AES.new(ak, AES.MODE_CBC, iv=aiv)
    p = pad(json.dumps(payload_dict).encode("utf-8"), AES.block_size)
    ed = aes.encrypt(p)
    pk = RSA.import_key(PUBLIC_KEY_PEM)
    rs = PKCS1_OAEP.new(pk, hashAlgo=SHA256)
    return ":".join([
        base64.b64encode(rs.encrypt(ak)).decode(),
        base64.b64encode(rs.encrypt(aiv)).decode(),
        base64.b64encode(ed).decode(),
    ])


def aadhar_num(uid):
    key = bytes.fromhex("64ca098b0a8481987615e69b0f8d43ef")
    iv = bytes.fromhex("6e696340696d70647323646564757030")
    cipher = AES.new(key, AES.MODE_CBC, iv)
    ct_bytes = cipher.encrypt(pad(uid.encode("utf-8"), AES.block_size))
    return base64.b64encode(base64.b64encode(ct_bytes)).decode("utf-8")


_cooldown_lock = threading.RLock()
_cooldown_cache = {}
_cache_loaded = False


def load_cooldown_data():
    global _cooldown_cache, _cache_loaded
    if not _cache_loaded:
        if os.path.exists(COOLDOWN_FILE):
            try:
                with open(COOLDOWN_FILE, "r", encoding="utf-8") as f:
                    _cooldown_cache = json.load(f)
            except Exception:
                _cooldown_cache = {}
        _cache_loaded = True
    return _cooldown_cache


def save_cooldown_data(data):
    try:
        with open(COOLDOWN_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f)
        return True
    except Exception:
        return False


def check_aadhaar_cooldown(aadhaar):
    with _cooldown_lock:
        data = load_cooldown_data()
        record = data.get(aadhaar)
        if not record:
            return False, 0, None
        last_attempt = record.get("last_attempt", 0)
        now = time.time()
        elapsed = now - last_attempt
        if elapsed < AADHAAR_COOLDOWN:
            remaining = int(AADHAAR_COOLDOWN - elapsed)
            return True, remaining, record.get("last_attempt_iso")
        return False, 0, record.get("last_attempt_iso")


def mark_aadhaar_attempt(aadhaar):
    with _cooldown_lock:
        data = load_cooldown_data()
        now = time.time()
        data[aadhaar] = {
            "last_attempt": now,
            "last_attempt_iso": datetime.now().isoformat()
        }
        cutoff = now - 86400
        data = {k: v for k, v in data.items() if v.get("last_attempt", 0) > cutoff}
        save_cooldown_data(data)


def load_aadhaar_cache():
    if not os.path.exists(AADHAAR_CACHE_FILE):
        return {}
    try:
        with open(AADHAAR_CACHE_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def save_aadhaar_cache(data):
    try:
        with open(AADHAAR_CACHE_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
        return True
    except Exception:
        return False


def get_cached_ration(aadhaar):
    cache = load_aadhaar_cache()
    record = cache.get(aadhaar)
    if not record:
        return None
    age = time.time() - record.get("cached_at", 0)
    if age > AADHAAR_CACHE_TTL:
        del cache[aadhaar]
        save_aadhaar_cache(cache)
        return None
    return record.get("ration_card")


def set_cached_ration(aadhaar, ration_card):
    cache = load_aadhaar_cache()
    cache[aadhaar] = {
        "ration_card": ration_card,
        "cached_at": time.time(),
        "cached_at_iso": datetime.now().isoformat()
    }
    cutoff = time.time() - (7 * 86400)
    cache = {k: v for k, v in cache.items() if v.get("cached_at", 0) > cutoff}
    save_aadhaar_cache(cache)


def load_ration_cache():
    if not os.path.exists(RATION_CACHE_FILE):
        return {}
    try:
        with open(RATION_CACHE_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def save_ration_cache(data):
    try:
        with open(RATION_CACHE_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        return True
    except Exception:
        return False


def get_cached_ration_data(rc_number):
    cache = load_ration_cache()
    record = cache.get(str(rc_number))
    if not record:
        return None
    age = time.time() - record.get("cached_at", 0)
    if age > RATION_CACHE_TTL:
        del cache[str(rc_number)]
        save_ration_cache(cache)
        return None
    return record.get("data")


def set_cached_ration_data(rc_number, data):
    cache = load_ration_cache()
    cache[str(rc_number)] = {
        "data": data,
        "cached_at": time.time(),
        "cached_at_iso": datetime.now().isoformat()
    }
    cutoff = time.time() - (7 * 86400)
    cache = {k: v for k, v in cache.items() if v.get("cached_at", 0) > cutoff}
    save_ration_cache(cache)


class AadhaarRateLimitError(Exception):
    pass


class AadhaarLookupError(Exception):
    pass


class SessionExpired(Exception):
    pass


class RationFetchError(Exception):
    def __init__(self, reason, code=None, hint=None):
        super().__init__(reason)
        self.reason = reason
        self.code = code
        self.hint = hint


def get_ration_from_aadhar(aadhaar, retries=AADHAAR_RETRIES):
    cached_rc = get_cached_ration(aadhaar)
    if cached_rc:
        print(f"[AADHAAR CACHE HIT] {aadhaar[:4]}****{aadhaar[-4:]} → {cached_rc}")
        return cached_rc

    is_locked, remaining, last_attempt = check_aadhaar_cooldown(aadhaar)
    if is_locked:
        mins = remaining // 60
        secs = remaining % 60
        raise AadhaarRateLimitError(f"Aadhaar cooldown. Wait {mins}m {secs}s.")

    payload = {
        "aadharNumber": aadhar_num(aadhaar),
        "forceUpdate": "true"
    }

    last_err = None
    last_status = None

    for attempt in range(1, retries + 1):
        try:
            ua = get_random_ua()
            if attempt > 1:
                fast_delay(0.5, 1.0)

            headers = OrderedDict([
                ("accept", "application/json, text/plain, */*"),
                ("accept-language", get_random_lang()),
                ("accept-encoding", "gzip, deflate, br"),
                ("content-type", "application/json"),
                ("language", "en"),
                ("userid", ""),
                ("authorization", "Bearer"),
                ("key", "1a7a78f970a7a6d0a5042aebc0fbf4a67c999a87c9fde871b17017c82b477396"),
                ("origin", "https://meraration.nic.in"),
                ("referer", "https://meraration.nic.in/"),
                ("sec-fetch-dest", "empty"),
                ("sec-fetch-mode", "cors"),
                ("sec-fetch-site", "same-origin"),
                ("user-agent", ua),
                ("x-request-id", str(uuid.uuid4())),
            ])

            if attempt == 1:
                mark_aadhaar_attempt(aadhaar)

            if HAS_CURL_CFFI:
                r = curl_requests.post(
                    AADHAAR_URL,
                    data=json.dumps(payload),
                    headers=dict(headers),
                    impersonate="chrome124",
                    timeout=(CONNECT_TIMEOUT, REQUEST_TIMEOUT)
                )
            else:
                r = requests.post(
                    AADHAAR_URL,
                    data=json.dumps(payload),
                    headers=dict(headers),
                    timeout=(CONNECT_TIMEOUT, REQUEST_TIMEOUT)
                )

            last_status = r.status_code
            print(f"[AADHAAR ATTEMPT {attempt}] HTTP {r.status_code}")

            if r.status_code == 429:
                if attempt < retries:
                    time.sleep(1.0)
                    continue
                raise AadhaarRateLimitError("Aadhaar API rate limit.")

            if r.status_code in (502, 503, 504):
                last_err = f"Service error ({r.status_code})"
                if attempt < retries:
                    time.sleep(1.0)
                continue

            if r.status_code == 401:
                raise AadhaarLookupError("Unauthorized (401)")

            if r.status_code == 403:
                raise AadhaarLookupError("Forbidden (403)")

            if r.status_code >= 500:
                last_err = f"Server error ({r.status_code})"
                if attempt < retries:
                    time.sleep(1.0)
                continue

            if r.status_code != 200:
                last_err = f"HTTP {r.status_code}"
                if attempt < retries:
                    time.sleep(1.0)
                continue

            try:
                data = r.json()
            except Exception as e:
                last_err = f"Invalid JSON: {type(e).__name__}: {str(e)}"
                if attempt < retries:
                    time.sleep(1.0)
                continue

            if not data.get("success"):
                msg = str(data.get("message", "")).lower()

                if any(kw in msg for kw in [
                    "otp already sent", "retry after", "too many",
                    "rate limit", "please wait", "try again later",
                    "exceeded", "limit", "blocked"
                ]):
                    raise AadhaarRateLimitError(f"Rate limited: {data.get('message')}")

                if any(kw in msg for kw in ["invalid", "not found", "no record"]):
                    raise AadhaarLookupError(f"Aadhaar not found: {data.get('message')}")

                raise AadhaarLookupError(data.get("message", "Ration card not found"))

            if not data.get("data"):
                raise AadhaarLookupError("Empty data in API response")

            rc = None
            d = data["data"]
            for key in ["rationCardNumber", "ration_card_number", "rationcardno",
                        "rcNumber", "rc_number"]:
                if d.get(key):
                    rc = str(d[key]).strip()
                    break

            if not rc and isinstance(d.get("data"), dict):
                dd = d["data"]
                for key in ["rationCardNumber", "ration_card_number", "rationcardno"]:
                    if dd.get(key):
                        rc = str(dd[key]).strip()
                        break

            if not rc:
                raise AadhaarLookupError(
                    f"rationCardNumber missing. Response: {json.dumps(data)[:300]}"
                )

            set_cached_ration(aadhaar, rc)
            print(f"[AADHAAR CACHE SAVE] {aadhaar[:4]}****{aadhaar[-4:]} → {rc}")
            return rc

        except (AadhaarRateLimitError, AadhaarLookupError):
            raise
        except requests.exceptions.Timeout:
            last_err = "Request timeout"
            if attempt < retries:
                time.sleep(1.0)
        except requests.exceptions.ConnectionError as e:
            last_err = f"ConnectionError: {str(e)}"
            if attempt < retries:
                time.sleep(1.0)
        except Exception as e:
            last_err = f"{type(e).__name__}: {str(e)}"
            if attempt < retries:
                time.sleep(1.0)

    raise AadhaarLookupError(f"Aadhaar API fail: {last_err} (status: {last_status})")


def load_session_payload():
    if not os.path.exists(SESSION_FILE):
        return ""
    try:
        with open(SESSION_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data.get("encrypted_payload", "")
    except Exception:
        return ""


def get_payload():
    if DEFAULT_ENCRYPTED_PAYLOAD and "YAHAN" not in DEFAULT_ENCRYPTED_PAYLOAD:
        return DEFAULT_ENCRYPTED_PAYLOAD
    saved = load_session_payload()
    if saved and "YAHAN" not in saved:
        return saved
    return ""


def extract_session(encrypted_payload):
    if not encrypted_payload:
        return None
    try:
        decrypted = crypto_decrypt(encrypted_payload)
        data = json.loads(decrypted)
        tkn = data.get("tkn") or data.get("token") or ""
        usrid = data.get("usrid") or data.get("userId") or ""
        sid = data.get("sessionId") or data.get("session_id") or tkn
        if not tkn:
            return None
        return {"tkn": tkn, "usrid": usrid, "sessionId": sid}
    except Exception as e:
        print(f"[SESSION EXTRACT ERROR] {type(e).__name__}: {e}")
        return None


def fetch_ration_card(rc_number, session, retries=RATION_RETRIES):
    last_err = None
    last_status = None

    for attempt in range(1, retries + 1):
        try:
            if attempt > 1:
                fast_delay(0.3, 0.8)

            ua = get_random_ua()
            loc = random_india_location()
            pltfrm = random.choice(PLATFORMS)

            s = requests.Session()

            payload = {
                "tkn": session["tkn"],
                "trkr": str(random.randint(100000, 999999)),
                "lang": "en",
                "lat": loc["lat"],
                "lon": loc["lon"],
                "lac": str(random.randint(1, 99)),
                "usag": str(random.randint(1, 99)),
                "apitrkr": str(random.randint(100000, 999999)),
                "usrid": session["usrid"],
                "mode": "web",
                "pltfrm": pltfrm,
                "did": random_device_id(),
                "deptid": POST_DEPTID,
                "formtrkr": POST_FORTRKR,
                "srvid": POST_SRVID,
                "subsid": POST_SUBSID,
                "subsid2": POST_SUBSID2,
                "id": rc_number,
                "sessionId": session["sessionId"],
                "userName": "umang",
                "idType": "R",
                "token": "Um@93259@",
            }
            encrypted_body = crypto_encrypt(payload)

            headers = OrderedDict([
                ("accept", "application/json, text/plain, */*"),
                ("accept-language", get_random_lang()),
                ("content-type", "application/json"),
                ("deptid", POST_DEPTID),
                ("formtrkr", POST_FORTRKR),
                ("origin", "https://web.umang.gov.in"),
                ("priority", "u=1, i"),
                ("referer", "https://web.umang.gov.in/"),
                ("sec-fetch-dest", "empty"),
                ("sec-fetch-mode", "cors"),
                ("sec-fetch-site", "cross-site"),
                ("srvid", POST_SRVID),
                ("subsid", POST_SUBSID),
                ("subsid2", POST_SUBSID2),
                ("tenantid", POST_TENANTID),
                ("user-agent", ua),
                ("x-api-key", API_KEY),
                ("x-request-id", str(uuid.uuid4())),
            ])

            r = s.post(
                POST_URL,
                headers=dict(headers),
                data=encrypted_body,
                timeout=(CONNECT_TIMEOUT, REQUEST_TIMEOUT)
            )

            last_status = r.status_code

            if r.status_code == 403:
                raise SessionExpired("403 Forbidden - Session expired")

            if r.status_code == 401:
                raise SessionExpired("401 Unauthorized - Session invalid")

            if r.status_code == 429:
                if attempt < retries:
                    time.sleep(random.uniform(1.0, 2.0) * attempt)
                last_err = "HTTP 429 - Rate limited"
                continue

            if r.status_code in (502, 503, 504):
                last_err = f"Server error ({r.status_code})"
                if attempt < retries:
                    time.sleep(1.0)
                continue

            if r.status_code >= 500:
                last_err = f"Server error ({r.status_code})"
                if attempt < retries:
                    time.sleep(1.0)
                continue

            if r.status_code != 200:
                last_err = f"HTTP {r.status_code}"
                if attempt < retries:
                    time.sleep(1.0)
                continue

            try:
                decrypted = crypto_decrypt(r.text)
            except DecryptError as e:
                last_err = f"Decrypt failed: {type(e).__name__}: {str(e)}"
                if attempt < retries:
                    time.sleep(1.0)
                continue

            try:
                result = json.loads(decrypted)
            except json.JSONDecodeError as e:
                last_err = f"JSON parse failed: {type(e).__name__}: {str(e)}"
                if attempt < retries:
                    time.sleep(1.0)
                continue

            if isinstance(result, dict):
                if result.get("error") or result.get("errorCode"):
                    err_msg = result.get("error") or result.get("message") or "API error"
                    err_code = result.get("errorCode", "")

                    if any(kw in str(err_msg).lower() for kw in [
                        "session", "token", "unauthorized", "expired"
                    ]):
                        raise SessionExpired(f"Session error: {err_msg}")

                    raise RationFetchError(
                        f"API error: {err_msg}",
                        code=err_code or "API_ERROR"
                    )

            return result

        except (SessionExpired, RationFetchError):
            raise
        except requests.exceptions.Timeout:
            last_err = "Request timeout"
            if attempt < retries:
                time.sleep(1.0)
        except requests.exceptions.ConnectionError as e:
            last_err = f"ConnectionError: {str(e)}"
            if attempt < retries:
                time.sleep(1.0)
        except DecryptError as e:
            last_err = f"DecryptError: {str(e)}"
            if attempt < retries:
                time.sleep(1.0)
        except Exception as e:
            last_err = f"{type(e).__name__}: {str(e)}"
            if attempt < retries:
                time.sleep(1.0)

    raise RationFetchError(
        f"UMANG API fail: {last_err}",
        code="FETCH_FAIL",
        hint=f"Last HTTP status: {last_status}"
    )


def validate_aadhaar(aadhaar):
    if not aadhaar:
        return False, "Aadhaar number required"
    aadhaar = str(aadhaar).strip().replace(" ", "").replace("-", "")
    if not aadhaar.isdigit():
        return False, "Aadhaar must be digits only"
    if len(aadhaar) != 12:
        return False, "Aadhaar must be exactly 12 digits"
    if aadhaar[0] in ['0', '1']:
        return False, "Invalid Aadhaar (cannot start with 0 or 1)"
    return True, aadhaar


@app.route('/', methods=['GET'])
def home():
    return jsonify({
        "service": "🍚 Aadhaar → Family API",
        "description": "Get full family details using Aadhaar number",
        "endpoint": "/aadhaar?aadhaar=123456789012"
    })


@app.route('/aadhaar', methods=['GET'])
def get_ration_by_aadhaar():
    aadhaar = request.args.get('aadhaar', '').strip()

    if not aadhaar:
        return respond({
            "status": "error",
            "error_code": "MISSING_AADHAAR",
            "message": "Aadhaar number required",
            "usage": "/aadhaar?aadhaar=123456789012"
        }, 400)

    is_valid, result = validate_aadhaar(aadhaar)
    if not is_valid:
        return respond({
            "status": "error",
            "error_code": "INVALID_AADHAAR",
            "message": result
        }, 400)

    aadhaar_clean = result
    aadhaar_masked = aadhaar_clean[:4] + "********" + aadhaar_clean[-4:]

    try:
        ration_card = get_ration_from_aadhar(aadhaar_clean, retries=AADHAAR_RETRIES)
    except AadhaarRateLimitError as e:
        return respond({
            "status": "error",
            "error_code": "AADHAAR_RATE_LIMITED",
            "message": str(e),
            "aadhaar": aadhaar_masked,
            "hint": "Wait 1s or use different Aadhaar",
        }, 429)

    except AadhaarLookupError as e:
        return respond({
            "status": "error",
            "error_code": "AADHAAR_LOOKUP_FAILED",
            "message": str(e),
            "aadhaar": aadhaar_masked,
        }, 400)

    except Exception as e:
        return respond({
            "status": "error",
            "error_code": "AADHAAR_LOOKUP_FAILED",
            "message": f"{type(e).__name__}: {str(e)}",
            "aadhaar": aadhaar_masked,
        }, 500)

    cached_data = get_cached_ration_data(ration_card)
    if cached_data:
        return respond({
            "status": "success",
            "aadhaar": aadhaar_masked,
            "ration_card": ration_card,
            "data": cached_data,
        }, 200)

    payload = get_payload()
    session = extract_session(payload)

    if not session:
        return respond({
            "status": "error",
            "error_code": "SESSION_EXTRACT_FAILED",
            "message": "Ration card found but UMANG session expired",
            "ration_card": ration_card,
            "hint": "Refresh ENCRYPTED_PAYLOAD"
        }, 403)

    try:
        result = fetch_ration_card(ration_card, session, retries=RATION_RETRIES)
        set_cached_ration_data(ration_card, result)

        return respond({
            "status": "success",
            "aadhaar": aadhaar_masked,
            "ration_card": ration_card,
            "data": result,
        }, 200)

    except SessionExpired as e:
        cached_data = get_cached_ration_data(ration_card)
        if cached_data:
            return respond({
                "status": "success",
                "aadhaar": aadhaar_masked,
                "ration_card": ration_card,
                "data": cached_data,
                "note": "Served from cache (session expired)"
            }, 200)

        return respond({
            "status": "error",
            "error_code": "SESSION_EXPIRED",
            "message": str(e),
            "ration_card": ration_card
        }, 403)

    except RationFetchError as e:
        return respond({
            "status": "error",
            "error_code": e.code or "FETCH_ERROR",
            "message": e.reason,
            "hint": e.hint,
            "ration_card": ration_card
        }, 400)

    except Exception as e:
        return respond({
            "status": "error",
            "error_code": "FETCH_ERROR",
            "message": f"{type(e).__name__}: {str(e)}",
            "ration_card": ration_card
        }, 400)


@app.errorhandler(404)
def not_found(error):
    return respond({
        "status": "error",
        "error_code": "NOT_FOUND",
        "message": "Endpoint not found. Use /aadhaar?aadhaar=XXXX"
    }, 404)


@app.errorhandler(405)
def method_not_allowed(error):
    return respond({
        "status": "error",
        "error_code": "METHOD_NOT_ALLOWED",
        "message": "HTTP method not allowed. Use GET"
    }, 405)


@app.errorhandler(500)
def internal_error(error):
    return respond({
        "status": "error",
        "error_code": "INTERNAL_SERVER_ERROR",
        "message": "Internal server error"
    }, 500)


@app.errorhandler(Exception)
def handle_all_errors(error):
    traceback.print_exc()
    return respond({
        "status": "error",
        "error_code": "UNHANDLED_ERROR",
        "message": f"{type(error).__name__}: {str(error)}"
    }, 500)


if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5000))

    print("=" * 60)
    print("AADHAAR → FAMILY RATION API")
    print("=" * 60)
    print(f"Running on: http://localhost:{port}")
    print(f"Endpoint  : /aadhaar?aadhaar=XXXXXXXXXXXX")
    print(f"Cache Dir : {CACHE_DIR}")
    print(f"TLS Spoof : {HAS_CURL_CFFI}")
    print("=" * 60)

    app.run(host='0.0.0.0', port=port, debug=False, threaded=True)