"""Citações do Wikiquote em português (pt.wikiquote.org), baixadas pela API e salvas em
fontes/wikiquote/<Página>.json. Só entram citações com a obra indicada (de onde a frase saiu):
o modelo {{Citação temática|citação=…|obra=…|localização=…}} ou um item "* frase" com a fonte
num subitem "** …". Seções de frases atribuídas, disputadas, erradas ou sobre o autor ficam de fora.

O Wikiquote é CC BY-SA: a legenda do post cita o Wikiquote junto com a obra."""
from __future__ import annotations

import json
import re
import time
import urllib.parse
import urllib.request
from datetime import datetime
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
PASTA = RAIZ / "fontes" / "wikiquote"
API = "https://pt.wikiquote.org/w/api.php"
UA = "ilumitvale-post/1.0 (coleta de citacoes com fonte para posts; https://pt.wikiquote.org)"

# Autores em domínio público (morreram há mais de 70 anos): o texto original é livre; nas
# traduções, a legenda credita o Wikiquote. Página = título da página no pt.wikiquote.
AUTORES = [
    "Machado de Assis", "Eça de Queirós", "Luís de Camões", "Fernando Pessoa", "Antero de Quental",
    "Almeida Garrett", "Lima Barreto", "Olavo Bilac", "Castro Alves", "Gonçalves Dias", "José de Alencar",
    "Rui Barbosa", "António Vieira", "Monteiro Lobato", "Mário de Andrade", "Augusto dos Anjos",
    "Cruz e Sousa", "Euclides da Cunha", "Joaquim Nabuco", "Florbela Espanca", "Camilo Castelo Branco",
    "Bocage", "Alexandre Herculano", "Cesário Verde", "Álvares de Azevedo", "Raul Pompeia",
    "Sêneca", "Marco Aurélio", "Epicteto", "Aristóteles", "Platão", "Confúcio", "Lao Zi",
    "Leonardo da Vinci", "William Shakespeare", "Johann Wolfgang von Goethe", "Victor Hugo",
    "Liev Tolstói", "Fiódor Dostoiévski", "Michel de Montaigne", "Blaise Pascal", "Voltaire",
    "Jean-Jacques Rousseau", "Immanuel Kant", "Friedrich Nietzsche", "Charles Darwin", "Oscar Wilde",
    "Miguel de Cervantes", "Dante Alighieri", "Galileu Galilei", "Isaac Newton", "Benjamin Franklin",
    "Marie Curie", "Albert Einstein", "Henry David Thoreau", "Ralph Waldo Emerson", "Anton Tchékhov",
]

# a fonte indica uma obra: título em itálico, "in:", página, capítulo, ISBN…
TEM_OBRA = re.compile(r"''[^']{3,}''|\bin:|\bp\.\s*\d|p[áa]gina|cap[ií]tulo|\bcarta\b|\bcanto\b|\bato\b|ISBN", re.I)

FORA = re.compile(r"atribu|disputad|err[oa]|apócrif|apocrif|sobre|ver também|ligações|referências|"
                  r"bibliografia|fontes|veja|notas", re.I)


def _api(**params) -> dict:
    url = API + "?" + urllib.parse.urlencode({**params, "format": "json", "formatversion": 2})
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=40) as r:
        return json.loads(r.read().decode("utf-8"))


def limpar(s: str) -> str:
    """Tira a marcação wiki: links, negrito/itálico, refs, modelos, HTML."""
    s = re.sub(r"<ref[^>/]*/>|<ref[^>]*>.*?</ref>", "", s, flags=re.S)
    s = re.sub(r"<br\s*/?>", "\n", s)
    s = re.sub(r"<[^>]+>", "", s)
    for _ in range(3):
        s = re.sub(r"\{\{[^{}]*\}\}", "", s)
    s = re.sub(r"\[\[(?:[^|\]]*\|)?([^\]]*)\]\]", r"\1", s)
    s = re.sub(r"\[https?://\S+\s+([^\]]*)\]", r"\1", s)
    s = re.sub(r"'{2,}", "", s)
    s = re.sub(r"[ \t]+", " ", s)
    return "\n".join(l.strip() for l in s.strip().splitlines()).strip()


def _campos(modelo: str) -> dict:
    """Campos de um {{Citação temática|a=…|b=…}} (respeita [[…|…]] e {{…}} dentro dos valores)."""
    corpo = modelo.strip()[2:-2]
    partes, nivel, atual = [], 0, ""
    i = 0
    while i < len(corpo):
        dois = corpo[i:i + 2]
        if dois in ("[[", "{{"):
            nivel += 1
            atual += dois
            i += 2
            continue
        if dois in ("]]", "}}"):
            nivel -= 1
            atual += dois
            i += 2
            continue
        if corpo[i] == "|" and nivel == 0:
            partes.append(atual)
            atual = ""
        else:
            atual += corpo[i]
        i += 1
    partes.append(atual)
    campos = {}
    for p in partes[1:]:
        if "=" in p:
            k, v = p.split("=", 1)
            campos[k.strip().lower()] = v.strip()
    return campos


