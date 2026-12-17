#!/usr/bin/env python3
"""Agente do site (pinoquio.reinanbr.com): manda o estado do robô e, quando pedida, a tela do celular.

    phyjs/.venv/bin/python painel/enviar.py            # fica rodando (serviço pinoquio-site-agente)
    phyjs/.venv/bin/python painel/enviar.py --uma-vez  # um envio só, para testar
    phyjs/.venv/bin/python painel/enviar.py --mostrar  # só imprime o JSON público, sem enviar

O site roda na VPS; este agente roda no notebook, onde estão o celular e os dados. A cada 30 s
manda POST /api/ingest/status com duas partes:
  publico: o progresso do dia, a fila, a linha do tempo, as estatísticas e o aprendizado;
  privado: o log detalhado de cada marca e o vigia de temperatura (só o /memame mostra).
A tela do celular (JPEG pequeno) só vai enquanto alguém olha o /memame: o site responde
{"tela": true} e o agente captura a cada ~2 s (adb screencap, sem a trava de publicação, sem
tocar em nada). Sem ninguém olhando, nenhuma captura.

Antes de sair do notebook, tudo passa por limpar(): saem as contas e nomes do .env (as @ das
marcas e o serial do celular), os caminhos de arquivo e a cidade da saída da VPN.
PINOQUIO_SITE_URL e PINOQUIO_SITE_TOKEN ficam no .env (o token é o INGEST_TOKEN do site).
"""
from __future__ import annotations

import argparse
import io
import json
import os
import re
import sys
import threading
import time
from collections import defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "phyjs"))
sys.path.insert(1, str(Path(__file__).resolve().parent))
import servidor  # noqa: E402  (o estado() do painel local: o dia de cada marca)

REDES = servidor.REDES
DESCRICAO = {
    "phyjs": ("PhyJs", "física e matemática em vídeos curtos"),
    "gpcvsf": ("gpcvsf", "o mundo em dados: clima, geografia e mapas"),
    "invest": ("invest", "finanças"),
    "ilumitvale": ("ilumitvale", "citações e arte"),
    "cminme": ("cminme", "cinema"),
}
INTERVALO_STATUS = 30
INTERVALO_FILA = 300      # `piloto --status` abre um Python por marca: a cada 5 min, só das ativas
INTERVALO_TELA = 2.0
LARGURA_TELA = 480


# ───────────────────────────── limpeza ─────────────────────────────

def _segredos() -> list[str]:
    """Valores do .env que não podem sair do notebook: contas, nomes de exibição, serial, PIN.
    Uma conta igual ao nome da marca ("phyjs", "gpcvsf") não conta: o nome da marca é público."""
    valores = []
    arq = RAIZ / ".env"
    if arq.exists():
        for linha in arq.read_text(encoding="utf-8").splitlines():
            nome, sep, valor = linha.partition("=")
            nome, valor = nome.strip(), valor.strip().strip("'\"")
            if not sep or nome.startswith("#") or len(valor) < 3:
                continue
            if nome in ("PINOQUIO_SITE_URL",) or valor.lower() in DESCRICAO:
                continue
            valores.append(valor)
    # os mais longos primeiro: "PhyJs.org" antes de "PhyJs"
    return sorted(set(valores), key=len, reverse=True)


SEGREDOS = _segredos()
CAMINHO = re.compile(r"(?:/home|/tmp|/root|/data|/storage|/sdcard)/[^\s)\]'\"]*")
CIDADE = re.compile(r"(sai por [^()·\n]+?) \([^)]*\)")
COM_HORA = re.compile(r"^(?:\d{4}-\d\d-\d\d )?\d\d:\d\d:\d\d ")
TELA_SALVA = re.compile(r"\s*\((?:tela|tela salva) em [^)]*\)")


