import os
import re
import json
import time
import base64
import random
import uuid
import logging
import threading
from datetime import datetime
from collections import OrderedDict

from flask import Flask, request, jsonify
from Crypto.Cipher import AES, PKCS1_OAEP
from Crypto.Hash import SHA256
from Crypto.PublicKey import RSA
from Crypto.Util.Padding import pad, unpad
from Crypto.Random import get_random_bytes
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

try:
    from curl_cffi import requests as curl_requests
    HAS_CURL_CFFI = True
except ImportError:
    HAS_CURL_CFFI = False

app = Flask(__name__)

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
log = logging.getLogger("ration_api")

MERATION_AES_KEY = bytes.fromhex("64ca098b0a8481987615e69b0f8d43ef")
MERATION_AES_IV = bytes.fromhex("6e696340696d70647323646564757030")
MERATION_API_KEY = os.environ.get("MERATION_API_KEY", "1a7a78f970a7a6d0a5042aebc0fbf4a67c999a87c9fde871b17017c82b477396")
MERATION_BASE_URL = "https://meraration.nic.in/onorc/v1"

UMANG_API_KEY = os.environ.get("UMANG_API_KEY", "VKE9PnbY5k1ZYapR5PyYQ33I26sXTX569Ed7eqyg")
UMANG_POST_URL = "https://apigw.umangapp.in/onorcApi/ws1/getrationcard"
UMANG_DEPTID = "317"
UMANG_FORTRKR = "0"
UMANG_SRVID = "1519"
UMANG_SUBSID = "0"
UMANG_SUBSID2 = "0"
UMANG_TENANTID = ""

IS_VERCEL = os.environ.get("VERCEL", "") == "1" or os.environ.get("VERCEL_ENV", "") != ""
CACHE_DIR = "/tmp" if IS_VERCEL else os.path.join(os.path.expanduser("~"), ".ration_cache")
try:
    os.makedirs(CACHE_DIR, exist_ok=True)
except Exception:
    CACHE_DIR = "/tmp"
    os.makedirs(CACHE_DIR, exist_ok=True)

SESSION_FILE = os.path.join(CACHE_DIR, "session.json")
COOLDOWN_FILE = os.path.join(CACHE_DIR, "cooldown.json")
AADHAAR_CACHE_FILE = os.path.join(CACHE_DIR, "aadhaar_cache.json")
RATION_CACHE_FILE = os.path.join(CACHE_DIR, "ration_cache.json")

if IS_VERCEL:
    REQUEST_TIMEOUT = 8
    CONNECT_TIMEOUT = 4
    RATION_RETRIES = 1
    AADHAAR_RETRIES = 1
else:
    REQUEST_TIMEOUT = 15
    CONNECT_TIMEOUT = 8
    RATION_RETRIES = 3
    AADHAAR_RETRIES = 2

AADHAAR_COOLDOWN = 1
AADHAAR_CACHE_TTL = 86400
RATION_CACHE_TTL = 86400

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

DEFAULT_ENCRYPTED_PAYLOAD = os.environ.get("UMANG_PAYLOAD", "")

USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/153.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/152.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/153.0.0.0 Safari/537.36",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/153.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:128.0) Gecko/20100101 Firefox/128.0",
    "Mozilla/5.0 (iPhone; CPU iPhone OS 17_5 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.5 Mobile/15E148 Safari/604.1",
    "Mozilla/5.0 (Linux; Android 14; SM-S918B) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/153.0.0.0 Mobile Safari/537.36",
]
ACCEPT_LANGS = ["en-US,en;q=0.9", "en-GB,en;q=0.9", "en-IN,en;q=0.9,hi;q=0.8", "en;q=0.9"]
PLATFORMS = ["linux", "android", "ios", "windows", "macos"]


def build_session():
    s = requests.Session()
    retry = Retry(total=3, backoff_factor=0.6, status_forcelist=(429, 500, 502, 503, 504),
                  allowed_methods=frozenset(["POST", "GET"]))
    adapter = HTTPAdapter(max_retries=retry, pool_connections=20, pool_maxsize=20)
    s.mount("https://", adapter)
    s.mount("http://", adapter)
    return s


