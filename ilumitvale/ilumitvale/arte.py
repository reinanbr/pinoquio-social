"""Arte do dia: obras em domínio público do Metropolitan Museum of Art (Open Access, CC0),
pela API pública (collectionapi.metmuseum.org, v1.1). Título em português pelo Wikidata (a obra
tem o identificador do Met, propriedade P3634); sem rótulo em português, fica o título do museu.
Técnica e país vêm traduzidos por dicionário; o que não estiver no dicionário não aparece
(nada é traduzido "de cabeça")."""
from __future__ import annotations

import json
import re
import time
import urllib.parse
import urllib.request
from datetime import datetime
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
PASTA = RAIZ / "fontes" / "arte"
CATALOGO = PASTA / "met.json"
IMAGENS = RAIZ / ".cache" / "arte"
MET = "https://collectionapi.metmuseum.org/public/collection"
WIKIDATA = "https://www.wikidata.org/w/api.php"
UA = "ilumitvale-post/1.0 (arte do dia com obras em dominio publico)"

# Departamentos do Met com pinturas (destaques do museu, isHighlight)
DEPARTAMENTOS = {11: "Pinturas Europeias", 1: "Ala Americana", 15: "Coleção Robert Lehman", 6: "Arte Asiática"}
CLASSES = re.compile(r"paint|scroll|screen|album", re.I)

TECNICAS = {
    "oil on canvas": "Óleo sobre tela", "oil on wood": "Óleo sobre madeira", "oil on panel": "Óleo sobre painel",
    "oil on oak": "Óleo sobre carvalho", "oil on copper": "Óleo sobre cobre", "oil on paper": "Óleo sobre papel",
    "oil on canvas, laid down on wood": "Óleo sobre tela montada em madeira", "oil on paper, laid down on canvas":
    "Óleo sobre papel montado em tela", "oil on cardboard": "Óleo sobre cartão", "oil on paperboard": "Óleo sobre cartão",
    "tempera on wood": "Têmpera sobre madeira", "tempera and gold on wood": "Têmpera e ouro sobre madeira",
    "tempera on wood, gold ground": "Têmpera sobre madeira, fundo de ouro", "tempera and gold leaf on wood":
    "Têmpera e folha de ouro sobre madeira", "tempera on canvas": "Têmpera sobre tela", "fresco": "Afresco",
    "watercolor on paper": "Aquarela sobre papel", "watercolor": "Aquarela", "pastel on paper": "Pastel sobre papel",
    "pastel": "Pastel", "oil and tempera on wood": "Óleo e têmpera sobre madeira", "oil and gold on wood":
    "Óleo e ouro sobre madeira", "ink and color on silk": "Tinta e cor sobre seda", "ink and color on paper":
    "Tinta e cor sobre papel", "ink on paper": "Nanquim sobre papel", "ink on silk": "Nanquim sobre seda",
    "ink and color on gold leaf": "Tinta e cor sobre folha de ouro", "ink, color, and gold on paper":
    "Tinta, cor e ouro sobre papel", "ink, color, and gold leaf on paper": "Tinta, cor e folha de ouro sobre papel",
    "ink and colors on silk": "Tinta e cores sobre seda", "ink and colors on paper": "Tinta e cores sobre papel",
    "ink, opaque watercolor, and gold on paper": "Tinta, guache e ouro sobre papel",
}
PAISES = {
    "French": "França", "Dutch": "Países Baixos", "Flemish": "Flandres", "Italian": "Itália", "Spanish": "Espanha",
    "German": "Alemanha", "British": "Reino Unido", "English": "Inglaterra", "American": "Estados Unidos",
    "Austrian": "Áustria", "Belgian": "Bélgica", "Norwegian": "Noruega", "Swiss": "Suíça", "Danish": "Dinamarca",
    "Swedish": "Suécia", "Russian": "Rússia", "Netherlandish": "Países Baixos", "Venetian": "Veneza",
    "Florentine": "Florença", "Sienese": "Siena", "Japan": "Japão", "China": "China", "Korea": "Coreia",
    "India": "Índia", "Japanese": "Japão", "Chinese": "China", "Korean": "Coreia", "Mexican": "México",
    "Greek": "Grécia", "Polish": "Polônia", "Czech": "Tchéquia", "Hungarian": "Hungria", "Scottish": "Escócia",
    "Irish": "Irlanda", "Portuguese": "Portugal", "Brazilian": "Brasil",
}


def _get(url: str, params: dict | None = None) -> dict:
    if params:
        url += "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read().decode("utf-8"))


def titulo_pt(met_id: int) -> tuple[str, str]:
    """(título em português no Wikidata ou "", Q-id ou "-" quando a obra não está no Wikidata).
    Levanta exceção em erro de rede/limite (quem chama tenta de novo depois)."""
    s = _get(WIKIDATA, {"action": "query", "list": "search", "srsearch": f"haswbstatement:P3634={met_id}",
                        "format": "json"})
    hits = s["query"]["search"]
    if not hits:
        return "", "-"
    qid = hits[0]["title"]
    e = _get(WIKIDATA, {"action": "wbgetentities", "ids": qid, "props": "labels", "languages": "pt-br|pt",
                        "format": "json"})["entities"][qid]["labels"]
    return (e.get("pt-br") or e.get("pt") or {}).get("value", ""), qid