def _modelos(texto: str, nome: str) -> list[tuple[int, str]]:
    """(posição, texto) de cada {{nome …}} no wikitexto, com modelos aninhados."""
    achados = []
    for m in re.finditer(r"\{\{\s*" + nome + r"\s*\|", texto, re.I):
        nivel, j = 0, m.start()
        while j < len(texto):
            if texto.startswith("{{", j):
                nivel += 1
                j += 2
            elif texto.startswith("}}", j):
                nivel -= 1
                j += 2
                if nivel == 0:
                    break
            else:
                j += 1
        achados.append((m.start(), texto[m.start():j]))
    return achados


def _secoes(texto: str) -> list[tuple[int, str]]:
    return [(m.start(), m.group(2).strip()) for m in re.finditer(r"^(={2,})\s*(.*?)\s*\1\s*$", texto, re.M)]


def _secao_de(pos: int, secoes: list[tuple[int, str]]) -> list[str]:
    """Títulos das seções que contêm a posição (do nível mais alto ao mais baixo)."""
    return [t for p, t in secoes if p < pos][-3:]


def extrair(pagina: str, wikitexto: str) -> list[dict]:
    secoes = _secoes(wikitexto)
    saida = []
    for pos, modelo in _modelos(wikitexto, r"Cita[çc][ãa]o tem[áa]tica"):
        c = _campos(modelo)
        frase, obra = limpar(c.get("citação") or c.get("citacao") or ""), limpar(c.get("obra") or "")
        fonte_bruta = c.get("fonte") or ""
        if not obra and TEM_OBRA.search(fonte_bruta):  # obra só no campo fonte (ex.: Goethe)
            obra = limpar(fonte_bruta)
        caminho = _secao_de(pos, secoes)
        if not frase or not obra or any(FORA.search(s) for s in caminho):
            continue
        saida.append({"texto": frase, "autor": limpar(c.get("autor") or pagina), "obra": obra,
                      "local": limpar(c.get("localização") or c.get("localizacao") or ""),
                      "data": limpar(c.get("data") or ""), "tradução": limpar(c.get("tradução") or c.get("traducao") or ""),
                      "fonte": limpar(c.get("fonte") or ""), "secao": " › ".join(caminho)})
    # listas: "* frase" + "** fonte" (páginas sem o modelo)
    linhas = wikitexto.splitlines()
    offs, total = [], 0
    for l in linhas:
        offs.append(total)
        total += len(l) + 1
    for n, l in enumerate(linhas):
        if not re.match(r"^\*\s*[^*:]", l):
            continue
        sub = []  # linhas de fonte logo abaixo ("** …" ou ": …"/":: …"), até o próximo item
        for prox in linhas[n + 1:n + 6]:
            if re.match(r"^(\*\*|:)", prox):
                sub.append(prox)
            elif prox.strip():
                break
        fonte = next((x for x in sub if TEM_OBRA.search(x)), "")
        if not fonte:
            continue
        caminho = _secao_de(offs[n], secoes)
        if any(FORA.search(s) for s in caminho):
            continue
        frase, ref = limpar(l.lstrip("* ")), limpar(re.sub(r"^[*:\s-]+", "", fonte))
        if not frase or len(frase) < 20:
            continue
        saida.append({"texto": frase.strip("«»\"“” "), "autor": pagina, "obra": ref, "local": "", "data": "",
                      "tradução": "", "fonte": "", "secao": " › ".join(caminho)})
    return saida


def baixar(paginas: list[str] | None = None, pausa: float = 1.5, log=print) -> int:
    """Baixa as páginas (padrão: AUTORES) e salva fontes/wikiquote/<página>.json. Devolve o total."""
    PASTA.mkdir(parents=True, exist_ok=True)
    total = 0
    for pagina in paginas or AUTORES:
        try:
            d = _api(action="parse", page=pagina, prop="wikitext|revid", redirects=1)
        except Exception as e:  # rede, página inexistente…
            log(f"  ✖ {pagina}: {e}")
            continue
        if "error" in d:
            log(f"  ✖ {pagina}: {d['error'].get('info')}")
            continue
        p = d["parse"]
        citacoes = extrair(p["title"], p["wikitext"])
        arq = PASTA / f"{p['title'].replace('/', '_')}.json"
        arq.write_text(json.dumps({
            "pagina": p["title"], "revid": p.get("revid"),
            "url": "https://pt.wikiquote.org/wiki/" + urllib.parse.quote(p["title"].replace(" ", "_")),
            "baixado_em": datetime.now().astimezone().isoformat(timespec="seconds"),
            "licenca": "CC BY-SA 4.0 (Wikiquote)", "citacoes": citacoes,
        }, ensure_ascii=False, indent=1), encoding="utf-8")
        log(f"  {p['title']}: {len(citacoes)} citações com fonte")
        total += len(citacoes)
        time.sleep(pausa)
    return total


def todas() -> list[dict]:
    """Todas as citações salvas, com a página e o link de origem."""
    saida = []
    for arq in sorted(PASTA.glob("*.json")):
        d = json.loads(arq.read_text(encoding="utf-8"))
        for c in d["citacoes"]:
            saida.append({**c, "origem": "wikiquote", "pagina": d["pagina"], "url": d["url"], "revid": d.get("revid")})
    return saida