def limpar(x):
    """Tira contas, caminhos e a cidade de qualquer texto do JSON (recursivo)."""
    if isinstance(x, str):
        s = TELA_SALVA.sub("", x)
        s = CIDADE.sub(r"\1", s)
        s = CAMINHO.sub("‹arquivo›", s)
        for v in SEGREDOS:
            if v in s:
                s = s.replace(v, "‹conta›")
        s = re.sub(r"publicando como ‹conta›", "publicando", s)
        return s
    if isinstance(x, list):
        return [limpar(v) for v in x]
    if isinstance(x, dict):
        return {k: limpar(v) for k, v in x.items()}
    return x


# ───────────────────────────── estatísticas ─────────────────────────────

def _json(arq: Path) -> dict:
    try:
        return json.loads(arq.read_text(encoding="utf-8"))
    except Exception:
        return {}


def estatisticas(nome: str, pacotes: Path, arq_estado: Path) -> dict:
    base = RAIZ / nome
    itens = _json(arq_estado).get("itens", {})
    publicados = defaultdict(int)
    for chave, e in itens.items():
        if "#" in chave or e.get("status") != "publicado":
            continue
        publicados[chave.rsplit(":", 1)[1]] += 1
    leituras = _json(base / "metricas.json").get("leituras", {})
    views = defaultdict(int)
    por_pasta: dict[str, dict] = defaultdict(dict)
    for chave, l in leituras.items():
        if "#" in chave or not isinstance(l.get("views"), (int, float)):
            continue
        pasta, rede = chave.rsplit(":", 1)
        views[rede] += int(l["views"])
        por_pasta[pasta][rede] = int(l["views"])
    # visualizações por dia de publicação (a data vem do nome da pasta), últimos 14 dias
    corte = (date.today() - timedelta(days=13)).isoformat()
    dias: dict[str, dict] = {}
    for pasta, v in por_pasta.items():
        d = pasta[:10]
        if re.fullmatch(r"\d{4}-\d\d-\d\d", d) and d >= corte:
            x = dias.setdefault(d, {"data": d, "views": 0, "videos": 0})
            x["views"] += sum(v.values())
            x["videos"] += 1
    top = sorted(({"titulo": servidor._titulo(pacotes, p), "data": p[:10], "views": v, "total": sum(v.values())}
                  for p, v in por_pasta.items()), key=lambda t: t["total"], reverse=True)[:10]
    apr = _json(base / "aprendizado.json")
    return {
        "publicados": dict(publicados), "total_publicados": sum(publicados.values()),
        "views": dict(views), "views_total": sum(views.values()),
        "por_dia": [dias[d] for d in sorted(dias)], "top": top,
        "medianas": apr.get("medianas", {}), "videos_lidos": apr.get("videos_lidos", 0),
        "pesos": apr.get("pesos", {}), "atualizado_em": apr.get("atualizado_em"),
        "erros_semana": apr.get("erros_da_semana", []),
    }


# ───────────────────────────── sistema ─────────────────────────────

TERMICO = re.compile(r"CPU (\d+(?:\.\d+)?) °C.*?celular: bateria (\d+(?:\.\d+)?) °C, pele (\d+(?:\.\d+)?) °C, (\d+) %")
VPN = re.compile(r"^(\d\d:\d\d:\d\d) internet do celular sai por ([^(·\n]+?) \(")
DATA_LINHA = re.compile(r"^(\d{4}-\d\d-\d\d) ")


def sistema(termico: str) -> dict:
    s: dict = {"vpn": {}, "celular": {}, "pc": {}}
    m = TERMICO.search(termico or "")
    if m:
        s["pc"]["cpu_c"] = float(m.group(1))
        s["celular"].update(bateria_c=float(m.group(2)), pele_c=float(m.group(3)), carga=int(m.group(4)))
    # a saída mais recente entre os logs das duas marcas: as linhas só têm a hora, a data vem da
    # última linha com data antes delas
    ultimo = None
    for nome in ("phyjs", "gpcvsf"):
        arq = RAIZ / nome / "saida" / "piloto.log"
        if not arq.exists():
            continue
        with arq.open("rb") as f:
            f.seek(max(0, arq.stat().st_size - 300_000))
            dia = None
            for l in f.read().decode("utf-8", "replace").splitlines():
                md = DATA_LINHA.match(l)
                if md:
                    dia = md.group(1)
                mm = VPN.match(l)
                if mm and dia:
                    quando = f"{dia} {mm.group(1)}"
                    if not ultimo or quando > ultimo[0]:
                        ultimo = (quando, mm.group(2).strip())
    if ultimo:
        s["vpn"] = {"pais": ultimo[1], "em": ultimo[0]}
    return s