def completar_titulos(log=print, pausa: float = 1.5) -> int:
    """Procura no Wikidata o título em português das obras ainda sem consulta (qid vazio)."""
    cat = json.loads(CATALOGO.read_text(encoding="utf-8"))
    feitos, erros = 0, 0
    for o in cat["obras"].values():
        if o.get("wikidata"):
            continue
        try:
            o["titulo_pt"], o["wikidata"] = titulo_pt(o["id"])
            feitos += 1
            erros = 0
        except Exception as e:
            erros += 1
            log(f"    Wikidata: {e}")
            if erros >= 3:
                log("    Wikidata limitou as consultas: paro e continuo numa próxima vez")
                break
            time.sleep(30)
        time.sleep(pausa)
        if feitos % 20 == 0:
            CATALOGO.write_text(json.dumps(cat, ensure_ascii=False, indent=1), encoding="utf-8")
    CATALOGO.write_text(json.dumps(cat, ensure_ascii=False, indent=1), encoding="utf-8")
    return sum(1 for o in cat["obras"].values() if o.get("titulo_pt"))


def tecnica_pt(medium: str) -> str:
    return TECNICAS.get(re.sub(r"\s+", " ", (medium or "").strip().lower()), "")


def baixar(log=print, pausa: float = 0.4) -> int:
    """Monta fontes/arte/met.json com os destaques em domínio público (mantém o que já tinha)."""
    PASTA.mkdir(parents=True, exist_ok=True)
    cat = json.loads(CATALOGO.read_text(encoding="utf-8")) if CATALOGO.exists() else {"obras": {}}
    obras = cat["obras"]
    erros = 0
    for dep, nome in DEPARTAMENTOS.items():
        if erros >= 5:
            break
        ids, off = [], 0
        while True:
            try:
                r = _get(f"{MET}/v1.1/search", {"isPublicDomain": "true", "hasImages": "true", "isHighlight": "true",
                                                "departmentId": dep, "q": "*", "limit": 100, "offset": off})
            except Exception as e:
                log(f"  ✖ busca em {nome}: {e} (o Met limitou as consultas; continuo numa próxima vez)")
                erros = 5
                break
            lote = r.get("objectIDs") or []
            ids += lote
            off += len(lote)
            if not lote or off >= r.get("total", 0):
                break
        novos = [i for i in ids if str(i) not in obras]
        log(f"  {nome}: {len(ids)} destaques, {len(novos)} novos")
        for i in novos:
            if erros >= 5:
                log("  o Met limitou as consultas: paro aqui e continuo numa próxima vez")
                break
            try:
                o = _get(f"{MET}/v1/objects/{i}")
                erros = 0
            except Exception as e:
                erros += 1
                log(f"    ✖ {i}: {e}")
                time.sleep(5 * erros)
                continue
            if not (o.get("isPublicDomain") and o.get("primaryImage")):
                continue
            if dep != 11 and not CLASSES.search(f"{o.get('classification', '')} {o.get('objectName', '')}"):
                continue
            try:
                pt, qid = titulo_pt(i)
            except Exception:
                pt, qid = "", ""  # completar_titulos() tenta de novo
            obras[str(i)] = {
                "id": i, "titulo": o.get("title", ""), "titulo_pt": pt, "wikidata": qid,
                "artista": o.get("artistDisplayName", ""), "nacionalidade": o.get("artistNationality", ""),
                "vida": o.get("artistDisplayBio", ""), "data": o.get("objectDate", ""), "tecnica": o.get("medium", ""),
                "tecnica_pt": tecnica_pt(o.get("medium", "")), "dimensoes": o.get("dimensions", ""),
                "cultura": o.get("culture", ""), "classificacao": o.get("classification", ""),
                "departamento": o.get("department", ""), "imagem": o.get("primaryImage", ""),
                "url": o.get("objectURL", ""), "credito": o.get("creditLine", ""),
            }
            time.sleep(pausa)
        cat.update({"fonte": "The Metropolitan Museum of Art — Open Access (CC0)",
                    "atualizado_em": datetime.now().astimezone().isoformat(timespec="seconds")})
        CATALOGO.write_text(json.dumps(cat, ensure_ascii=False, indent=1), encoding="utf-8")
    completar_titulos(log)
    return len(obras)


def catalogo() -> list[dict]:
    if not CATALOGO.exists():
        return []
    return list(json.loads(CATALOGO.read_text(encoding="utf-8"))["obras"].values())


def imagem(obra: dict) -> Path:
    """Baixa (uma vez) a imagem da obra."""
    IMAGENS.mkdir(parents=True, exist_ok=True)
    arq = IMAGENS / f"met_{obra['id']}.jpg"
    if not arq.exists():
        req = urllib.request.Request(obra["imagem"], headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=120) as r:
            arq.write_bytes(r.read())
    return arq


