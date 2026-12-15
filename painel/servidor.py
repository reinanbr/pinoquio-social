#!/usr/bin/env python3
"""Painel ao vivo do Pinóquio Social: a linha do tempo do dia, marca por marca e rede por rede.

    python3 painel/servidor.py            # abre em http://127.0.0.1:8765
    python3 painel/servidor.py --porta 9000

Só lê: o histórico de publicações de cada marca, os pacotes gerados, os logs dos pilotos e o
`piloto --status`. Não mexe no celular nem na trava de publicação. Escuta só no próprio PC
(127.0.0.1), porque mostra contas e detalhes de erro; para ver de fora, use painel/tunel.sh.
Com PAINEL_CHAVE no .env, a página e a API só abrem com ?chave=<PAINEL_CHAVE> na URL.
"""
from __future__ import annotations

import argparse
import hmac
import json
import os
import re
import subprocess
import sys
import threading
import time
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "phyjs"))
sys.path.insert(1, str(Path(__file__).resolve().parent))   # painel/relatorio.py
from eqpost.config import carregar, carregar_env  # noqa: E402  (lê o .env e troca os ${NOME})

carregar_env()
CHAVE = os.environ.get("PAINEL_CHAVE", "")

REDES = ("instagram", "tiktok", "x", "kwai", "youtube")
# (marca, config, como perguntar a fila ao piloto)
MARCAS = [
    ("phyjs", RAIZ / "phyjs" / "config.yaml", [str(RAIZ / "phyjs" / "eq"), "piloto", "--status"], RAIZ / "phyjs"),
    ("gpcvsf", RAIZ / "gpcvsf" / "publicar.yaml", [sys.executable, "-m", "datapost", "piloto", "--status"], RAIZ / "gpcvsf"),
] + [
    (m, RAIZ / m / "publicar.yaml",
     [str(RAIZ / "phyjs" / "eq"), "--config", str(RAIZ / m / "publicar.yaml"), "piloto", "--status"], RAIZ / "phyjs")
    for m in ("invest", "ilumitvale", "cminme")
]
INICIO = re.compile(r"→ publicar|post \d+ de \d+ \(")
FIM = re.compile(r"terminou com código")
REDE_ATUAL = re.compile(r"^(\d\d:\d\d:\d\d) (instagram|tiktok|x|kwai|youtube): publicando como")
HORA_LINHA = re.compile(r"^(?:\d{4}-\d\d-\d\d )?(\d\d:\d\d:\d\d)")
TELA = re.compile(r"\s*\((?:tela|tela salva) em [^)]*\)")
HORA_TELA = re.compile(r"/(\d\d)-(\d\d)-(\d\d)_[a-z]+_")
RENDER = re.compile(r"\d+%$|^\s*$")

_fila: dict[str, dict] = {}


def _cfg(arq: Path) -> dict:
    try:
        return carregar(arq)
    except Exception as e:  # um config quebrado não derruba o painel
        return {"_erro": str(e)}


def _titulo(pacotes: Path, pasta: str) -> str:
    try:
        d = json.loads((pacotes / pasta / "legendas.json").read_text(encoding="utf-8"))
        y = d.get("youtube")
        t = y.get("titulo") if isinstance(y, dict) else None
        if not t:
            t = (pacotes / pasta / "youtube.txt").read_text(encoding="utf-8").replace("TÍTULO:", "").strip().splitlines()[0]
        return re.sub(r"\s*#shorts\b", "", t, flags=re.I).strip()
    except Exception:
        return pasta.split("_", 1)[-1].replace("_", " ")


def _log(arq: Path) -> dict:
    """O que o piloto da marca está fazendo agora (ou fez por último)."""
    if not arq.exists():
        return {"ativo": False, "linhas": []}
    with arq.open("rb") as f:
        f.seek(max(0, arq.stat().st_size - 40_000))
        linhas = f.read().decode("utf-8", "replace").splitlines()[1:]
    linhas = [l.rstrip() for l in linhas if not RENDER.search(l)]
    ini = max((i for i, l in enumerate(linhas) if INICIO.search(l)), default=None)
    trecho = linhas[ini:] if ini is not None else linhas[-12:]
    idade = time.time() - arq.stat().st_mtime
    terminou = any(FIM.search(l) for l in trecho)
    ativo = ini is not None and not terminou and idade < 40 * 60
    atual = None
    for l in trecho:
        m = REDE_ATUAL.match(l)
        if m:
            atual = {"rede": m.group(2), "desde": m.group(1), "resultado": None}
        elif atual and re.search(r"✔ publicado", l):
            atual["resultado"] = "publicado"
        elif atual and re.search(r"✖", l):
            atual["resultado"] = "erro"
    video = next((re.search(r"vídeo: (\S+)", l).group(1) for l in reversed(trecho) if "vídeo: " in l), None)
    return {"ativo": ativo, "idade_s": round(idade), "atual": atual, "video": video,
            "linhas": [TELA.sub("", l) for l in trecho[-14:]]}