# ───────────────────────────── montagem ─────────────────────────────

def montar() -> dict:
    est = servidor.estado()
    publico_marcas, privado_marcas = [], {}
    for m, (nome, arq_cfg, _, _) in zip(est["marcas"], servidor.MARCAS):
        cfg = servidor._cfg(arq_cfg)
        pub = cfg.get("publicacao") or {}
        pacotes = Path(pub.get("pacotes") or pub.get("pasta") or (arq_cfg.parent / "saida"))
        arq_estado = Path(pub.get("estado") or (arq_cfg.parent / "publicacoes.json"))
        titulo, descricao = DESCRICAO.get(nome, (nome, ""))
        log = m.get("log") or {}
        atual = log.get("atual") or {}
        fila = [l for l in ((m.get("fila") or {}).get("linhas") or []) if not l.startswith("celular:")]
        stats = estatisticas(nome, pacotes, arq_estado) if m.get("redes") else {}
        erros = stats.pop("erros_semana", [])
        publico_marcas.append({
            "nome": nome, "titulo": titulo, "descricao": descricao, "ativa": bool(m.get("redes")),
            "redes": m.get("redes"), "horarios": m.get("horarios"),
            "agora": {"ativo": log.get("ativo", False), "rede": atual.get("rede") if log.get("ativo") else None,
                      "desde": atual.get("desde"), "video": servidor._titulo(pacotes, log["video"]) if log.get("video") else None,
                      # no público, só as linhas do robô (com horário): sem o ruído do ffmpeg/render
                      "linhas": [l for l in (log.get("linhas") or []) if COM_HORA.match(l)][-8:]},
            "fila": fila,
            "videos": [{"titulo": v["titulo"], "pasta": v["pasta"], "redes": v["redes"]} for v in m.get("videos", [])],
            "stats": stats,
        })
        privado_marcas[nome] = {"log": log.get("linhas") or [], "fila": fila,
                                "log_idade": f"log de {round((log.get('idade_s') or 0) / 60)} min atrás"}
        if erros:
            privado_marcas[nome]["erros_semana"] = erros
    erros_todos = [e for p in privado_marcas.values() for e in p.pop("erros_semana", [])]
    publico = {"gerado_em": datetime.now().astimezone().isoformat(timespec="seconds"), "hoje": est["hoje"],
               "marcas": publico_marcas, "eventos": est["eventos"][:40], "sistema": sistema(est.get("termico", ""))}
    privado = {"marcas": privado_marcas, "termico": est.get("termico", ""),
               "erros_semana": sorted(erros_todos, key=lambda e: -e[1])[:12]}
    return {"publico": limpar(publico), "privado": limpar(privado)}


# ───────────────────────────── envio ─────────────────────────────

class Site:
    def __init__(self, url: str, token: str):
        import requests
        self.url = url.rstrip("/")
        self.s = requests.Session()
        self.s.headers.update({"Authorization": f"Bearer {token}", "User-Agent": "pinoquio-agente/1"})

    def status(self, dados: dict) -> dict:
        r = self.s.post(f"{self.url}/api/ingest/status", json=dados, timeout=20)
        r.raise_for_status()
        return r.json()

    def tela(self, jpeg: bytes) -> dict:
        r = self.s.post(f"{self.url}/api/ingest/tela", data=jpeg, headers={"Content-Type": "image/jpeg"}, timeout=20)
        r.raise_for_status()
        return r.json()

    def pedido(self) -> bool:
        r = self.s.get(f"{self.url}/api/ingest/pedido", timeout=10)
        r.raise_for_status()
        return bool(r.json().get("tela"))