def pais(obra: dict) -> str:
    return PAISES.get((obra.get("nacionalidade") or "").split(",")[0].strip(), "") or \
        PAISES.get((obra.get("cultura") or "").split(",")[0].strip(), "")


# ───────────── textos em português (regras fixas; o que não se traduz com segurança fica de fora) ─────────────

def artista_pt(nome: str) -> str:
    n = re.sub(r"\(called ", "(dito ", nome or "")
    return n.replace(" the Elder", " o Velho").replace(" the Younger", " o Jovem")


def vida_pt(vida: str) -> str:
    """'Italian, Venice, 1424/26–1516 Venice' → '1424–1516' (ca. → c.)."""
    anos = re.findall(r"\b(1\d{3})\b", vida or "")
    if len(anos) < 2:
        return ""
    ca = "c. " if re.search(r"\bca\.\s*" + anos[0], vida) else ""
    return f"{ca}{anos[0]}–{anos[-1]}"


DATAS = [
    (r"\bshortly after\b", "pouco depois de"), (r"\bpossibly\b", "possivelmente"), (r"\bprobably\b", "provavelmente"),
    (r"\bafter\b", "depois de"), (r"\bbefore\b", "antes de"), (r"\bbegun\b", "iniciada em"),
    (r"\bca\.\s*", "c. "), (r"\blate (\d{4})s\b", r"fim da década de \1"), (r"\bearly (\d{4})s\b", r"início da década de \1"),
    (r"\bmid-(\d{4})s\b", r"meados da década de \1"), (r"\b(\d{4})s\b", r"década de \1"),
    (r"; reworked by (\d{4})", r"; retrabalhada até \1"), (r"\bor\b", "ou"), (r"\band\b", "e"),
]
PT_OK = {"na", "pouco", "depois", "de", "possivelmente", "provavelmente", "antes", "iniciada", "em", "fim", "da", "década",
         "início", "meados", "retrabalhada", "até", "ou", "e"}


def data_pt(d: str) -> str:
    t = d or ""
    for a, b in DATAS:
        t = re.sub(a, b, t)
    t = re.sub(r"(provavelmente|possivelmente) década", r"\1 na década", t)
    palavras = {w.lower() for w in re.findall(r"[A-Za-zÀ-ú]{2,}", t)}
    return t if palavras <= PT_OK else ""


def hashtag(nome: str) -> str:
    import unicodedata
    base = re.split(r"\s*\(", nome or "")[0].replace(" the Elder", "").replace(" the Younger", "")
    base = unicodedata.normalize("NFKD", base).encode("ascii", "ignore").decode()
    return "#" + re.sub(r"[^A-Za-z0-9]", "", base)


# ───────────── nus: fora da fila (TikTok e Instagram derrubam, mesmo em pintura clássica) ─────────────

NU_TITULO = re.compile(
    r"\b(venus|vênus|nude|nu|nua|bather|bathers|banhista|danaë|danae|leda|odalisque|susanna|lucretia|bathsheba|"
    r"diana|nymph|nymphs|satyr|bacchanal|toilette|galatea|andromeda|cupid and psyche|judgment of paris|"
    r"three graces|mars and venus|sleeping|siesta|reclining|ganymede|marsyas|saint sebastian|crucifixion|"
    r"lamentation|pietà|pieta|martyrdom|massacre|death of|dead christ|entombment)\b", re.I)
PYTHON_CLASSIFICADOR = Path(__file__).resolve().parents[2] / "cminme" / ".venv" / "bin" / "python"
NU_CLASSES = {"FEMALE_BREAST_EXPOSED", "FEMALE_GENITALIA_EXPOSED", "MALE_GENITALIA_EXPOSED", "BUTTOCKS_EXPOSED",
              "ANUS_EXPOSED"}


def tem_nu(obra: dict, arq: Path | None = None) -> bool | None:
    """True = tem nu ou tema sensível; False = liberada; None = não deu para classificar a imagem."""
    if NU_TITULO.search(f"{obra.get('titulo', '')} {obra.get('titulo_pt', '')}"):
        return True
    if arq is None:
        return False
    if not PYTHON_CLASSIFICADOR.exists():
        return None
    import subprocess
    codigo = (
        "import sys, json, cv2\n"
        "from nudenet import NudeDetector\n"
        "img = cv2.imread(sys.argv[1]); h, w = img.shape[:2]; k = 1600 / max(h, w)\n"
        "img = cv2.resize(img, (int(w * k), int(h * k))) if k < 1 else img\n"
        "print(json.dumps([[d['class'], d['score']] for d in NudeDetector().detect(img)]))\n")
    try:
        r = subprocess.run([str(PYTHON_CLASSIFICADOR), "-c", codigo, str(arq)], capture_output=True, text=True,
                           timeout=180)
        dets = json.loads(r.stdout.strip().splitlines()[-1])
    except Exception:
        return None
    return any(c in NU_CLASSES and sc >= 0.35 for c, sc in dets)

