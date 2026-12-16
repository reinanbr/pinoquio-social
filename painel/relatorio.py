#!/usr/bin/env python3
"""Relatório de logs do dia: o que cada marca publicou, onde, quando, e tudo o que deu errado.

Lê o histórico de publicações (publicacoes.json) e o saida/piloto.log de cada marca e escreve
relatorios/AAAA-MM-DD.md (fora do git: os logs trazem os @ das contas).

    python3 painel/relatorio.py                 # hoje
    python3 painel/relatorio.py --data 2026-12-15
    python3 painel/relatorio.py --saida -        # só mostra no terminal

O timer pinoquio-relatorio (deploy/) refaz o de hoje a cada 30 min; o painel mostra em /relatorio.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "phyjs"))
from eqpost.config import carregar, carregar_env  # noqa: E402

REDES = ("instagram", "tiktok", "x", "kwai", "youtube")
MARCAS = [("phyjs", RAIZ / "phyjs" / "config.yaml"), ("gpcvsf", RAIZ / "gpcvsf" / "publicar.yaml")] + [
    (m, RAIZ / m / "publicar.yaml") for m in ("invest", "ilumitvale", "cminme")]
SIMBOLO = {"publicado": "✔", "verificar": "⚠ conferir", "erro": "✖", "pulado": "–", "reenviar": "↻ reenviar",
           "apagado": "🗑 apagado"}

DATA_HORA = re.compile(r"^(\d{4}-\d\d-\d\d) (\d\d:\d\d:\d\d) (.*)$")
SO_HORA = re.compile(r"^(\d\d:\d\d:\d\d) (.*)$")
TELA = re.compile(r"\s*\((?:tela|tela salva) em ([^)]*)\)")
# o que entra na linha do tempo (o resto do log é passo a passo dentro do app)
MARCOS = re.compile(r"post \d+ de \d+ \(|: publicando como|✔ publicado|✖|⚠|terminou com código|Traceback|"
                    r"reprovad|celular quente|troca não pegou|já publicado|: pulado|na fila: celular quente")
# o que conta como ocorrência (vai para a lista de problemas, com a tela salva quando houver)
OCORRENCIA = re.compile(r"✖|⚠|Traceback|reprovad|Error\b|Exception\b")


def _ler_log(arq: Path, dia: str) -> list[tuple[str, str]]:
    """(hora, texto) das linhas do log que são do dia. As linhas com data mudam o dia corrente; as
    que só têm hora herdam o dele (e uma volta do relógio para trás de mais de 12 h vira o dia)."""
    if not arq.exists():
        return []
    linhas, atual, ultima = [], None, None
    for l in arq.read_text(encoding="utf-8", errors="replace").splitlines():
        l = l.rstrip()
        m = DATA_HORA.match(l)
        if m:
            atual, hora, texto = m.group(1), m.group(2), m.group(3)
        else:
            m = SO_HORA.match(l)
            if not m or atual is None:
                continue
            hora, texto = m.group(1), m.group(2)
            if ultima and hora < ultima and (int(ultima[:2]) - int(hora[:2])) >= 12:
                atual = str(date.fromisoformat(atual) + timedelta(days=1))
        ultima = hora
        if atual == dia:
            linhas.append((hora, texto))
    return linhas


def _titulo(pacotes: Path, pasta: str) -> str:
    try:
        d = json.loads((pacotes / pasta / "legendas.json").read_text(encoding="utf-8"))
        y = d.get("youtube")
        t = y.get("titulo") if isinstance(y, dict) else None
        if t:
            return re.sub(r"\s*#shorts\b", "", t, flags=re.I).strip()
    except Exception:
        pass
    return pasta.split("_", 1)[-1].replace("_", " ")


def _curto(caminho: str) -> str:
    """Caminho da tela salva relativo à raiz do projeto (ou como veio, se for de outra pasta)."""
    try:
        return str(Path(caminho.strip()).relative_to(RAIZ))
    except ValueError:
        return caminho.strip()


def _marca(nome: str, arq_cfg: Path, dia: str) -> dict | None:
    try:
        cfg = carregar(arq_cfg)
    except Exception as e:
        return {"nome": nome, "erro_config": str(e), "videos": {}, "linhas": []}
    pub = cfg.get("publicacao") or {}
    pacotes = Path(pub.get("pacotes") or pub.get("pasta") or (arq_cfg.parent / "saida"))
    try:
        arq_estado = Path(pub.get("estado") or (arq_cfg.parent / "publicacoes.json"))
        itens = json.loads(arq_estado.read_text(encoding="utf-8")).get("itens", {})
    except Exception:
        itens = {}
    videos: dict[str, dict] = {}
    for chave, e in itens.items():
        pasta, rede = chave.rsplit(":", 1)
        quando = str(e.get("publicado_em") or "")
        if not (quando.startswith(dia) or pasta.startswith(dia)):
            continue
        v = videos.setdefault(pasta, {"titulo": _titulo(pacotes, pasta), "redes": {}})
        v["redes"][rede] = {"status": e.get("status"), "hora": quando[11:16] if quando.startswith(dia) else "",
                            "tentativas": e.get("tentativas") or 0,
                            "detalhe": e.get("obs") or e.get("ultimo_erro") or ""}
    pasta_log = (RAIZ / nome / "saida") if (RAIZ / nome / "saida" / "piloto.log").exists() else pacotes
    linhas = _ler_log(pasta_log / "piloto.log", dia)
    if not videos and not linhas:
        return None
    return {"nome": nome, "videos": videos, "linhas": linhas}


def montar(dia: str) -> str:
    carregar_env()
    marcas = [m for m in (_marca(n, c, dia) for n, c in MARCAS) if m]
    d = date.fromisoformat(dia)
    out = [f"# Relatório de logs · {d:%d/%m/%Y}", "",
           f"Gerado em {datetime.now():%d/%m %H:%M} a partir do publicacoes.json e do saida/piloto.log de cada "
           "marca. Este arquivo não vai para o git.", ""]

    # resumo
    out += ["## Resumo", "", "| Marca | Vídeos | Publicados | A conferir | Com erro | Pulados | Ocorrências no log |",
            "|---|---|---|---|---|---|---|"]
    for m in marcas:
        st = [r["status"] for v in m["videos"].values() for r in v["redes"].values()]
        oc = sum(1 for _, t in m["linhas"] if OCORRENCIA.search(t) and "terminou com código" not in t)
        out.append(f"| {m['nome']} | {len(m['videos'])} | {st.count('publicado')} | {st.count('verificar')} | "
                   f"{st.count('erro')} | {st.count('pulado')} | {oc} |")
    if not marcas:
        out.append("| (nada neste dia) | | | | | | |")
    out.append("")

    for m in marcas:
        out += [f"## {m['nome']}", ""]
        if m.get("erro_config"):
            out += [f"⚠ config com erro: {m['erro_config']}", ""]
        if m["videos"]:
            out += ["| Vídeo | " + " | ".join(REDES) + " |", "|---|" + "---|" * len(REDES)]
            for pasta, v in sorted(m["videos"].items()):
                celulas = []
                for rede in REDES:
                    r = v["redes"].get(rede)
                    if not r:
                        celulas.append("")
                        continue
                    c = f"{SIMBOLO.get(r['status'], r['status'])} {r['hora']}".strip()
                    if r["status"] == "publicado" and r["tentativas"] > 1:
                        c += f" ({r['tentativas']}ª tent.)"
                    elif r["status"] == "erro":
                        c += f" ({r['tentativas']} de 3)"
                    celulas.append(c)
                out.append(f"| {v['titulo']} <br>`{pasta}` | " + " | ".join(celulas) + " |")
            out.append("")
            pendentes = [(pasta, rede, r) for pasta, v in sorted(m["videos"].items())
                         for rede, r in v["redes"].items() if r["status"] in ("erro", "verificar")]
            if pendentes:
                out += ["**Pendentes**", ""]
                for pasta, rede, r in pendentes:
                    det = TELA.sub("", r["detalhe"])[:220]
                    tela = TELA.search(r["detalhe"])
                    out.append(f"- `{pasta}` · {rede}: {r['status']} — {det}"
                               + (f" (tela: `{_curto(tela.group(1))}`)" if tela else ""))
                out.append("")

        ocorrencias = [(h, t) for h, t in m["linhas"] if OCORRENCIA.search(t) and "terminou com código" not in t]
        if ocorrencias:
            out += ["### Ocorrências", ""]
            for h, t in ocorrencias:
                tela = TELA.search(t)
                out.append(f"- {h} {TELA.sub('', t).strip()}" + (f" — tela: `{_curto(tela.group(1))}`" if tela else ""))
            out.append("")

        apr = RAIZ / m["nome"] / "aprendizado.md"   # ./eq metricas / ./eq aprender (fora do git)
        if apr.exists():
            corpo = apr.read_text(encoding="utf-8").splitlines()
            out += ["### Aprendizado (" + corpo[0].lstrip("# ").replace("Aprendizado · ", "") + ")", ""]
            out += [("#" + l) if l.startswith("## ") else l for l in corpo[1:]]
            out.append("")

        marcos = [(h, TELA.sub("", t).strip()) for h, t in m["linhas"] if MARCOS.search(t)]
        if marcos:
            out += ["<details><summary>Linha do tempo</summary>", "", "```"]
            out += [f"{h} {t}" for h, t in marcos]
            out += ["```", "", "</details>", ""]
    return "\n".join(out).rstrip() + "\n"


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--data", default=f"{date.today():%Y-%m-%d}", help="AAAA-MM-DD (padrão: hoje)")
    ap.add_argument("--saida", default=None, help="arquivo de saída; '-' mostra no terminal "
                                                  "(padrão: relatorios/AAAA-MM-DD.md)")
    a = ap.parse_args()
    texto = montar(a.data)
    if a.saida == "-":
        sys.stdout.write(texto)
        return
    arq = Path(a.saida) if a.saida else RAIZ / "relatorios" / f"{a.data}.md"
    arq.parent.mkdir(parents=True, exist_ok=True)
    tmp = arq.with_suffix(".tmp")
    tmp.write_text(texto, encoding="utf-8")
    tmp.replace(arq)
    print(arq)


if __name__ == "__main__":
    main()