SESSION = build_session()


def get_random_ua():
    return random.choice(USER_AGENTS)


def get_random_lang():
    return random.choice(ACCEPT_LANGS)


def random_device_id():
    return str(random.randint(10**14, 10**15 - 1))


def random_india_location():
    return {"lat": f"{random.uniform(8.0, 35.0):.6f}", "lon": f"{random.uniform(68.0, 97.0):.6f}"}


def fast_delay(a, b):
    time.sleep(random.uniform(a, b))


def normalize_aadhar(raw):
    return re.sub(r"\s+", "", str(raw or ""))


def valid_aadhar(a):
    return a.isdigit() and len(a) == 12 and a[0] not in ("0", "1")


def meration_encrypt_aadhar(aadhar):
    cipher = AES.new(MERATION_AES_KEY, AES.MODE_CBC, MERATION_AES_IV)
    ct = cipher.encrypt(pad(aadhar.encode("utf-8"), AES.block_size))
    return base64.b64encode(base64.b64encode(ct)).decode("utf-8")


def fetch_ration_card_number(aadhar, retries=AADHAAR_RETRIES):
    last_err = None
    for attempt in range(1, retries + 1):
        try:
            if attempt > 1:
                fast_delay(0.4, 1.0)
            headers = OrderedDict([
                ("accept", "application/json, text/plain, */*"),
                ("accept-language", get_random_lang()),
                ("content-type", "application/json"),
                ("language", "en"),
                ("userid", ""),
                ("authorization", "Bearer"),
                ("key", MERATION_API_KEY),
                ("origin", "https://meraration.nic.in"),
                ("referer", "https://meraration.nic.in/"),
                ("user-agent", get_random_ua()),
                ("x-request-id", str(uuid.uuid4())),
            ])
            payload = {"aadharNumber": meration_encrypt_aadhar(aadhar), "forceUpdate": ""}
            if HAS_CURL_CFFI:
                r = curl_requests.post(
                    f"{MERATION_BASE_URL}/verifyAadharNumber",
                    json=payload, headers=dict(headers),
                    impersonate="chrome124",
                    timeout=(CONNECT_TIMEOUT, REQUEST_TIMEOUT),
                )
            else:
                r = SESSION.post(
                    f"{MERATION_BASE_URL}/verifyAadharNumber",
                    json=payload, headers=dict(headers),
                    timeout=(CONNECT_TIMEOUT, REQUEST_TIMEOUT),
                )
            if r.status_code == 429:
                last_err = "rate limited"
                if attempt < retries:
                    time.sleep(1.0)
                continue
            r.raise_for_status()
            data = r.json()
            if not data.get("success"):
                return {"success": False, "error": data.get("message", "Lookup failed")}
            d = data.get("data", {}) or {}
            rc = d.get("rationCardNumber") or d.get("ration_card_number") or d.get("rationcardno")
            if not rc:
                return {"success": False, "error": "rationCardNumber missing in response", "raw": data}
            return {
                "success": True,
                "rationCardNumber": str(rc).strip(),
                "txnId": d.get("txnId"),
                "imeiNo": d.get("imeiNo", "N/A"),
                "message": d.get("message", "Success"),
            }
        except requests.exceptions.Timeout:
            last_err = "timeout"
            if attempt < retries:
                time.sleep(1.0)
        except requests.exceptions.HTTPError as e:
            code = e.response.status_code if e.response is not None else "?"
            last_err = f"HTTP {code}"
            if attempt < retries and code not in (401, 403):
                time.sleep(1.0)
            elif code in (401, 403):
                break
        except Exception as e:
            last_err = f"{type(e).__name__}: {e}"
            if attempt < retries:
                time.sleep(1.0)
    return {"success": False, "error": f"Lookup failed: {last_err}"}


