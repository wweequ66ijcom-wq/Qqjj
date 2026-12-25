#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""بوت VPN — تيليجرام (نسخة Python 3 — مكتبات قياسية فقط)

نفس وظائف نسخة Rust بالكامل: قائمة الدول، البروتوكولات، المدد، حساب لكل مستخدم،
تجديد/حذف/فحص، حالة السيرفرات، ولوحة تحكم للمشرف (3x-ui / Marzban) + روابط جاهزة.

التشغيل:
    python3 vpnbot.py
(يقرأ bot.env و vpnbot_data.json من المجلد الحالي)
"""

import base64
import json
import os
import ssl
import sys
import time
import uuid
import socket
import html
import urllib.error
import urllib.parse
import urllib.request

# ===================== utils =====================


def now_secs():
    return int(time.time())


def jstr(v, k):
    if not isinstance(v, dict):
        return ""
    x = v.get(k)
    return x if isinstance(x, str) else ""


def jint(v, k):
    if not isinstance(v, dict):
        return 0
    x = v.get(k)
    if isinstance(x, bool):
        return 0
    if isinstance(x, (int, float)):
        return int(x)
    if isinstance(x, str):
        try:
            return int(x.strip())
        except Exception:
            return 0
    return 0


def jint_or(v, k, default):
    if not isinstance(v, dict):
        return default
    x = v.get(k)
    if isinstance(x, bool):
        return default
    if isinstance(x, (int, float)):
        return int(x)
    if isinstance(x, str):
        try:
            return int(x.strip())
        except Exception:
            return default
    return default


def jbool(v, k):
    if not isinstance(v, dict):
        return False
    x = v.get(k)
    return x if isinstance(x, bool) else False


def esc(s):
    return html.escape(s or "", quote=False)


def urlenc(s):
    return urllib.parse.quote(s or "", safe="-_.~")


def read_env(path):
    m = {}
    try:
        with open(path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#"):
                    continue
                if "=" in line:
                    i = line.index("=")
                    m[line[:i].strip()] = line[i + 1:].strip().strip('"')
    except OSError:
        pass
    return m


def rand_bytes(n):
    try:
        return os.urandom(n)
    except Exception:
        t = int(time.time() * 1000000) ^ id(object())
        return bytes(((t >> ((i % 8) * 8)) & 0xFF) ^ ((i * 37) & 0xFF) for i in range(n))


def rand_hex(n):
    return rand_bytes(n).hex()


def rand_pass(n):
    cs = "abcdefghijkmnopqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    b = rand_bytes(n)
    return "".join(cs[x % len(cs)] for x in b)


def uuid_v4():
    return str(uuid.uuid4())


def b64(data):
    if isinstance(data, str):
        data = data.encode("utf-8")
    return base64.b64encode(data).decode("ascii")


def b64dec(s):
    out = bytearray()
    buf = 0
    bits = 0
    for ch in s:
        o = ord(ch)
        if 65 <= o <= 90:
            v = o - 65
        elif 97 <= o <= 122:
            v = o - 97 + 26
        elif 48 <= o <= 57:
            v = o - 48 + 52
        elif o == 43:  # +
            v = 62
        elif o == 47:  # /
            v = 63
        else:
            continue
        buf = (buf << 6) | v
        bits += 6
        if bits >= 8:
            bits -= 8
            out.append((buf >> bits) & 0xFF)
            buf &= (1 << bits) - 1 if bits else 0
    return bytes(out)


def fmt_date(ts):
    # القاهرة UTC+2
    t = time.gmtime(int(ts) + 2 * 3600)
    return time.strftime("%Y-%m-%d %H:%M", t)


def flag(cc):
    if not isinstance(cc, str) or len(cc) != 2 or not cc.isalpha() or not cc.isascii():
        return "🏳"
    try:
        return chr(0x1F1E6 + ord(cc[0].upper()) - 65) + chr(0x1F1E6 + ord(cc[1].upper()) - 65)
    except Exception:
        return "🏳"


def tcp_check(host, port, timeout_ms):
    if not host or port <= 0 or port > 65535:
        return None
    t0 = time.time()
    try:
        infos = socket.getaddrinfo(host, int(port), type=socket.SOCK_STREAM)
        if not infos:
            return None
        af, stype, proto, _, sa = infos[0]
        s = socket.socket(af, stype, proto)
        try:
            s.settimeout(timeout_ms / 1000.0)
            s.connect(sa)
        finally:
            s.close()
        return int((time.time() - t0) * 1000)
    except Exception:
        return None


COUNTRIES = [
    ("EG", "مصر"), ("SA", "السعودية"), ("AE", "الإمارات"), ("KW", "الكويت"), ("QA", "قطر"),
    ("BH", "البحرين"), ("OM", "عمان"), ("JO", "الأردن"), ("LB", "لبنان"), ("SY", "سوريا"),
    ("IQ", "العراق"), ("PS", "فلسطين"), ("YE", "اليمن"), ("SD", "السودان"), ("LY", "ليبيا"),
    ("TN", "تونس"), ("DZ", "الجزائر"), ("MA", "المغرب"), ("TR", "تركيا"), ("IR", "إيران"),
    ("US", "أمريكا"), ("GB", "بريطانيا"), ("DE", "ألمانيا"), ("FR", "فرنسا"), ("NL", "هولندا"),
    ("IT", "إيطاليا"), ("ES", "إسبانيا"), ("PT", "البرتغال"), ("BE", "بلجيكا"), ("CH", "سويسرا"),
    ("AT", "النمسا"), ("SE", "السويد"), ("NO", "النرويج"), ("DK", "الدنمارك"), ("FI", "فنلندا"),
    ("PL", "بولندا"), ("CZ", "التشيك"), ("RO", "رومانيا"), ("HU", "المجر"), ("GR", "اليونان"),
    ("BG", "بلغاريا"), ("RS", "صربيا"), ("HR", "كرواتيا"), ("UA", "أوكرانيا"), ("RU", "روسيا"),
    ("BY", "بيلاروسيا"), ("LT", "ليتوانيا"), ("LV", "لاتفيا"), ("EE", "إستونيا"), ("IE", "أيرلندا"),
    ("IS", "آيسلندا"), ("LU", "لوكسمبورغ"), ("SK", "سلوفاكيا"), ("SI", "سلوفينيا"), ("MD", "مولدوفا"),
    ("AL", "ألبانيا"), ("MK", "مقدونيا"), ("BA", "البوسنة"), ("ME", "الجبل الأسود"), ("CY", "قبرص"),
    ("MT", "مالطا"), ("CA", "كندا"), ("MX", "المكسيك"), ("BR", "البرازيل"), ("AR", "الأرجنتين"),
    ("CL", "تشيلي"), ("CO", "كولومبيا"), ("PE", "بيرو"), ("VE", "فنزويلا"), ("EC", "الإكوادور"),
    ("UY", "أوروغواي"), ("PY", "باراغواي"), ("BO", "بوليفيا"), ("CR", "كوستاريكا"), ("PA", "بنما"),
    ("CU", "كوبا"), ("DO", "الدومينيكان"), ("PR", "بورتوريكو"), ("JM", "جامايكا"), ("TT", "ترينيداد"),
    ("GT", "غواتيمالا"), ("HN", "هندوراس"), ("SV", "السلفادور"), ("NI", "نيكاراغوا"), ("BS", "الباهاما"),
    ("CN", "الصين"), ("JP", "اليابان"), ("KR", "كوريا الجنوبية"), ("IN", "الهند"), ("PK", "باكستان"),
    ("BD", "بنغلاديش"), ("ID", "إندونيسيا"), ("MY", "ماليزيا"), ("SG", "سنغافورة"), ("TH", "تايلاند"),
    ("VN", "فيتنام"), ("PH", "الفلبين"), ("HK", "هونغ كونغ"), ("TW", "تايوان"), ("AU", "أستراليا"),
    ("NZ", "نيوزيلندا"), ("LK", "سريلانكا"), ("NP", "نيبال"), ("MM", "ميانمار"), ("KH", "كمبوديا"),
    ("LA", "لاوس"), ("MN", "منغوليا"), ("KZ", "كازاخستان"), ("UZ", "أوزبكستان"), ("AZ", "أذربيجان"),
    ("GE", "جورجيا"), ("AM", "أرمينيا"), ("AF", "أفغانستان"), ("ZA", "جنوب أفريقيا"), ("NG", "نيجيريا"),
    ("KE", "كينيا"), ("ET", "إثيوبيا"), ("GH", "غانا"), ("TZ", "تنزانيا"), ("UG", "أوغندا"),
    ("ZW", "زيمبابوي"), ("ZM", "زامبيا"), ("AO", "أنغولا"), ("MZ", "موزمبيق"), ("CM", "الكاميرون"),
    ("CI", "ساحل العاج"), ("SN", "السنغال"), ("RW", "رواندا"), ("BW", "بوتسوانا"), ("NA", "ناميبيا"),
    ("MU", "موريشيوس"), ("IL", "إسرائيل"), ("XK", "كوسوفو"), ("LI", "ليختنشتاين"), ("MC", "موناكو"),
    ("AD", "أندورا"),
]

EN_NAMES = [
    ("EG", "egypt"), ("SA", "saudi"), ("AE", "emirates"), ("AE", "uae"), ("KW", "kuwait"),
    ("QA", "qatar"), ("BH", "bahrain"), ("OM", "oman"), ("JO", "jordan"), ("LB", "lebanon"),
    ("SY", "syria"), ("IQ", "iraq"), ("PS", "palestine"), ("YE", "yemen"), ("SD", "sudan"),
    ("LY", "libya"), ("TN", "tunisia"), ("DZ", "algeria"), ("MA", "morocco"), ("TR", "turkey"),
    ("IR", "iran"), ("US", "united states"), ("US", "usa"), ("US", "america"), ("GB", "united kingdom"),
    ("GB", "britain"), ("GB", "england"), ("DE", "germany"), ("FR", "france"), ("NL", "netherlands"),
    ("NL", "holland"), ("IT", "italy"), ("ES", "spain"), ("PT", "portugal"), ("BE", "belgium"),
    ("CH", "switzerland"), ("AT", "austria"), ("SE", "sweden"), ("NO", "norway"), ("DK", "denmark"),
    ("FI", "finland"), ("PL", "poland"), ("CZ", "czech"), ("RO", "romania"), ("HU", "hungary"),
    ("GR", "greece"), ("BG", "bulgaria"), ("RS", "serbia"), ("HR", "croatia"), ("UA", "ukraine"),
    ("RU", "russia"), ("BY", "belarus"), ("LT", "lithuania"), ("LV", "latvia"), ("EE", "estonia"),
    ("IE", "ireland"), ("IS", "iceland"), ("LU", "luxembourg"), ("SK", "slovakia"), ("SI", "slovenia"),
    ("MD", "moldova"), ("AL", "albania"), ("MK", "macedonia"), ("BA", "bosnia"), ("ME", "montenegro"),
    ("CY", "cyprus"), ("MT", "malta"), ("CA", "canada"), ("MX", "mexico"), ("BR", "brazil"),
    ("AR", "argentina"), ("CL", "chile"), ("CO", "colombia"), ("PE", "peru"), ("VE", "venezuela"),
    ("EC", "ecuador"), ("UY", "uruguay"), ("PY", "paraguay"), ("BO", "bolivia"), ("CR", "costa rica"),
    ("PA", "panama"), ("CU", "cuba"), ("DO", "dominican"), ("PR", "puerto rico"), ("JM", "jamaica"),
    ("TT", "trinidad"), ("GT", "guatemala"), ("HN", "honduras"), ("SV", "salvador"), ("NI", "nicaragua"),
    ("BS", "bahamas"), ("CN", "china"), ("JP", "japan"), ("KR", "korea"), ("IN", "india"),
    ("PK", "pakistan"), ("BD", "bangladesh"), ("ID", "indonesia"), ("MY", "malaysia"), ("SG", "singapore"),
    ("TH", "thailand"), ("VN", "vietnam"), ("PH", "philippines"), ("HK", "hong kong"), ("TW", "taiwan"),
    ("AU", "australia"), ("NZ", "new zealand"), ("LK", "sri lanka"), ("NP", "nepal"), ("MM", "myanmar"),
    ("KH", "cambodia"), ("LA", "laos"), ("MN", "mongolia"), ("KZ", "kazakhstan"), ("UZ", "uzbekistan"),
    ("AZ", "azerbaijan"), ("GE", "georgia"), ("AM", "armenia"), ("AF", "afghanistan"),
    ("ZA", "south africa"), ("NG", "nigeria"), ("KE", "kenya"), ("ET", "ethiopia"), ("GH", "ghana"),
    ("TZ", "tanzania"), ("UG", "uganda"), ("ZW", "zimbabwe"), ("ZM", "zambia"), ("AO", "angola"),
    ("MZ", "mozambique"), ("CM", "cameroon"), ("CI", "ivory coast"), ("SN", "senegal"), ("RW", "rwanda"),
    ("BW", "botswana"), ("NA", "namibia"), ("MU", "mauritius"), ("IL", "israel"), ("XK", "kosovo"),
    ("LI", "liechtenstein"), ("MC", "monaco"), ("AD", "andorra"),
]

_COUNTRY_NAMES = dict(COUNTRIES)


def country_name(cc):
    return _COUNTRY_NAMES.get(cc, cc)


def guess_cc(text):
    text = text or ""
    up = text.upper()
    tokens = []
    cur = ""
    for ch in up:
        if ch.isascii() and ch.isalnum():
            cur += ch
        else:
            if cur:
                tokens.append(cur)
                cur = ""
    if cur:
        tokens.append(cur)
    for t in tokens:
        for c, _ in COUNTRIES:
            if c == t:
                return c
    for c, n in COUNTRIES:
        if n in text:
            return c
    low = text.lower()
    for c, en in EN_NAMES:
        if en in low:
            return c
    return "??"


def link_cc(link):
    s = (link or "").strip()
    if s.startswith("vmess://"):
        body = s[len("vmess://"):].split("#")[0]
        dec = b64dec(body).decode("utf-8", "replace")
        try:
            v = json.loads(dec)
        except Exception:
            v = None
        if isinstance(v, dict):
            ps = jstr(v, "ps")
            if ps:
                cc = guess_cc(ps)
                if cc != "??":
                    return cc
    return guess_cc(s)


def btn(text, data):
    return {"text": text, "callback_data": data}


def inline_kb(rows):
    return {"inline_keyboard": rows}


# ===================== link helpers =====================


def host_from_url(u):
    s = (u or "").strip()
    for pref in ("https://", "http://"):
        while s.startswith(pref):
            s = s[len(pref):]
    hostport = s.split("/")[0]
    host = hostport.split(":")[0]
    return host


def proto_label(p):
    return {
        "vless": "VLESS",
        "vmess": "VMess",
        "trojan": "Trojan",
        "shadowsocks": "Shadowsocks",
        "wireguard": "WireGuard",
        "openvpn": "OpenVPN",
        "hysteria2": "Hysteria2",
    }.get(p, p)


def plan_label(d):
    if d == 1:
        return "يوم"
    if d == 7:
        return "7 أيام"
    if d == 30:
        return "30 يوم"
    return f"{d} يوم"


def _parse_port(s, default=443):
    try:
        p = int(s.split(":")[1].strip())
        return p if p > 0 else default
    except Exception:
        return default


def parse_host_port(link):
    s = (link or "").strip()
    if s.startswith("vmess://"):
        body = s[len("vmess://"):].split("#")[0]
        dec = b64dec(body).decode("utf-8", "replace")
        try:
            v = json.loads(dec)
        except Exception:
            v = None
        if isinstance(v, dict):
            host = jstr(v, "add")
            port = jint(v, "port")
            if host:
                return host, (port if port > 0 else 443)
        return "", 0

    parts = s.split("://", 1)
    after = parts[1] if len(parts) > 1 else ""
    authority = after.split("#")[0].split("?")[0]
    if "@" in authority:
        hostport = authority.rsplit("@", 1)[1]
    else:
        # ss:// بصيغة base64 كاملة: base64(method:pass@host:port)
        if s.startswith("ss://"):
            dec = b64dec(authority).decode("utf-8", "replace")
            tail = dec.rsplit("@", 1)[1] if "@" in dec else ""
            if tail:
                host = tail.split(":")[0]
                port = _parse_port(tail)
                if host:
                    return host, port
        hostport = authority
    host = hostport.split(":")[0]
    port = _parse_port(hostport)
    return host, port


def _stream_of(srv):
    raw = jstr(srv, "stream")
    try:
        v = json.loads(raw or "{}")
    except Exception:
        v = {}
    return v if isinstance(v, dict) else {}


def build_link(srv, uuid_, password, email):
    proto = jstr(srv, "proto")
    host = jstr(srv, "host")
    port = jint(srv, "port")
    remark = jstr(srv, "remark") or email
    stream = _stream_of(srv)

    net = jstr(stream, "network") or "tcp"
    sec = jstr(stream, "security") or "none"

    sni = pbk = sid = fp = spx = path = hdr_host = svc = ""

    if sec == "reality":
        rs = stream.get("realitySettings")
        if isinstance(rs, dict):
            sni = jstr(rs, "serverName")
            if not sni:
                names = rs.get("serverNames")
                if isinstance(names, list) and names and isinstance(names[0], str):
                    sni = names[0]
            st_ = rs.get("settings")
            if isinstance(st_, dict):
                pbk = jstr(st_, "publicKey")
                fp = jstr(st_, "fingerprint")
                spx = jstr(st_, "spiderX")
                sid = jstr(st_, "shortId")
                if not sni:
                    sni = jstr(st_, "serverName")
            if not sid:
                ids = rs.get("shortIds")
                if isinstance(ids, list) and ids and isinstance(ids[0], str):
                    sid = ids[0]
    elif sec == "tls":
        ts = stream.get("tlsSettings")
        if isinstance(ts, dict):
            sni = jstr(ts, "serverName")
            fp = jstr(ts, "fingerprint")
            if not fp:
                ss = ts.get("settings")
                if isinstance(ss, dict):
                    fp = jstr(ss, "fingerprint")

    if net == "ws":
        ws = stream.get("wsSettings")
        if isinstance(ws, dict):
            path = jstr(ws, "path")
            hdr_host = jstr(ws, "host")
            h = ws.get("headers")
            if isinstance(h, dict):
                hh = jstr(h, "Host")
                if hh:
                    hdr_host = hh
            if not path:
                ss = ws.get("settings")
                if isinstance(ss, dict):
                    path = jstr(ss, "path")
    elif net == "grpc":
        g = stream.get("grpcSettings")
        if isinstance(g, dict):
            svc = jstr(g, "serviceName")
            if not svc:
                ss = g.get("settings")
                if isinstance(ss, dict):
                    svc = jstr(ss, "serviceName")

    frag = urlenc(remark)

    if proto == "vless":
        q = f"type={net}&security={sec}"
        if sni:
            q += f"&sni={urlenc(sni)}"
        if pbk:
            q += f"&pbk={urlenc(pbk)}"
        if sid:
            q += f"&sid={urlenc(sid)}"
        if fp:
            q += f"&fp={urlenc(fp)}"
        if spx:
            q += f"&spx={urlenc(spx)}"
        if path:
            q += f"&path={urlenc(path)}"
        if hdr_host:
            q += f"&host={urlenc(hdr_host)}"
        if svc:
            q += f"&serviceName={urlenc(svc)}"
        return f"vless://{uuid_}@{host}:{port}?{q}#{frag}"

    if proto == "vmess":
        obj = {
            "v": "2",
            "ps": remark,
            "add": host,
            "port": str(port),
            "id": uuid_,
            "aid": "0",
            "scy": "auto",
            "net": net,
            "type": "none",
            "host": hdr_host,
            "path": path,
            "tls": "tls" if sec == "tls" else "",
            "sni": sni,
            "alpn": "",
        }
        body = json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        return "vmess://" + b64(body)

    if proto == "trojan":
        s2 = "tls" if sec == "none" else sec
        q = f"security={s2}&type={net}"
        if sni:
            q += f"&sni={urlenc(sni)}"
        if path:
            q += f"&path={urlenc(path)}"
        if hdr_host:
            q += f"&host={urlenc(hdr_host)}"
        return f"trojan://{password}@{host}:{port}?{q}#{frag}"

    if proto == "shadowsocks":
        raw = jstr(srv, "settings")
        try:
            settings = json.loads(raw or "{}")
        except Exception:
            settings = {}
        method = jstr(settings, "method") or "aes-256-gcm"
        userinfo = b64(f"{method}:{password}")
        return f"ss://{userinfo}@{host}:{port}#{frag}"

    return f"{proto}://{host}:{port}#{frag}"


def link_cred(link):
    link = link or ""
    if link.startswith("vless://") or link.startswith("trojan://"):
        after = link.split("://", 1)[1] if "://" in link else ""
        authority = after.split("#")[0].split("?")[0]
        if "@" in authority:
            return authority[:authority.rfind("@")]
        return ""
    if link.startswith("vmess://"):
        b = link[len("vmess://"):]
        b = b.split("#")[0]
        dec = b64dec(b).decode("utf-8", "replace")
        try:
            v = json.loads(dec)
        except Exception:
            v = None
        if isinstance(v, dict):
            return jstr(v, "id")
        return ""
    if link.startswith("ss://"):
        after = link[len("ss://"):]
        authority = after.split("#")[0].split("?")[0]
        if "@" in authority:
            dec = b64dec(authority[:authority.rfind("@")]).decode("utf-8", "replace")
        else:
            dec = b64dec(authority).decode("utf-8", "replace")
        if ":" in dec:
            rest = dec.split(":", 1)[1]
            return rest.split("@")[0]
        return ""
    return ""


# ===================== HTTP =====================


class Http:
    def __init__(self, timeout=20, insecure=False):
        self.timeout = timeout
        self.ctx = ssl.create_default_context()
        if insecure:
            self.ctx.check_hostname = False
            self.ctx.verify_mode = ssl.CERT_NONE

    def request(self, method, url, headers=None, body=None, timeout=None):
        hdrs = dict(headers or {})
        data = None
        if body is not None:
            data = body if isinstance(body, (bytes, bytearray)) else str(body).encode("utf-8")
        req = urllib.request.Request(url, data=data, headers=hdrs, method=method)
        try:
            with urllib.request.urlopen(req, timeout=timeout or self.timeout, context=self.ctx) as r:
                return r.status, r.headers, r.read()
        except urllib.error.HTTPError as e:
            try:
                b = e.read()
            except Exception:
                b = b""
            return e.code, e.headers, b


# ===================== bot =====================


def default_data(admin):
    return {
        "settings": {
            "admin": admin,
            "speed_mbps": 20,
            "plans": [1, 7, 30],
            "panel": {"kind": "", "base": "", "user": "", "pass": ""},
        },
        "servers": [],
        "accounts": [],
        "seq": 1,
        "offset": 0,
    }


def normalize_data(d, admin):
    base = default_data(admin)
    if not isinstance(d, dict):
        return base
    s = d.get("settings")
    if not isinstance(s, dict):
        s = {}
    settings = base["settings"]
    for k in ("admin", "speed_mbps"):
        if isinstance(s.get(k), int) and not isinstance(s.get(k), bool):
            settings[k] = s[k]
    if isinstance(s.get("plans"), list):
        settings["plans"] = s["plans"]
    if isinstance(s.get("panel"), dict):
        p = settings["panel"]
        for k in ("kind", "base", "user", "pass"):
            if isinstance(s["panel"].get(k), str):
                p[k] = s["panel"][k]
    base["settings"] = settings
    for k in ("servers", "accounts"):
        if isinstance(d.get(k), list):
            base[k] = d[k]
    base["seq"] = jint_or(d, "seq", 1) or 1
    base["offset"] = jint_or(d, "offset", 0)
    return base


class Bot:
    def __init__(self):
        env = read_env("bot.env")
        token = env.get("BOT_TOKEN") or os.environ.get("BOT_TOKEN") or ""
        if not token:
            sys.stderr.write("BOT_TOKEN missing in bot.env\n")
            sys.exit(1)
        self.token = token
        self.api = (env.get("API_BASE") or os.environ.get("API_BASE") or "https://api.telegram.org").rstrip("/")

        admin = 0
        try:
            admin = int(env.get("ADMIN_ID", "").strip() or "0")
        except Exception:
            admin = 0

        self.data_path = "vpnbot_data.json"
        data = None
        try:
            with open(self.data_path, "r", encoding="utf-8") as f:
                data = json.load(f)
        except Exception:
            data = None
        self.data = normalize_data(data, admin)

        if admin == 0:
            admin = jint(self.data["settings"], "admin")
        self.admin = admin
        self.data["settings"]["admin"] = admin

        insecure = env.get("PANEL_INSECURE", "1").strip() != "0"
        self.http = Http(timeout=20, insecure=False)
        self.poll_http = Http(timeout=70, insecure=False)
        self.panel_http = Http(timeout=20, insecure=insecure)

        self.pending = {}   # uid -> (kind, [args])
        self.health = {}    # server_id -> (alive, ms, ts)

    # ---------- storage ----------

    def save(self):
        try:
            txt = json.dumps(self.data, ensure_ascii=False, indent=2)
        except Exception:
            txt = "{}"
        tmp = self.data_path + ".tmp"
        try:
            with open(tmp, "w", encoding="utf-8") as f:
                f.write(txt)
            os.replace(tmp, self.data_path)
        except OSError:
            pass

    # ---------- telegram ----------

    def tg(self, method, body):
        url = f"{self.api}/bot{self.token}/{method}"
        try:
            st, hd, raw = self.http.request(
                "POST", url, {"Content-Type": "application/json"},
                json.dumps(body, ensure_ascii=False).encode("utf-8"), timeout=20,
            )
            try:
                v = json.loads(raw.decode("utf-8", "replace"))
            except Exception:
                v = {"ok": False, "raw": raw.decode("utf-8", "replace")[:500]}
            return v if isinstance(v, dict) else {"ok": False}
        except Exception as e:
            return {"ok": False, "err": str(e)}

    def send(self, chat, text, kb=None):
        body = {
            "chat_id": chat,
            "text": text,
            "parse_mode": "HTML",
            "disable_web_page_preview": True,
        }
        if kb:
            body["reply_markup"] = kb
        r = self.tg("sendMessage", body)
        res = r.get("result") if isinstance(r, dict) else None
        mid = res.get("message_id") if isinstance(res, dict) else 0
        return mid if isinstance(mid, int) else 0

    def edit(self, chat, msg, text, kb=None):
        body = {
            "chat_id": chat,
            "message_id": msg,
            "text": text,
            "parse_mode": "HTML",
            "disable_web_page_preview": True,
        }
        if kb:
            body["reply_markup"] = kb
        self.tg("editMessageText", body)

    def answer(self, cid, text):
        body = {"callback_query_id": cid}
        if text:
            body["text"] = text
        self.tg("answerCallbackQuery", body)

    # ---------- servers & health ----------

    def servers(self):
        v = self.data.get("servers")
        return v if isinstance(v, list) else []

    def server_by_id(self, sid):
        for s in self.servers():
            if isinstance(s, dict) and jstr(s, "id") == sid:
                return s
        return None

    def is_alive(self, srv):
        sid = jstr(srv, "id")
        h = self.health.get(sid)
        return bool(h and h[0])

    def maybe_health(self):
        now = now_secs()
        checked = 0
        for s in list(self.servers()):
            if not isinstance(s, dict):
                continue
            sid = jstr(s, "id")
            h = self.health.get(sid)
            if h and now - h[2] < 60:
                continue
            if checked >= 4:
                break
            checked += 1
            ms = tcp_check(jstr(s, "host"), jint(s, "port"), 1800)
            if ms is not None:
                self.health[sid] = (True, ms, now)
            else:
                self.health[sid] = (False, 0, now)

    def check_server_now(self, sid):
        s = self.server_by_id(sid)
        if not s:
            return None
        ms = tcp_check(jstr(s, "host"), jint(s, "port"), 2500)
        now = now_secs()
        if ms is not None:
            self.health[sid] = (True, ms, now)
        else:
            self.health[sid] = (False, 0, now)
        return ms

    # ---------- run ----------

    def run(self):
        self.tg("setMyCommands", {"commands": [
            {"command": "start", "description": "القائمة الرئيسية"},
            {"command": "my", "description": "حساباتي"},
            {"command": "admin", "description": "لوحة التحكم"},
        ]})
        self.tg("setMyDescription", {"description": "بوت VPN — اختار الدولة والبروتوكول وهات بيانات الاتصال على طول."})

        offset = jint(self.data, "offset")
        while True:
            try:
                self.maybe_health()
            except Exception:
                pass

            url = f"{self.api}/bot{self.token}/getUpdates"
            body = {"offset": offset, "timeout": 40, "allowed_updates": ["message", "callback_query"]}
            try:
                st, hd, raw = self.poll_http.request(
                    "POST", url, {"Content-Type": "application/json"},
                    json.dumps(body).encode("utf-8"), timeout=70,
                )
                v = json.loads(raw.decode("utf-8", "replace"))
            except Exception:
                time.sleep(2)
                continue

            if not isinstance(v, dict):
                time.sleep(2)
                continue

            if jbool(v, "ok"):
                arr = v.get("result")
                if isinstance(arr, list):
                    for u in arr:
                        offset = jint(u, "update_id") + 1
                        try:
                            self.handle(u)
                        except Exception as e:
                            sys.stderr.write(f"handle error: {e}\n")
                    if arr:
                        self.data["offset"] = offset
                        self.save()
            else:
                time.sleep(3)

    # ---------- dispatch ----------

    def handle(self, u):
        if not isinstance(u, dict):
            return
        m = u.get("message")
        if isinstance(m, dict):
            chat = jint(m.get("chat") or {}, "id")
            uid = jint(m.get("from") or {}, "id") or chat
            t = m.get("text")
            if isinstance(t, str):
                self.on_text(chat, uid, t)
        elif isinstance(u.get("callback_query"), dict):
            cq = u["callback_query"]
            cid = jstr(cq, "id")
            uid = jint(cq.get("from") or {}, "id")
            msg = jint(cq.get("message") or {}, "message_id")
            chat = jint((cq.get("message") or {}).get("chat") or {}, "id") or uid
            self.on_cb(chat, msg, uid, cid, jstr(cq, "data"))

    def on_text(self, chat, uid, text):
        t = text.strip()
        if t.startswith("/"):
            raw = (t.split() or [""])[0]
            cmd = raw.split("@")[0]
            if cmd == "/start":
                self.pending.pop(uid, None)
                self.show_main(chat, None)
            elif cmd == "/my":
                self.show_accounts(chat, None, uid)
            elif cmd == "/admin":
                if self.admin == 0:
                    self.admin = uid
                    self.data["settings"]["admin"] = uid
                    self.save()
                    self.admin_menu(chat, None)
                elif self.is_admin(uid):
                    self.admin_menu(chat, None)
                else:
                    self.send(chat, "الأمر ده للمشرف بس.", None)
            elif cmd == "/help":
                s = "<b>طريقة الاستخدام</b>\n\n1) اضغط «اختر الدولة»\n2) اختار البروتوكول\n3) اختار المدة\n\nهيوصلك اسم المستخدم وكلمة المرور ورابط الاتصال جاهزين."
                self.send(chat, s, inline_kb([[btn("القائمة الرئيسية", "m")]]))
            return

        p = self.pending.pop(uid, None)
        if p is not None:
            kind, args = p
            self.handle_pending(chat, uid, kind, args, t)
            return

        self.send(chat, "اختار من القائمة تحت 👇", inline_kb([[btn("القائمة الرئيسية", "m")]]))

    def handle_pending(self, chat, uid, kind, args, text):
        if kind == "panel_base":
            base = text.strip().rstrip("/")
            if not base.startswith("http"):
                self.send(chat, "الرابط لازم يبدأ بـ http أو https. ابعت تاني.", None)
                self.pending[uid] = ("panel_base", list(args))
                return
            self.pending[uid] = ("panel_user", [args[0], base])
            self.send(chat, "تمام. ابعت اسم مستخدم اللوحة.", None)
            return

        if kind == "panel_user":
            user = text.strip()
            a = list(args)
            a.append(user)
            self.pending[uid] = ("panel_pass", a)
            self.send(chat, "ابعت كلمة مرور اللوحة.", None)
            return

        if kind == "panel_pass":
            pw = text.strip()
            k = args[0]
            base = args[1]
            user = args[2] if len(args) > 2 else ""
            panel = self.data["settings"]["panel"]
            panel["kind"] = k
            panel["base"] = base
            panel["user"] = user
            panel["pass"] = pw
            self.save()

            if self.panel_login() is not None:
                n = self.import_inbounds()
                self.send(
                    chat,
                    f"<b>تم الاتصال باللوحة</b>\nاتضافت السيرفرات: {n}",
                    inline_kb([[btn("السيرفرات", "as:0"), btn("لوحة التحكم", "adm")]]),
                )
            else:
                self.send(
                    chat,
                    "فشل الاتصال باللوحة. راجع الرابط واسم المستخدم وكلمة المرور وجرب تاني.",
                    inline_kb([[btn("إعداد اللوحة", "ap")]]),
                )
            return

        if kind == "speed":
            try:
                v = int(text.strip())
            except Exception:
                v = 0
            if v <= 0 or v > 10000:
                self.pending[uid] = ("speed", [])
                self.send(chat, "ابعت رقم صحيح (مثال: 20)", None)
                return
            self.data["settings"]["speed_mbps"] = v
            self.save()
            self.send(
                chat,
                f"<b>تم ضبط السرعة</b>\n{v} ميجا",
                inline_kb([[btn("لوحة التحكم", "adm")]]),
            )
            return

        if kind == "pool_links":
            added = 0
            existing = [jstr(s, "link") for s in self.servers() if jstr(s, "link")]
            for line in text.splitlines():
                line = line.strip()
                if not line or "://" not in line:
                    continue
                if line in existing:
                    continue
                pre = line.split("://", 1)[0].lower()
                proto = {
                    "vless": "vless",
                    "vmess": "vmess",
                    "trojan": "trojan",
                    "ss": "shadowsocks",
                    "wireguard": "wireguard",
                    "wg": "wireguard",
                    "hysteria2": "hysteria2",
                    "hy2": "hysteria2",
                }.get(pre)
                if not proto:
                    continue
                host, port = parse_host_port(line)
                if not host:
                    continue
                cc = link_cc(line)
                sid = self.next_id("s")
                srv = {
                    "id": sid,
                    "cc": cc,
                    "remark": f"{country_name(cc)} {proto}",
                    "host": host,
                    "port": port,
                    "proto": proto,
                    "mode": "pool",
                    "link": line,
                    "stream": "{}",
                    "enabled": True,
                }
                if not isinstance(self.data.get("servers"), list):
                    self.data["servers"] = []
                self.data["servers"].append(srv)
                existing.append(line)
                added += 1
            self.save()
            self.send(
                chat,
                f"<b>اتضاف سيرفرات</b>\n{added}",
                inline_kb([[btn("السيرفرات", "as:0"), btn("لوحة التحكم", "adm")]]),
            )
            return

    # ---------- callbacks ----------

    def on_cb(self, chat, msg, uid, cid, data):
        parts = data.split(":")
        head = parts[0] if parts else ""

        def arg(i, default=""):
            return parts[i] if len(parts) > i else default

        def iarg(i, default=0):
            try:
                return int(parts[i])
            except Exception:
                return default

        if head == "m":
            self.answer(cid, "")
            self.show_main(chat, msg)
        elif head == "c":
            page = iarg(1, 0)
            self.answer(cid, "")
            self.show_countries(chat, msg, page)
        elif head == "cc":
            cc = arg(1)
            self.answer(cid, "")
            self.show_protocols(chat, msg, cc)
        elif head == "p":
            cc = arg(1)
            proto = arg(2)
            self.answer(cid, "")
            self.show_plans(chat, msg, cc, proto)
        elif head == "d":
            cc = arg(1)
            proto = arg(2)
            days = iarg(3, 0)
            self.answer(cid, "جاري التجهيز…")
            self.create_account(chat, msg, uid, cc, proto, days)
        elif head == "a":
            self.answer(cid, "")
            self.show_accounts(chat, msg, uid)
        elif head == "av":
            aid = arg(1)
            self.answer(cid, "")
            self.show_account(chat, msg, uid, aid)
        elif head == "ad":
            aid = arg(1)
            self.answer(cid, "تم الحذف")
            self.delete_account(chat, msg, uid, aid)
        elif head == "ar":
            aid = arg(1)
            self.answer(cid, "")
            self.show_renew(chat, msg, uid, aid)
        elif head == "rn":
            aid = arg(1)
            days = iarg(2, 0)
            self.answer(cid, "جاري التجديد…")
            self.renew_account(chat, msg, uid, aid, days)
        elif head == "ax":
            aid = arg(1)
            self.answer(cid, "")
            self.check_account(chat, msg, uid, aid)
        elif head == "s":
            self.answer(cid, "")
            self.show_status(chat, msg)
        elif head == "adm":
            if self.is_admin(uid):
                self.answer(cid, "")
                self.admin_menu(chat, msg)
            else:
                self.answer(cid, "مش متاح")
        elif head == "ap":
            if self.is_admin(uid):
                self.answer(cid, "")
                self.admin_panel(chat, msg)
            else:
                self.answer(cid, "مش متاح")
        elif head == "apk":
            if self.is_admin(uid):
                kind = arg(1, "3xui")
                self.answer(cid, "")
                self.pending[uid] = ("panel_base", [kind])
                self.send(chat, "ابعت رابط اللوحة (مثال: <code>https://1.2.3.4:2053</code>)", None)
            else:
                self.answer(cid, "مش متاح")
        elif head == "as":
            if self.is_admin(uid):
                page = iarg(1, 0)
                self.answer(cid, "")
                self.admin_servers(chat, msg, page)
            else:
                self.answer(cid, "مش متاح")
        elif head == "asv":
            if self.is_admin(uid):
                sid = arg(1)
                self.answer(cid, "")
                self.admin_server_view(chat, msg, sid)
            else:
                self.answer(cid, "مش متاح")
        elif head == "asc":
            if self.is_admin(uid):
                sid = arg(1)
                page = iarg(2, 0)
                self.answer(cid, "")
                self.admin_pick_country(chat, msg, sid, page)
            else:
                self.answer(cid, "مش متاح")
        elif head == "aset":
            if self.is_admin(uid):
                sid = arg(1)
                cc = arg(2, "??")
                self.answer(cid, "تم")
                for s in self.servers():
                    if isinstance(s, dict) and jstr(s, "id") == sid:
                        s["cc"] = cc
                self.save()
                self.admin_server_view(chat, msg, sid)
            else:
                self.answer(cid, "مش متاح")
        elif head == "adel":
            if self.is_admin(uid):
                sid = arg(1)
                self.answer(cid, "تم الحذف")
                self.data["servers"] = [s for s in self.servers() if jstr(s, "id") != sid]
                self.save()
                self.admin_servers(chat, msg, 0)
            else:
                self.answer(cid, "مش متاح")
        elif head == "aimp":
            if self.is_admin(uid):
                self.answer(cid, "جاري الاستيراد…")
                n = self.import_inbounds()
                self.send(chat, f"<b>تم الاستيراد</b>\nالسيرفرات: {n}", inline_kb([[btn("السيرفرات", "as:0")]]))
            else:
                self.answer(cid, "مش متاح")
        elif head == "apool":
            if self.is_admin(uid):
                self.answer(cid, "")
                self.pending[uid] = ("pool_links", [])
                self.send(chat, "الصق روابط السيرفرات (كل رابط في سطر): vless:// / vmess:// / trojan:// / ss://", None)
            else:
                self.answer(cid, "مش متاح")
        elif head == "aspd":
            if self.is_admin(uid):
                self.answer(cid, "")
                self.pending[uid] = ("speed", [])
                self.send(chat, "ابعت سرعة الاتصال بالميجا (مثال: 20)", None)
            else:
                self.answer(cid, "مش متاح")
        else:
            self.answer(cid, "")

    def is_admin(self, uid):
        return self.admin != 0 and uid == self.admin

    def next_id(self, prefix):
        seq = jint_or(self.data, "seq", 1)
        self.data["seq"] = seq + 1
        return f"{prefix}{seq}"

    # ---------- UI: main ----------

    def show_main(self, chat, msg):
        text = "<b>بوت VPN</b>\nاختار الدولة، بعدها البروتوكول، وهات بيانات اتصالك على طول."
        kb = inline_kb([
            [btn("اختر الدولة", "c:0")],
            [btn("حسابي", "a"), btn("حالة السيرفرات", "s")],
        ])
        if msg is not None:
            self.edit(chat, msg, text, kb)
        else:
            self.send(chat, text, kb)

    def country_list(self):
        v = []
        for s in self.servers():
            if not isinstance(s, dict) or not jbool(s, "enabled"):
                continue
            cc = jstr(s, "cc")
            if cc not in v:
                v.append(cc)
        v.sort()
        return v

    def show_countries(self, chat, msg, page):
        ccs = self.country_list()
        if not ccs:
            self.edit(
                chat, msg,
                "<b>مفيش سيرفرات متاحة دلوقتي</b>\nالمشرف لازم يضيف سيرفرات الأول.",
                inline_kb([[btn("القائمة الرئيسية", "m")]]),
            )
            return
        per = 8
        total = (len(ccs) + per - 1) // per
        if page > total - 1:
            page = max(total - 1, 0)
        if page < 0:
            page = 0
        start = page * per
        end = min(start + per, len(ccs))

        rows = []
        i = start
        while i < end:
            if i + 1 < end:
                a = f"{flag(ccs[i])} {country_name(ccs[i])}"
                b = f"{flag(ccs[i + 1])} {country_name(ccs[i + 1])}"
                rows.append([btn(a, f"cc:{ccs[i]}"), btn(b, f"cc:{ccs[i + 1]}")])
                i += 2
            else:
                a = f"{flag(ccs[i])} {country_name(ccs[i])}"
                rows.append([btn(a, f"cc:{ccs[i]}")])
                i += 1
        nav = []
        if page > 0:
            nav.append(btn("‹ السابق", f"c:{page - 1}"))
        if page + 1 < total:
            nav.append(btn("التالي ›", f"c:{page + 1}"))
        if nav:
            rows.append(nav)
        rows.append([btn("القائمة الرئيسية", "m")])

        self.edit(chat, msg, "<b>اختار الدولة</b>", inline_kb(rows))

    def protos_for(self, cc):
        v = []
        for s in self.servers():
            if not isinstance(s, dict):
                continue
            if jstr(s, "cc") != cc or not jbool(s, "enabled"):
                continue
            p = jstr(s, "proto")
            if p not in v:
                v.append(p)
        return v

    def show_protocols(self, chat, msg, cc):
        protos = self.protos_for(cc)
        if not protos:
            self.edit(chat, msg, "مفيش بروتوكولات متاحة للدولة دي.", inline_kb([[btn("‹ رجوع", "c:0")]]))
            return
        rows = []
        i = 0
        while i < len(protos):
            if i + 1 < len(protos):
                rows.append([
                    btn(proto_label(protos[i]), f"p:{cc}:{protos[i]}"),
                    btn(proto_label(protos[i + 1]), f"p:{cc}:{protos[i + 1]}"),
                ])
                i += 2
            else:
                rows.append([btn(proto_label(protos[i]), f"p:{cc}:{protos[i]}")])
                i += 1
        rows.append([btn("‹ رجوع", "c:0")])
        text = f"<b>{flag(cc)} {esc(country_name(cc))}</b>\nاختار البروتوكول:"
        self.edit(chat, msg, text, inline_kb(rows))

    def plans_list(self):
        plans = self.data["settings"].get("plans")
        if isinstance(plans, list) and plans:
            return plans
        return [1, 7, 30]

    def show_plans(self, chat, msg, cc, proto):
        rows = []
        row = []
        for p in self.plans_list():
            d = p if isinstance(p, int) and not isinstance(p, bool) else 0
            if d <= 0:
                continue
            row.append(btn(plan_label(d), f"d:{cc}:{proto}:{d}"))
            if len(row) == 3:
                rows.append(list(row))
                row = []
        if row:
            rows.append(row)
        rows.append([btn("‹ رجوع", f"cc:{cc}")])
        text = (
            f"<b>{flag(cc)} {esc(country_name(cc))}</b>\n"
            f"البروتوكول: {esc(proto_label(proto))}\n"
            "اختار المدة:"
        )
        self.edit(chat, msg, text, inline_kb(rows))

    def pick_server(self, cc, proto):
        cands = [
            s for s in self.servers()
            if isinstance(s, dict)
            and jstr(s, "cc") == cc
            and jstr(s, "proto") == proto
            and jbool(s, "enabled")
        ]
        tried = 0
        for s in cands:
            sid = jstr(s, "id")
            if not self.is_alive(s):
                if tried >= 3:
                    break
                tried += 1
                if self.check_server_now(sid) is None:
                    continue
            return s
        return None

    def create_account(self, chat, msg, uid, cc, proto, days):
        days = max(1, min(365, days))
        now = now_secs()
        for a in self.user_accounts(uid):
            if (
                jstr(a, "cc") == cc
                and jstr(a, "proto") == proto
                and now - jint(a, "created") < 8
            ):
                return

        srv = self.pick_server(cc, proto)
        if not srv:
            self.edit(
                chat, msg,
                "<b>مفيش سيرفر شغال في الدولة دي دلوقتي</b>\nجرّب دولة أو بروتوكول تاني.",
                inline_kb([[btn("‹ رجوع", "c:0")]]),
            )
            return

        sid = jstr(srv, "id")
        mode = jstr(srv, "mode")
        username = f"u{uid}_{rand_hex(2)}"
        password = rand_pass(12)
        uuid_ = uuid_v4()
        expires = now_secs() + days * 86400
        speed = jint_or(self.data["settings"], "speed_mbps", 20)

        cred_pass = password
        if mode == "panel":
            ok, val = self.panel_add_client(srv, username, uuid_, password, expires)
            if not ok:
                self.edit(
                    chat, msg,
                    f"<b>تعذر إنشاء الحساب</b>\n{esc(val)}\nجرّب تاني بعد شوية.",
                    inline_kb([[btn("‹ رجوع", "c:0")]]),
                )
                return
            link = val
        else:
            link = jstr(srv, "link")
            c = link_cred(link)
            if c:
                cred_pass = c
                uuid_ = c

        if jstr(srv, "proto") in ("vless", "vmess"):
            cred_pass = uuid_

        acc_id = self.next_id("a")
        acc = {
            "id": acc_id,
            "uid": uid,
            "server": sid,
            "cc": cc,
            "proto": proto,
            "username": username,
            "password": cred_pass,
            "uuid": uuid_,
            "link": link,
            "created": now_secs(),
            "expires": expires,
            "speed": speed,
        }
        if not isinstance(self.data.get("accounts"), list):
            self.data["accounts"] = []
        self.data["accounts"].append(acc)
        self.save()

        ms = self.check_server_now(sid)
        st = f"شغال · {ms}ms" if ms is not None else "مغلق"
        text = (
            "<b>حسابك جاهز</b>\n\n"
            f"الدولة: {flag(cc)} {esc(country_name(cc))}\n"
            f"البروتوكول: {esc(proto_label(proto))}\n"
            f"السيرفر: <code>{esc(jstr(srv, 'host'))}:{jint(srv, 'port')}</code> · {st}\n\n"
            f"<b>Username</b>\n<code>{esc(username)}</code>\n"
            f"<b>Password</b>\n<code>{esc(cred_pass)}</code>\n\n"
            f"ينتهي: {fmt_date(expires)}\n"
            f"السرعة: {speed} ميجا\n\n"
            f"<b>رابط الاتصال</b>\n<code>{esc(link)}</code>"
        )
        kb = inline_kb([[btn("حسابي", "a"), btn("القائمة الرئيسية", "m")]])
        self.edit(chat, msg, text, kb)

    # ---------- accounts ----------

    def user_accounts(self, uid):
        v = self.data.get("accounts")
        if not isinstance(v, list):
            return []
        return [a for a in v if isinstance(a, dict) and jint(a, "uid") == uid]

    def show_accounts(self, chat, msg, uid):
        accs = self.user_accounts(uid)
        if not accs:
            text = "<b>حساباتك</b>\n\nمفيش حسابات لسه. اضغط «اختر الدولة» وهات حسابك."
        else:
            s = "<b>حساباتك</b>\n"
            for a in accs:
                left = jint(a, "expires") - now_secs()
                state = "منتهي" if left <= 0 else "شغال"
                s += (
                    f"\n{flag(jstr(a, 'cc'))} {esc(country_name(jstr(a, 'cc')))} · "
                    f"{esc(proto_label(jstr(a, 'proto')))} · {state} · ينتهي {fmt_date(jint(a, 'expires'))}"
                )
            text = s

        rows = []
        for a in accs:
            aid = jstr(a, "id")
            rows.append([
                btn("عرض", f"av:{aid}"),
                btn("تجديد", f"ar:{aid}"),
                btn("حذف", f"ad:{aid}"),
            ])
        rows.append([btn("اختر الدولة", "c:0"), btn("القائمة الرئيسية", "m")])

        kb = inline_kb(rows)
        if msg is not None:
            self.edit(chat, msg, text, kb)
        else:
            self.send(chat, text, kb)

    def account_by_id(self, aid):
        v = self.data.get("accounts")
        if not isinstance(v, list):
            return None
        for a in v:
            if isinstance(a, dict) and jstr(a, "id") == aid:
                return a
        return None

    def account_text(self, a, st):
        return (
            "<b>حسابك</b>\n\n"
            f"الدولة: {flag(jstr(a, 'cc'))} {esc(country_name(jstr(a, 'cc')))}\n"
            f"البروتوكول: {esc(proto_label(jstr(a, 'proto')))}\n"
            f"الحالة: {st}\n"
            f"ينتهي: {fmt_date(jint(a, 'expires'))}\n"
            f"السرعة: {jint(a, 'speed')} ميجا\n\n"
            f"<b>Username</b>\n<code>{esc(jstr(a, 'username'))}</code>\n"
            f"<b>Password</b>\n<code>{esc(jstr(a, 'password'))}</code>\n\n"
            f"<b>رابط الاتصال</b>\n<code>{esc(jstr(a, 'link'))}</code>"
        )

    def account_kb(self, aid):
        return inline_kb([
            [btn("تجديد", f"ar:{aid}"), btn("حذف", f"ad:{aid}")],
            [btn("فحص الاتصال", f"ax:{aid}"), btn("حسابي", "a")],
        ])

    def show_account(self, chat, msg, uid, aid):
        a = self.account_by_id(aid)
        if not a or jint(a, "uid") != uid:
            self.edit(chat, msg, "الحساب مش موجود.", inline_kb([[btn("حسابي", "a")]]))
            return
        ms = self.check_server_now(jstr(a, "server"))
        st = f"شغال · {ms}ms" if ms is not None else "مغلق"
        self.edit(chat, msg, self.account_text(a, st), self.account_kb(aid))

    def delete_account(self, chat, msg, uid, aid):
        a = self.account_by_id(aid)
        if not a or jint(a, "uid") != uid:
            return
        s = self.server_by_id(jstr(a, "server"))
        if s and jstr(s, "mode") == "panel":
            self.panel_del_client(s, jstr(a, "username"), jstr(a, "uuid"), jstr(a, "password"))
        self.data["accounts"] = [
            x for x in (self.data.get("accounts") or []) if jstr(x, "id") != aid
        ]
        self.save()
        self.show_accounts(chat, msg, uid)

    def show_renew(self, chat, msg, uid, aid):
        a = self.account_by_id(aid)
        if not a or jint(a, "uid") != uid:
            return
        rows = []
        row = []
        for p in self.plans_list():
            d = p if isinstance(p, int) and not isinstance(p, bool) else 0
            if d <= 0:
                continue
            row.append(btn(plan_label(d), f"rn:{aid}:{d}"))
            if len(row) == 3:
                rows.append(list(row))
                row = []
        if row:
            rows.append(row)
        rows.append([btn("‹ رجوع", f"av:{aid}")])
        text = (
            "<b>تجديد الحساب</b>\n"
            f"{flag(jstr(a, 'cc'))} {esc(country_name(jstr(a, 'cc')))} · {esc(proto_label(jstr(a, 'proto')))}\n"
            "اختار المدة:"
        )
        self.edit(chat, msg, text, inline_kb(rows))

    def renew_account(self, chat, msg, uid, aid, days):
        days = max(1, min(365, days))
        expires = 0
        acc = None
        accts = self.data.get("accounts")
        if isinstance(accts, list):
            for a in accts:
                if isinstance(a, dict) and jstr(a, "id") == aid and jint(a, "uid") == uid:
                    base = max(jint(a, "expires"), now_secs())
                    expires = base + days * 86400
                    a["expires"] = expires
                    acc = a
        if expires == 0:
            return
        if acc is not None:
            srv = self.server_by_id(jstr(acc, "server"))
            if srv and jstr(srv, "mode") == "panel":
                self.panel_set_expiry(
                    srv, jstr(acc, "username"), jstr(acc, "uuid"),
                    jstr(acc, "password"), expires,
                )
        self.save()
        self.show_account(chat, msg, uid, aid)

    def check_account(self, chat, msg, uid, aid):
        a = self.account_by_id(aid)
        if not a or jint(a, "uid") != uid:
            return
        ms = self.check_server_now(jstr(a, "server"))
        st = f"شغال · {ms}ms" if ms is not None else "مغلق"
        self.edit(chat, msg, self.account_text(a, st), self.account_kb(aid))

    def show_status(self, chat, msg):
        self.maybe_health()
        servers = self.servers()
        s = "<b>حالة السيرفرات</b>\n"
        if not servers:
            s += "\nمفيش سيرفرات متاحة."
        now = now_secs()
        for srv in servers:
            if not isinstance(srv, dict):
                continue
            sid = jstr(srv, "id")
            h = self.health.get(sid)
            if h and h[0]:
                st = f"شغال · {h[1]}ms"
            elif h and not h[0] and now - h[2] < 600:
                st = "مغلق"
            else:
                st = "—"
            s += (
                f"\n{flag(jstr(srv, 'cc'))} {esc(country_name(jstr(srv, 'cc')))} · "
                f"{esc(proto_label(jstr(srv, 'proto')))} · {st}"
            )
        self.edit(chat, msg, s, inline_kb([[btn("تحديث", "s"), btn("القائمة الرئيسية", "m")]]))

    # ---------- admin ----------

    def admin_menu(self, chat, msg):
        p = self.data["settings"]["panel"]
        kind = jstr(p, "kind")
        kind_label = kind if kind else "غير مربوطة"
        text = (
            "<b>لوحة التحكم</b>\n\n"
            f"اللوحة: {esc(kind_label)}\n"
            f"السرعة الافتراضية: {jint_or(self.data['settings'], 'speed_mbps', 20)} ميجا"
        )
        kb = inline_kb([
            [btn("اللوحة", "ap"), btn("السيرفرات", "as:0")],
            [btn("السرعة", "aspd")],
            [btn("القائمة الرئيسية", "m")],
        ])
        if msg is not None:
            self.edit(chat, msg, text, kb)
        else:
            self.send(chat, text, kb)

    def admin_panel(self, chat, msg):
        text = "<b>ربط اللوحة</b>\n\nاختار نوع اللوحة:"
        kb = inline_kb([
            [btn("3x-ui", "apk:3xui"), btn("Marzban", "apk:marzban")],
            [btn("إضافة سيرفرات جاهزة", "apool")],
            [btn("‹ رجوع", "adm")],
        ])
        self.edit(chat, msg, text, kb)

    def admin_servers(self, chat, msg, page):
        servers = self.servers()
        if not servers:
            self.edit(
                chat, msg,
                "<b>السيرفرات</b>\n\nمفيش سيرفرات. اربط اللوحة أو أضف روابط جاهزة.",
                inline_kb([[btn("اللوحة", "ap")], [btn("‹ رجوع", "adm")]]),
            )
            return
        per = 6
        total = (len(servers) + per - 1) // per
        if page > total - 1:
            page = max(total - 1, 0)
        if page < 0:
            page = 0
        start = page * per
        end = min(start + per, len(servers))

        rows = []
        for i in range(start, end):
            s = servers[i]
            label = f"{flag(jstr(s, 'cc'))} {country_name(jstr(s, 'cc'))} · {proto_label(jstr(s, 'proto'))}"
            rows.append([btn(label, f"asv:{jstr(s, 'id')}")])
        nav = []
        if page > 0:
            nav.append(btn("‹ السابق", f"as:{page - 1}"))
        if page + 1 < total:
            nav.append(btn("التالي ›", f"as:{page + 1}"))
        if nav:
            rows.append(nav)
        rows.append([btn("‹ رجوع", "adm")])
        self.edit(chat, msg, "<b>السيرفرات</b>", inline_kb(rows))

    def admin_server_view(self, chat, msg, sid):
        s = self.server_by_id(sid)
        if not s:
            self.admin_servers(chat, msg, 0)
            return
        ms = self.check_server_now(sid)
        st = f"شغال · {ms}ms" if ms is not None else "مغلق"
        text = (
            "<b>سيرفر</b>\n\n"
            f"الاسم: {esc(jstr(s, 'remark'))}\n"
            f"الدولة: {flag(jstr(s, 'cc'))} {esc(country_name(jstr(s, 'cc')))}\n"
            f"البروتوكول: {esc(proto_label(jstr(s, 'proto')))}\n"
            f"العنوان: <code>{esc(jstr(s, 'host'))}:{jint(s, 'port')}</code>\n"
            f"الحالة: {st}\n"
            f"الوضع: {esc(jstr(s, 'mode'))}"
        )
        kb = inline_kb([
            [btn("تغيير الدولة", f"asc:{sid}:0")],
            [btn("حذف", f"adel:{sid}"), btn("‹ رجوع", "as:0")],
        ])
        self.edit(chat, msg, text, kb)

    def admin_pick_country(self, chat, msg, sid, page):
        per = 10
        total = (len(COUNTRIES) + per - 1) // per
        if page > total - 1:
            page = max(total - 1, 0)
        if page < 0:
            page = 0
        start = page * per
        end = min(start + per, len(COUNTRIES))

        rows = []
        i = start
        while i < end:
            c1, n1 = COUNTRIES[i]
            if i + 1 < end:
                c2, n2 = COUNTRIES[i + 1]
                rows.append([
                    btn(f"{flag(c1)} {n1}", f"aset:{sid}:{c1}"),
                    btn(f"{flag(c2)} {n2}", f"aset:{sid}:{c2}"),
                ])
                i += 2
            else:
                rows.append([btn(f"{flag(c1)} {n1}", f"aset:{sid}:{c1}")])
                i += 1
        nav = []
        if page > 0:
            nav.append(btn("‹ السابق", f"asc:{sid}:{page - 1}"))
        if page + 1 < total:
            nav.append(btn("التالي ›", f"asc:{sid}:{page + 1}"))
        if nav:
            rows.append(nav)
        rows.append([btn("‹ رجوع", f"asv:{sid}")])
        self.edit(chat, msg, "<b>اختار الدولة</b>", inline_kb(rows))

    # ---------- panel: 3x-ui / marzban ----------

    def panel_login(self):
        p = self.data["settings"]["panel"]
        kind = jstr(p, "kind")
        base = jstr(p, "base").rstrip("/")
        if kind == "3xui":
            body = json.dumps({"username": jstr(p, "user"), "password": jstr(p, "pass")}).encode("utf-8")
            try:
                st, hd, raw = self.panel_http.request(
                    "POST", base + "/login", {"Content-Type": "application/json"}, body
                )
            except Exception:
                return None
            parts = []
            try:
                cookies = hd.get_all("Set-Cookie") or []
            except Exception:
                cookies = []
            for c in cookies:
                c = c.split(";")[0].strip()
                if c:
                    parts.append(c)
            cookie = "; ".join(parts) if parts else None
            try:
                v = json.loads(raw.decode("utf-8", "replace"))
            except Exception:
                return None
            if isinstance(v, dict) and jbool(v, "success"):
                return cookie
            return None

        if kind == "marzban":
            body = f"username={urlenc(jstr(p, 'user'))}&password={urlenc(jstr(p, 'pass'))}".encode("utf-8")
            try:
                st, hd, raw = self.panel_http.request(
                    "POST", base + "/api/admin/token",
                    {"Content-Type": "application/x-www-form-urlencoded"}, body,
                )
                v = json.loads(raw.decode("utf-8", "replace"))
            except Exception:
                return None
            tok = v.get("access_token") if isinstance(v, dict) else None
            return tok if isinstance(tok, str) else None

        return None

    def import_inbounds(self):
        p = self.data["settings"]["panel"]
        kind = jstr(p, "kind")
        base = jstr(p, "base").rstrip("/")
        token = self.panel_login()
        if token is None:
            return 0
        added = 0
        host = host_from_url(base)

        if kind == "3xui":
            try:
                st, hd, raw = self.panel_http.request(
                    "GET", base + "/panel/api/inbounds/list", {"Cookie": token}, None
                )
                v = json.loads(raw.decode("utf-8", "replace"))
            except Exception:
                v = None
            if isinstance(v, dict) and jbool(v, "success"):
                arr = v.get("obj")
                if isinstance(arr, list):
                    for ib in arr:
                        if not isinstance(ib, dict):
                            continue
                        if ib.get("enable") is False:
                            continue
                        proto = jstr(ib, "protocol")
                        if proto not in ("vless", "vmess", "trojan", "shadowsocks"):
                            continue
                        inbound_id = jint(ib, "id")
                        port = jint(ib, "port")
                        exists = False
                        for s in self.servers():
                            if (
                                isinstance(s, dict)
                                and jstr(s, "mode") == "panel"
                                and jint(s, "inbound") == inbound_id
                                and jstr(s, "host") == host
                                and jint(s, "port") == port
                            ):
                                exists = True
                                break
                        if exists:
                            continue
                        remark = jstr(ib, "remark")
                        cc = guess_cc(remark)
                        sid = self.next_id("s")
                        srv = {
                            "id": sid,
                            "cc": cc,
                            "remark": remark,
                            "host": host,
                            "port": port,
                            "proto": proto,
                            "mode": "panel",
                            "inbound": inbound_id,
                            "stream": jstr(ib, "streamSettings"),
                            "settings": jstr(ib, "settings"),
                            "enabled": True,
                        }
                        if not isinstance(self.data.get("servers"), list):
                            self.data["servers"] = []
                        self.data["servers"].append(srv)
                        added += 1

        elif kind == "marzban":
            exists = any(
                isinstance(s, dict)
                and jstr(s, "mode") == "panel"
                and jstr(s, "remark") == "Marzban"
                and jstr(s, "host") == host
                for s in self.servers()
            )
            if not exists:
                sid = self.next_id("s")
                srv = {
                    "id": sid,
                    "cc": "??",
                    "remark": "Marzban",
                    "host": host,
                    "port": 443,
                    "proto": "vless",
                    "mode": "panel",
                    "inbound": 0,
                    "stream": "{}",
                    "settings": "{}",
                    "enabled": True,
                }
                if not isinstance(self.data.get("servers"), list):
                    self.data["servers"] = []
                self.data["servers"].append(srv)
                added += 1

        self.save()
        return added

    def panel_add_client(self, srv, email, uuid_, password, expires):
        """بيرجع (True, link) أو (False, رسالة الخطأ)."""
        p = self.data["settings"]["panel"]
        kind = jstr(p, "kind")
        base = jstr(p, "base").rstrip("/")
        token = self.panel_login()
        if token is None:
            return False, "فشل الدخول للوحة"
        proto = jstr(srv, "proto")

        if kind == "3xui":
            inbound = jint(srv, "inbound")
            raw_settings = jstr(srv, "settings")
            try:
                settings = json.loads(raw_settings or "{}")
            except Exception:
                settings = {}
            if not isinstance(settings, dict):
                settings = {}
            method = jstr(settings, "method") or "aes-256-gcm"
            base_client = {
                "limitIp": 0,
                "totalGB": 0,
                "expiryTime": expires * 1000,
                "enable": True,
                "tgId": "",
                "subId": rand_hex(8),
                "comment": "",
                "reset": 0,
            }
            if proto in ("vless", "vmess"):
                client = {"id": uuid_, "flow": "", "email": email, **base_client}
            elif proto == "trojan":
                client = {"password": password, "flow": "", "email": email, **base_client}
            elif proto == "shadowsocks":
                client = {"method": method, "password": password, "email": email, **base_client}
            else:
                return False, "بروتوكول غير مدعوم"

            body = json.dumps(
                {"id": inbound, "settings": json.dumps({"clients": [client]}, ensure_ascii=False, separators=(",", ":"))},
                ensure_ascii=False,
            ).encode("utf-8")
            try:
                st, hd, raw = self.panel_http.request(
                    "POST", base + "/panel/api/inbounds/addClient",
                    {"Cookie": token, "Content-Type": "application/json"}, body,
                )
            except Exception as e:
                return False, str(e)
            try:
                v = json.loads(raw.decode("utf-8", "replace"))
            except Exception:
                v = {}
            if not (isinstance(v, dict) and jbool(v, "success")):
                return False, (jstr(v, "msg") or "فشل إنشاء الحساب على اللوحة")
            return True, build_link(srv, uuid_, password, email)

        if kind == "marzban":
            body = json.dumps({
                "username": email,
                "proxies": {"vless": {}},
                "expire": expires,
                "data_limit": 0,
                "data_limit_reset_strategy": "no_reset",
                "status": "active",
            }).encode("utf-8")
            try:
                st, hd, raw = self.panel_http.request(
                    "POST", base + "/api/user",
                    {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}, body,
                )
            except Exception as e:
                return False, str(e)
            try:
                v = json.loads(raw.decode("utf-8", "replace"))
            except Exception:
                v = {}
            if isinstance(v, dict):
                links = v.get("links")
                if isinstance(links, list) and links and isinstance(links[0], str):
                    return True, links[0]
                if jstr(v, "detail"):
                    return False, jstr(v, "detail")
            return False, "فشل إنشاء الحساب على اللوحة"

        return False, "اللوحة غير مربوطة"

    def panel_set_expiry(self, srv, email, uuid_, password, expires):
        if jstr(srv, "mode") != "panel":
            return True
        p = self.data["settings"]["panel"]
        kind = jstr(p, "kind")
        base = jstr(p, "base").rstrip("/")
        token = self.panel_login()
        if token is None:
            return False

        if kind == "3xui":
            proto = jstr(srv, "proto")
            if proto in ("vless", "vmess"):
                client = {
                    "id": uuid_, "flow": "", "email": email, "limitIp": 0, "totalGB": 0,
                    "expiryTime": expires * 1000, "enable": True, "tgId": "",
                    "subId": "", "comment": "", "reset": 0,
                }
            else:
                client = {
                    "password": password, "email": email, "limitIp": 0, "totalGB": 0,
                    "expiryTime": expires * 1000, "enable": True, "tgId": "",
                    "subId": "", "comment": "", "reset": 0,
                }
            if proto == "shadowsocks":
                try:
                    settings = json.loads(jstr(srv, "settings") or "{}")
                except Exception:
                    settings = {}
                method = jstr(settings, "method") if isinstance(settings, dict) else ""
                client["method"] = method or "aes-256-gcm"
            cid = uuid_ if proto in ("vless", "vmess") else password
            body = json.dumps(
                {"id": jint(srv, "inbound"), "settings": json.dumps({"clients": [client]}, ensure_ascii=False, separators=(",", ":"))},
                ensure_ascii=False,
            ).encode("utf-8")
            url = f"{base}/panel/api/inbounds/updateClient/{urlenc(cid)}"
            try:
                st, hd, raw = self.panel_http.request(
                    "POST", url, {"Cookie": token, "Content-Type": "application/json"}, body
                )
                v = json.loads(raw.decode("utf-8", "replace"))
                return bool(isinstance(v, dict) and jbool(v, "success"))
            except Exception:
                return False

        if kind == "marzban":
            url = f"{base}/api/user/{urlenc(email)}"
            body = json.dumps({"expire": expires, "status": "active"}).encode("utf-8")
            try:
                st, hd, raw = self.panel_http.request(
                    "PUT", url, {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}, body
                )
                return st < 400
            except Exception:
                return False

        return False

    def panel_del_client(self, srv, email, uuid_, password):
        p = self.data["settings"]["panel"]
        kind = jstr(p, "kind")
        base = jstr(p, "base").rstrip("/")
        token = self.panel_login()
        if token is None:
            return False

        if kind == "3xui":
            proto = jstr(srv, "proto")
            cid = uuid_ if proto in ("vless", "vmess") else password
            url = f"{base}/panel/api/inbounds/{jint(srv, 'inbound')}/delClient/{urlenc(cid)}"
            try:
                st, hd, raw = self.panel_http.request(
                    "POST", url, {"Cookie": token, "Content-Type": "application/json"}, b"{}"
                )
                v = json.loads(raw.decode("utf-8", "replace"))
                return bool(isinstance(v, dict) and jbool(v, "success"))
            except Exception:
                return False

        if kind == "marzban":
            url = f"{base}/api/user/{urlenc(email)}"
            try:
                st, hd, raw = self.panel_http.request(
                    "DELETE", url, {"Authorization": f"Bearer {token}"}, None
                )
                return st < 400
            except Exception:
                return False

        return False


def main():
    try:
        sys.stdout.reconfigure(line_buffering=True)
    except Exception:
        pass
    bot = Bot()
    try:
        bot.run()
    except KeyboardInterrupt:
        print("تم الإيقاف.")


if __name__ == "__main__":
    main()
