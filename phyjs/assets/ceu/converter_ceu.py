"""Converte os dados do d3-celestial (BSD-3, Olaf Frohn) para assets/ceu/ceu.json (compacto, J2000)."""
import json, os, sys
src, dst = sys.argv[1], sys.argv[2]
ld = lambda n: json.load(open(os.path.join(src, n), encoding="utf-8"))
MAG_MAX = 5.5
ra360 = lambda r: round(r % 360.0, 3)

feats = [f for f in ld("stars.6.json")["features"] if f["properties"]["mag"] <= MAG_MAX]
feats.sort(key=lambda f: f["properties"]["mag"])
nomes_src = ld("starnames.json")
estrelas, busca, nomes = [], {}, {}
for i, f in enumerate(feats):
    ra, dec = f["geometry"]["coordinates"]
    p = f["properties"]
    try:
        bv = round(float(p.get("bv")), 2)
    except (TypeError, ValueError):
        bv = 0.6
    estrelas.append([ra360(ra), round(dec, 3), round(p["mag"], 2), bv])
    n = nomes_src.get(str(f["id"]))
    if not n:
        continue
    if n.get("name"):
        nomes[i] = n["name"]
        busca.setdefault(n["name"].lower(), i)
    for d in (n.get("bayer"), n.get("flam")):
        if d and n.get("c"):
            busca.setdefault(f"{d} {n['c']}".lower(), i)

linhas = {}
for f in ld("constellations.lines.json")["features"]:
    linhas[f["id"]] = [[[ra360(a), round(b, 3)] for a, b in seg] for seg in f["geometry"]["coordinates"]]
const = {}  # abrev → [nome IAU em latim (rótulo da carta), ra, dec, nome popular em inglês (só busca)]
for f in ld("constellations.json")["features"]:
    a, b = f["geometry"]["coordinates"]
    p = f["properties"]
    const[f["id"]] = [p["name"], ra360(a), round(b, 3), p.get("en") or p["name"]]

out = {
    "fonte": "d3-celestial (c) 2015 Olaf Frohn, BSD-3-Clause; stars from Hipparcos/Yale BSC, J2000",
    "mag_max": MAG_MAX,
    "estrelas": estrelas, "nomes": {str(k): v for k, v in nomes.items()}, "busca": busca,
    "linhas": linhas, "constelacoes": const,
}
json.dump(out, open(dst, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
print(len(estrelas), "estrelas;", len(nomes), "nomes;", len(busca), "chaves;", len(linhas), "constelações")