class DecryptError(Exception):
    pass


def _clean(s):
    if not s or not isinstance(s, str):
        raise DecryptError("empty input")
    return s.replace("\n", "").replace("\r", "").replace("\t", "").replace(" ", "").strip()


def crypto_decrypt(blob):
    parts = _clean(blob).split(":")
    if len(parts) != 3:
        raise DecryptError(f"expected 3 parts, got {len(parts)}")
    ek, eiv, ed = map(base64.b64decode, parts)
    pk = RSA.import_key(PRIVATE_KEY_PEM)
    rs = PKCS1_OAEP.new(pk, hashAlgo=SHA256)
    aes_key = rs.decrypt(ek)
    aes_iv = rs.decrypt(eiv)
    aes = AES.new(aes_key, AES.MODE_CBC, iv=aes_iv)
    return unpad(aes.decrypt(ed), AES.block_size).decode("utf-8")


def crypto_encrypt(payload_dict):
    ak = get_random_bytes(32)
    aiv = get_random_bytes(16)
    aes = AES.new(ak, AES.MODE_CBC, iv=aiv)
    ed = aes.encrypt(pad(json.dumps(payload_dict).encode("utf-8"), AES.block_size))
    pk = RSA.import_key(PUBLIC_KEY_PEM)
    rs = PKCS1_OAEP.new(pk, hashAlgo=SHA256)
    return ":".join([
        base64.b64encode(rs.encrypt(ak)).decode(),
        base64.b64encode(rs.encrypt(aiv)).decode(),
        base64.b64encode(ed).decode(),
    ])


_cooldown_lock = threading.RLock()
_cooldown_cache = {}
_cache_loaded = False


def _load_cooldown():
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


def _save_cooldown(data):
    try:
        with open(COOLDOWN_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f)
    except Exception:
        pass


def check_cooldown(aadhar):
    with _cooldown_lock:
        data = _load_cooldown()
        rec = data.get(aadhar)
        if not rec:
            return False, 0
        elapsed = time.time() - rec.get("last_attempt", 0)
        if elapsed < AADHAAR_COOLDOWN:
            return True, int(AADHAAR_COOLDOWN - elapsed)
        return False, 0


def mark_attempt(aadhar):
    with _cooldown_lock:
        data = _load_cooldown()
        now = time.time()
        data[aadhar] = {"last_attempt": now, "last_attempt_iso": datetime.now().isoformat()}
        cutoff = now - 86400
        data = {k: v for k, v in data.items() if v.get("last_attempt", 0) > cutoff}
        _save_cooldown(data)


def _load_cache(path):
    if not os.path.exists(path):
        return {}
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def _save_cache(path, data):
    try:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
    except Exception:
        pass


def get_cached_aadhar(aadhar):
    cache = _load_cache(AADHAAR_CACHE_FILE)
    rec = cache.get(aadhar)
    if not rec:
        return None
    if time.time() - rec.get("cached_at", 0) > AADHAAR_CACHE_TTL:
        del cache[aadhar]
        _save_cache(AADHAAR_CACHE_FILE, cache)
        return None
    return rec.get("ration_card")


def set_cached_aadhar(aadhar, rc):
    cache = _load_cache(AADHAAR_CACHE_FILE)
    cache[aadhar] = {"ration_card": rc, "cached_at": time.time(), "cached_at_iso": datetime.now().isoformat()}
    cutoff = time.time() - (7 * 86400)
    cache = {k: v for k, v in cache.items() if v.get("cached_at", 0) > cutoff}
    _save_cache(AADHAAR_CACHE_FILE, cache)


def get_cached_family(rc):
    cache = _load_cache(RATION_CACHE_FILE)
    rec = cache.get(str(rc))
    if not rec:
        return None
    if time.time() - rec.get("cached_at", 0) > RATION_CACHE_TTL:
        del cache[str(rc)]
        _save_cache(RATION_CACHE_FILE, cache)
        return None
    return rec.get("data")