def capturar_tela() -> bytes | None:
    """A tela do celular em JPEG pequeno (adb screencap; não toca em nada, não usa a trava)."""
    import adbutils
    from PIL import Image
    serial = os.environ.get("CELULAR_SERIAL") or None
    d = adbutils.adb.device(serial=serial)
    img = d.screenshot()
    if not isinstance(img, Image.Image):
        return None
    img = img.convert("RGB")
    if img.width > LARGURA_TELA:
        img = img.resize((LARGURA_TELA, round(img.height * LARGURA_TELA / img.width)), Image.LANCZOS)
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=60, optimize=True)
    return buf.getvalue()


def _ativas() -> set[str]:
    ativas = set()
    for nome, arq_cfg, _, _ in servidor.MARCAS:
        redes = (servidor._cfg(arq_cfg).get("publicacao") or {}).get("redes") or {}
        if any(r.get("ativo", True) is not False and r.get("conta") for r in redes.values()):
            ativas.add(nome)
    return ativas


def fila_uma_vez() -> None:
    """Uma consulta do `piloto --status` das marcas ativas, com prioridade baixa (o notebook tem
    pouca memória e renderiza os vídeos; o painel local fazia isso de todas, a cada 60 s)."""
    import subprocess
    ativas = _ativas()
    for nome, _, cmd, cwd in servidor.MARCAS:
        if nome not in ativas:
            continue
        try:
            r = subprocess.run(["nice", "-n", "15", *cmd], cwd=cwd, capture_output=True, text=True, timeout=60)
            servidor._fila[nome] = {"linhas": [l.strip() for l in r.stdout.splitlines() if l.strip()],
                                    "em": datetime.now().strftime("%H:%M:%S")}
        except Exception:
            pass


def log(msg: str) -> None:
    print(f"{datetime.now():%Y-%m-%d %H:%M:%S} {msg}", flush=True)


def _fila_loop() -> None:
    while True:
        fila_uma_vez()
        time.sleep(INTERVALO_FILA)


def rodar(site: Site) -> None:
    threading.Thread(target=_fila_loop, daemon=True).start()
    querendo_tela = False
    proximo_status = 0.0
    falhas = 0
    while True:
        agora = time.monotonic()
        try:
            if agora >= proximo_status:
                querendo_tela = bool(site.status(montar()).get("tela"))
                proximo_status = agora + INTERVALO_STATUS
                if falhas:
                    log("envio de volta ao normal")
                falhas = 0
            elif not querendo_tela:
                querendo_tela = site.pedido()
            if querendo_tela:
                jpeg = capturar_tela()
                if jpeg:
                    querendo_tela = bool(site.tela(jpeg).get("tela"))
        except Exception as e:
            falhas += 1
            if falhas in (1, 10) or falhas % 100 == 0:
                log(f"falha ao enviar ({falhas}x): {type(e).__name__}: {str(e)[:160]}")
            proximo_status = min(proximo_status, time.monotonic() + min(300, 10 * falhas))
            time.sleep(min(30, 2 * falhas))
            continue
        time.sleep(INTERVALO_TELA if querendo_tela else 3)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--uma-vez", action="store_true", help="um envio do estado e sai")
    ap.add_argument("--mostrar", action="store_true", help="só imprime o JSON (público e privado), sem enviar")
    a = ap.parse_args()
    if a.mostrar:
        fila_uma_vez()
        print(json.dumps(montar(), ensure_ascii=False, indent=2))
        return 0
    url, token = os.environ.get("PINOQUIO_SITE_URL", ""), os.environ.get("PINOQUIO_SITE_TOKEN", "")
    if not url or len(token) < 24:
        print("✖ falta PINOQUIO_SITE_URL ou PINOQUIO_SITE_TOKEN no .env", file=sys.stderr)
        return 2
    site = Site(url, token)
    if a.uma_vez:
        fila_uma_vez()
        print(json.dumps(site.status(montar()), ensure_ascii=False))
        return 0
    log(f"agente do site ligado: {url}")
    rodar(site)
    return 0


if __name__ == "__main__":
    sys.exit(main())
