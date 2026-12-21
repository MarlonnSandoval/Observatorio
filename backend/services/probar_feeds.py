import httpx, time

url = "https://api.gdeltproject.org/api/v2/doc/doc"
consultas = {
    "simple": "salud",
    "real": '("nueva cepa" OR "agente respiratorio emergente" OR "alerta epidemiológica")',
}
variantes = {"por defecto": {}, "sin proxy del sistema": {"trust_env": False}}

for vn, kw in variantes.items():
    for cn, q in consultas.items():
        t = time.time()
        try:
            r = httpx.get(url, params={"query": q, "mode": "ArtList", "maxrecords": 3, "format": "json"},
                          timeout=httpx.Timeout(40, connect=20), **kw)
            print(f"[{vn} / {cn}] HTTP {r.status_code} en {time.time()-t:.1f}s -> {r.text[:90]!r}")
        except Exception as e:
            print(f"[{vn} / {cn}] {type(e).__name__} en {time.time()-t:.1f}s: {e}")