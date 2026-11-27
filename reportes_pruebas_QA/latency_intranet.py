"""Latencia de la app en la intranet: front (HTML + JS) y API a través del proxy HTTPS de Vite.

Uso: python latency_intranet.py <base_url> <ca.crt> <usuario> <clave> <salida.json> [solo-front]
"""
import gzip
import http.cookiejar
import json
import posixpath
import re
import ssl
import statistics
import sys
import threading
import time
import urllib.error
import urllib.request

BASE, CA, USER, PASSWORD, OUT = sys.argv[1:6]
ONLY_FRONT = len(sys.argv) > 6
CTX = ssl.create_default_context(cafile=CA)
CTX.verify_flags &= ~ssl.VERIFY_X509_STRICT
GZIP_MAGIC = bytes([0x1F, 0x8B])
HTML_ASSET = re.compile(rb"""(?:src|href)="(/[^"]+\.(?:js|jsx|css|mjs)[^"]*)\"""")
HTML_IMPORT = re.compile(rb"""import\s+["'](/[^"']+)["']""")
STATIC_IMPORT = re.compile(rb"""(?:from|import)\s*["']((?:\.{1,2})?/[^"']+)["']""")


def opener():
    jar = http.cookiejar.CookieJar()
    handlers = [urllib.request.HTTPCookieProcessor(jar), urllib.request.HTTPSHandler(context=CTX)]
    return urllib.request.build_opener(*handlers), jar


def call(op, method, path, body=None, jar=None, raw=False):
    data = json.dumps(body).encode() if body is not None else None
    headers = {"Content-Type": "application/json", "Origin": BASE, "Referer": BASE + "/admin/login",
               "Accept-Encoding": "gzip"}
    if jar is not None:
        token = next((c.value for c in jar if c.name == "csrftoken"), None)
        if token:
            headers["X-CSRFToken"] = token
    req = urllib.request.Request(BASE + path, data=data, method=method, headers=headers)
    start = time.perf_counter()
    try:
        with op.open(req, timeout=60) as resp:
            content = resp.read()
            status = resp.status
    except urllib.error.HTTPError as exc:
        content = exc.read()
        status = exc.code
    elapsed = (time.perf_counter() - start) * 1000
    return (elapsed, status, content) if raw else (elapsed, status)


def pct(values, p):
    ordered = sorted(values)
    return round(ordered[min(len(ordered) - 1, int(len(ordered) * p))], 1)


def summarize(samples):
    times = [s[0] for s in samples]
    statuses = {}
    for s in samples:
        statuses[s[1]] = statuses.get(s[1], 0) + 1
    return {"n": len(times), "avg_ms": round(statistics.mean(times), 1), "p50_ms": pct(times, 0.5),
            "p95_ms": pct(times, 0.95), "max_ms": round(max(times), 1), "status": statuses}


def login():
    op, jar = opener()
    call(op, "GET", "/api/v1/auth/csrf/", jar=jar)
    t = call(op, "POST", "/api/v1/auth/login/", {"username": USER, "password": PASSWORD}, jar=jar)
    return op, jar, t


def page_weight():
    """HTML + CSS/JS que el navegador descarga al abrir /admin/login (imports estáticos; no las páginas diferidas).
    Los bytes son los transferidos (comprimidos si el servidor comprime)."""
    op, _ = opener()
    t0 = time.perf_counter()
    _, status, html = call(op, "GET", "/admin/login", raw=True)
    queue = [m.decode() for m in HTML_ASSET.findall(html)] + [m.decode() for m in HTML_IMPORT.findall(html)]
    seen, total_bytes, requests = set(), len(html), 1
    while queue:
        path = queue.pop()
        if path in seen or path.startswith("/api"):
            continue
        seen.add(path)
        _, st, body = call(op, "GET", path, raw=True)
        requests += 1
        total_bytes += len(body)
        if st != 200 or path.endswith(".css"):
            continue
        text = gzip.decompress(body) if body.startswith(GZIP_MAGIC) else body
        for dep in STATIC_IMPORT.findall(text):
            dep = dep.decode()
            if dep.startswith("."):
                dep = posixpath.normpath(posixpath.join(posixpath.dirname(path.split("?")[0]), dep))
            queue.append(dep)
    return {"status": status, "requests": requests, "kib_transferidos": round(total_bytes / 1024, 1),
            "total_ms": round((time.perf_counter() - t0) * 1000, 1)}


def load(path, workers, per_worker):
    samples, lock = [], threading.Lock()
    sessions = [login() for _ in range(workers)]

    def run(o, j):
        for _ in range(per_worker):
            r = call(o, "GET", path, jar=j)
            with lock:
                samples.append(r)

    threads = [threading.Thread(target=run, args=(o, j)) for o, j, _ in sessions]
    start = time.perf_counter()
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    elapsed = time.perf_counter() - start
    s = summarize(samples)
    s.update({"workers": workers, "throughput_rps": round(len(samples) / elapsed, 1)})
    return s


results = {"base_url": BASE, "frontend": {}, "api": {}, "load": {}}
results["frontend"]["carga /admin/login (sin caché)"] = [page_weight() for _ in range(3)]

if not ONLY_FRONT:
    results["api"]["POST /auth/login/"] = summarize([login()[2] for _ in range(10)])
    op, jar, _ = login()
    paths = ["/api/v1/auth/me/", "/api/v1/questions/rating-scales/", "/api/v1/questions/dashboard/",
             "/api/v1/questions/evaluations/?mine=1", "/api/v1/questions/evaluations/?participant=1",
             "/api/v1/users/areas/", "/api/v1/users/staff-candidates/", "/api/v1/users/admin/",
             "/api/v1/questions/results-summary/?evaluation=all&kind=group"]
    for path in paths:
        results["api"]["GET " + path] = summarize([call(op, "GET", path, jar=jar) for _ in range(20)])
    # Máximo 5 sesiones: el sistema permite 5 equipos de confianza por cuenta y revoca los más antiguos.
    results["load"]["GET /auth/me/ x5 sesiones"] = load("/api/v1/auth/me/", 5, 40)
    results["load"]["GET /questions/dashboard/ x5 sesiones"] = load("/api/v1/questions/dashboard/", 5, 20)

with open(OUT, "w", encoding="utf-8") as fh:
    json.dump(results, fh, indent=2, ensure_ascii=False)
print("ok")