def set_cached_family(rc, data):
    cache = _load_cache(RATION_CACHE_FILE)
    cache[str(rc)] = {"data": data, "cached_at": time.time(), "cached_at_iso": datetime.now().isoformat()}
    cutoff = time.time() - (7 * 86400)
    cache = {k: v for k, v in cache.items() if v.get("cached_at", 0) > cutoff}
    _save_cache(RATION_CACHE_FILE, cache)


class SessionExpired(Exception):
    pass


class FamilyFetchError(Exception):
    pass


def load_payload():
    if DEFAULT_ENCRYPTED_PAYLOAD:
        return DEFAULT_ENCRYPTED_PAYLOAD
    if os.path.exists(SESSION_FILE):
        try:
            with open(SESSION_FILE, "r", encoding="utf-8") as f:
                return json.load(f).get("encrypted_payload", "")
        except Exception:
            return ""
    return ""


def extract_session(blob):
    if not blob:
        return None
    try:
        data = json.loads(crypto_decrypt(blob))
        tkn = data.get("tkn") or data.get("token") or ""
        if not tkn:
            return None
        return {
            "tkn": tkn,
            "usrid": data.get("usrid") or data.get("userId") or "",
            "sessionId": data.get("sessionId") or data.get("session_id") or tkn,
        }
    except Exception as e:
        log.warning(f"session extract failed: {type(e).__name__}: {e}")
        return None


def fetch_family(rc_number, session, retries=RATION_RETRIES):
    last_err = None
    for attempt in range(1, retries + 1):
        try:
            if attempt > 1:
                fast_delay(0.3, 0.8)
            loc = random_india_location()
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
                "pltfrm": random.choice(PLATFORMS),
                "did": random_device_id(),
                "deptid": UMANG_DEPTID,
                "formtrkr": UMANG_FORTRKR,
                "srvid": UMANG_SRVID,
                "subsid": UMANG_SUBSID,
                "subsid2": UMANG_SUBSID2,
                "id": rc_number,
                "sessionId": session["sessionId"],
                "userName": "umang",
                "idType": "R",
                "token": "Um@93259@",
            }
            headers = OrderedDict([
                ("accept", "application/json, text/plain, */*"),
                ("accept-language", get_random_lang()),
                ("content-type", "application/json"),
                ("deptid", UMANG_DEPTID),
                ("formtrkr", UMANG_FORTRKR),
                ("origin", "https://web.umang.gov.in"),
                ("referer", "https://web.umang.gov.in/"),
                ("srvid", UMANG_SRVID),
                ("subsid", UMANG_SUBSID),
                ("subsid2", UMANG_SUBSID2),
                ("tenantid", UMANG_TENANTID),
                ("user-agent", get_random_ua()),
                ("x-api-key", UMANG_API_KEY),
                ("x-request-id", str(uuid.uuid4())),
            ])
            r = SESSION.post(UMANG_POST_URL, headers=dict(headers),
                             data=crypto_encrypt(payload),
                             timeout=(CONNECT_TIMEOUT, REQUEST_TIMEOUT))
            if r.status_code in (401, 403):
                raise SessionExpired(f"HTTP {r.status_code} - session invalid")
            if r.status_code == 429:
                last_err = "rate limited"
                if attempt < retries:
                    time.sleep(1.0 * attempt)
                continue
            r.raise_for_status()
            result = json.loads(crypto_decrypt(r.text))
            if isinstance(result, dict) and (result.get("error") or result.get("errorCode")):
                msg = result.get("error") or result.get("message") or "API error"
                if any(k in str(msg).lower() for k in ("session", "token", "unauthorized", "expired")):
                    raise SessionExpired(msg)
                raise FamilyFetchError(msg)
            return result
        except (SessionExpired, FamilyFetchError):
            raise
        except Exception as e:
            last_err = f"{type(e).__name__}: {e}"
            if attempt < retries:
                time.sleep(1.0)
    raise FamilyFetchError(f"family fetch failed: {last_err}")