def _fila_loop():
    """`piloto --status` de cada marca a cada 60 s (é lento demais para cada atualização da página)."""
    while True:
        for nome, _, cmd, cwd in MARCAS:
            try:
                r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=60)
                linhas = [l.strip() for l in r.stdout.splitlines() if l.strip()]
            except Exception as e:
                linhas = [f"(não deu para consultar: {type(e).__name__})"]
            _fila[nome] = {"linhas": linhas, "em": datetime.now().strftime("%H:%M:%S")}
        time.sleep(60)


def estado() -> dict:
    hoje = datetime.now().strftime("%Y-%m-%d")
    marcas, eventos = [], []
    for nome, arq_cfg, _, _ in MARCAS:
        cfg = _cfg(arq_cfg)
        pub = cfg.get("publicacao") or {}
        redes_cfg = pub.get("redes") or {}
        ativas = [r for r in REDES if r in redes_cfg and redes_cfg[r].get("ativo", True) is not False
                  and (redes_cfg[r].get("conta") or "")]
        # sem publicacao.estado/pacotes no config, valem os padrões do eqpost (phyjs/publicacoes.json, saida/)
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
            if not (quando.startswith(hoje) or pasta.startswith(hoje)):
                continue
            hora = quando[11:16] if quando.startswith(hoje) else ""
            detalhe = TELA.sub("", e.get("obs") or e.get("ultimo_erro") or "")
            if not hora and e.get("ultimo_erro"):
                m = HORA_TELA.search(e["ultimo_erro"])
                hora = f"{m.group(1)}:{m.group(2)}" if m else ""
            v = videos.setdefault(pasta, {"pasta": pasta, "titulo": _titulo(pacotes, pasta), "redes": {}})
            v["redes"][rede] = {"status": e.get("status"), "hora": hora, "tentativas": e.get("tentativas"),
                                "detalhe": detalhe}
            if hora:
                eventos.append({"hora": hora, "marca": nome, "rede": rede, "status": e.get("status"),
                                "titulo": v["titulo"], "pasta": pasta, "detalhe": detalhe})
        if pacotes.is_dir():   # vídeos de hoje já gerados que ainda não saíram em rede nenhuma
            for p in sorted(pacotes.glob(f"{hoje}_*")):
                if p.is_dir() and not p.name.endswith(".tmp") and (p / "video.mp4").exists():
                    videos.setdefault(p.name, {"pasta": p.name, "titulo": _titulo(pacotes, p.name), "redes": {}})
        log = _log(RAIZ / nome / "saida" / "piloto.log")
        marcas.append({
            "nome": nome, "redes": ativas, "horarios": (cfg.get("automacao") or {}).get("horarios") or [],
            "videos": sorted(videos.values(), key=lambda v: (min([r["hora"] for r in v["redes"].values()
                                                                 if r["hora"]] or ["99"]), v["pasta"])),
            "log": log, "fila": _fila.get(nome), "erro_config": cfg.get("_erro"),
        })
    termico = ""
    arq = RAIZ / "phyjs" / "saida" / "termico.log"
    if arq.exists():
        termico = next((l for l in reversed(arq.read_text(encoding="utf-8", errors="replace").splitlines()[-30:])
                        if re.match(r"\d{4}-\d\d-\d\d ", l)), "")
    eventos.sort(key=lambda e: e["hora"], reverse=True)
    return {"agora": datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "hoje": hoje, "marcas": marcas,
            "eventos": eventos, "termico": termico}


class Pagina(BaseHTTPRequestHandler):
    def do_GET(self):
        url = urlsplit(self.path)
        chave = (parse_qs(url.query).get("chave") or [""])[0]
        if CHAVE and not hmac.compare_digest(chave.encode(), CHAVE.encode()):
            self.send_response(403)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.end_headers()
            self.wfile.write("Chave inválida: abra o endereço completo, com ?chave=…\n".encode())
            return
        if url.path == "/api/hoje":
            corpo, tipo = json.dumps(estado(), ensure_ascii=False).encode(), "application/json; charset=utf-8"
        elif url.path == "/relatorio":   # relatório de logs do dia (painel/relatorio.py), em texto
            import relatorio
            dia = (parse_qs(url.query).get("data") or [datetime.now().strftime("%Y-%m-%d")])[0]
            if not re.fullmatch(r"\d{4}-\d\d-\d\d", dia):
                self.send_error(400)
                return
            corpo, tipo = relatorio.montar(dia).encode(), "text/plain; charset=utf-8"
        elif url.path in ("/", "/index.html"):
            corpo, tipo = (Path(__file__).parent / "index.html").read_bytes(), "text/html; charset=utf-8"
        else:
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header("Content-Type", tipo)
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(corpo)

    def log_message(self, *a):  # sem uma linha por requisição no terminal
        pass


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--porta", type=int, default=8765)
    a = ap.parse_args()
    threading.Thread(target=_fila_loop, daemon=True).start()
    srv = ThreadingHTTPServer(("127.0.0.1", a.porta), Pagina)
    print(f"painel em http://127.0.0.1:{a.porta}  (Ctrl+C para sair)", flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
