"""Soundtrack from music folders (copied from gpcvsf's trilha.py): picks the track by date and
post, finds an excerpt that ends at the end of a musical phrase and builds the credit line.

Crédito: music/creditos.json ({"arquivo.m4a": {"titulo", "autor", "inicio"?, ...}}) ou, sem ele,
o nome do arquivo no formato "Autor - Título.m4a". A mesma lógica do eqpost (phyjs)."""
from __future__ import annotations

import hashlib
import json
import re
import subprocess
from pathlib import Path

EXT_AUDIO = {".mp3", ".m4a", ".aac", ".wav", ".ogg", ".flac"}
CAUDA = 1.5  # segundos de música depois do fim da frase, antes do fim do vídeo


def faixas(pasta: Path) -> list[Path]:
    if not pasta.is_dir():
        return []
    return sorted(p for p in pasta.iterdir() if p.suffix.lower() in EXT_AUDIO)


def escolher(pasta: Path, semente: str, evitar: set[str] | None = None) -> Path | None:
    """Faixa sorteada (de forma estável) pela semente; tenta não repetir as de `evitar` (nomes)."""
    lista = faixas(pasta)
    if not lista:
        return None
    livres = [f for f in lista if f.name not in (evitar or set())] or lista
    return livres[int(hashlib.sha1(semente.encode()).hexdigest(), 16) % len(livres)]


def credito(faixa: Path) -> dict:
    try:
        cred = json.loads((faixa.parent / "creditos.json").read_text(encoding="utf-8")).get(faixa.name)
    except (FileNotFoundError, json.JSONDecodeError):
        cred = None
    if cred:
        return cred
    autor, sep, titulo = faixa.stem.partition(" - ")
    if not sep:
        return {"titulo": faixa.stem, "autor": ""}
    titulo = re.sub(r"\s*\((?:iTunes|Remaster|Live)[^)]*\)\s*$", "", titulo.replace("_", ":")).strip()
    return {"titulo": titulo, "autor": autor.strip()}


def linha_credito(cred: dict) -> str:
    linha = f'Music: "{cred["titulo"]}"' + (f" by {cred['autor']}" if cred.get("autor") else "")
    extras = [x for x in (cred.get("obra"), cred.get("fonte")) if x]
    if extras:
        linha += f" ({', '.join(extras)})"
    if cred.get("licenca"):
        linha += f", {cred['licenca']}"
    return linha


def _sonoridade(faixa: Path, cache: Path) -> list[float]:
    """Sonoridade momentânea (LUFS, janela de 0,4 s) a cada 0,1 s da faixa, com cache."""
    st = faixa.stat()
    chave = hashlib.sha1(f"M:{faixa.resolve()}:{st.st_size}:{st.st_mtime}".encode()).hexdigest()[:16]
    arq = cache / "musica" / f"{chave}.json"
    if arq.exists():
        return json.loads(arq.read_text())
    out = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(faixa), "-af", "ebur128",
                          "-f", "null", "-"], capture_output=True, text=True, check=True).stderr
    valores = [float(m.group(1)) for m in re.finditer(r"\bM:\s*(-?[\d.]+)", out.replace("-inf", "-120"))]
    arq.parent.mkdir(parents=True, exist_ok=True)
    arq.write_text(json.dumps(valores))
    return valores


def inicio_trecho(faixa: Path, dur: float, cache: Path) -> float:
    """Onde começa o trecho (cortado no tamanho do vídeo): o fim do vídeo cai num fim de frase
    da música (sonoridade alta nos 4 s antes e bem mais baixa nos 3 s depois), nunca no meio de
    um clímax. Prefere trechos cheios, que crescem e sem começo mudo. "inicio" em creditos.json vence."""
    manual = credito(faixa).get("inicio")
    if manual is not None:
        return float(manual)
    bruto = [min(-8.0, max(-45.0, v)) for v in _sonoridade(faixa, cache)]
    n, total = int(round(dur * 10)), len(bruto)
    cauda = int(CAUDA * 10)
    if total <= n + cauda:
        return 0.0
    acum = [0.0]
    for v in bruto:
        acum.append(acum[-1] + v)
    sil = -45.0

    def media(a: int, b: int) -> float:
        a2, b2 = max(0, a), min(total, b)
        dentro = (acum[b2] - acum[a2]) if b2 > a2 else 0.0
        fora = (b - a) - max(0, b2 - a2)
        return (dentro + fora * sil) / max(1, b - a)

    melhor, nota_melhor = None, float("-inf")
    for r in range(n - cauda, total - cauda + 1, 5):  # passos de 0,5 s
        fim = r + cauda
        inicio = fim - n
        soltura = media(r - 40, r) - media(r + 5, r + 35)
        if soltura < 6:
            continue
        corpo = media(inicio, r)
        cresce = media(r - n // 3, r) - media(inicio, inicio + n // 3)
        nota = corpo + 0.8 * min(soltura, 25) + 0.3 * cresce
        if media(inicio, inicio + 30) < -35:
            nota -= 20
        if nota > nota_melhor:
            melhor, nota_melhor = inicio, nota
    if melhor is None:
        melhor = total - n
    return round(melhor / 10, 1)