@app.get("/")
def index():
    return jsonify({
        "service": "Mera Ration Card Lookup API",
        "version": "1.0.0",
        "endpoints": {
            "GET /health": "health check",
            "GET /api/ration/lookup/<aadhar>": "GET lookup",
            "POST /api/ration/lookup": "body {\"aadhar\": \"12 digits\"}",
            "GET /api/ration/family/<rc>": "optional family details (needs UMANG session)",
        },
    })


@app.get("/health")
def health():
    return jsonify({"status": "ok", "version": "1.0.0"})


@app.get("/api/ration/lookup/<aadhar>")
def api_lookup_get(aadhar):
    clean = normalize_aadhar(aadhar)
    if not valid_aadhar(clean):
        return jsonify({"success": False, "error": "Invalid Aadhar (12 digits, cannot start with 0 or 1)"}), 400

    cached = get_cached_aadhar(clean)
    if cached:
        return jsonify({"success": True, "rationCardNumber": cached, "source": "cache"}), 200

    locked, remaining = check_cooldown(clean)
    if locked:
        return jsonify({"success": False, "error": f"Cooldown: wait {remaining}s"}), 429

    mark_attempt(clean)
    result = fetch_ration_card_number(clean, retries=AADHAAR_RETRIES)
    if result.get("success"):
        set_cached_aadhar(clean, result["rationCardNumber"])
        return jsonify(result), 200
    return jsonify(result), 422


@app.post("/api/ration/lookup")
def api_lookup_post():
    if not request.is_json:
        return jsonify({"success": False, "error": "Content-Type must be application/json"}), 415
    body = request.get_json(silent=True) or {}
    aadhar = normalize_aadhar(body.get("aadhar") or body.get("aadharNumber") or "")
    if not valid_aadhar(aadhar):
        return jsonify({"success": False, "error": "Invalid Aadhar (12 digits, cannot start with 0 or 1)"}), 400

    cached = get_cached_aadhar(aadhar)
    if cached:
        return jsonify({"success": True, "rationCardNumber": cached, "source": "cache"}), 200

    locked, remaining = check_cooldown(aadhar)
    if locked:
        return jsonify({"success": False, "error": f"Cooldown: wait {remaining}s"}), 429

    mark_attempt(aadhar)
    result = fetch_ration_card_number(aadhar, retries=AADHAAR_RETRIES)
    if result.get("success"):
        set_cached_aadhar(aadhar, result["rationCardNumber"])
        return jsonify(result), 200
    return jsonify(result), 422


@app.get("/api/ration/family/<rc>")
def api_family_get(rc):
    rc = str(rc).strip()
    if not rc.isdigit():
        return jsonify({"success": False, "error": "Invalid ration card number"}), 400

    cached = get_cached_family(rc)
    if cached:
        return jsonify({"success": True, "rationCardNumber": rc, "data": cached, "source": "cache"}), 200

    session = extract_session(load_payload())
    if not session:
        return jsonify({
            "success": False,
            "error": "UMANG session unavailable",
            "hint": "Set UMANG_PAYLOAD env with a valid session, or use /api/ration/lookup which does not need it",
        }), 503

    try:
        result = fetch_family(rc, session)
        set_cached_family(rc, result)
        return jsonify({"success": True, "rationCardNumber": rc, "data": result}), 200
    except SessionExpired as e:
        return jsonify({"success": False, "error": f"Session expired: {e}"}), 403
    except FamilyFetchError as e:
        return jsonify({"success": False, "error": str(e)}), 422


@app.errorhandler(404)
def not_found(e):
    return jsonify({"success": False, "error": "Endpoint not found"}), 404


@app.errorhandler(405)
def not_allowed(e):
    return jsonify({"success": False, "error": "Method not allowed"}), 405


@app.errorhandler(Exception)
def unhandled(e):
    log.exception("unhandled")
    return jsonify({"success": False, "error": f"{type(e).__name__}: {e}"}), 500


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)), debug=False, threaded=True)