#!/usr/bin/env python3
"""Agente do site (pinoquio.reinanbr.com): manda o estado do robô, o celular e o notebook ao vivo,
as capas dos vídeos e, quando pedida, a tela do celular.

    phyjs/.venv/bin/python painel/enviar.py            # fica rodando (serviço pinoquio-site-agente)
    phyjs/.venv/bin/python painel/enviar.py --uma-vez  # um envio de cada, para testar
    phyjs/.venv/bin/python painel/enviar.py --mostrar  # só imprime o JSON, sem enviar

O site roda na VPS; este agente roda no notebook, onde estão o celular e os dados.
  POST /api/ingest/status   a cada 30 s: o dia (linha do tempo, vídeos feitos e planejados,
                            projetos, estatísticas) e, só para o /memame, o log de cada marca;
  POST /api/ingest/sistema  celular e notebook ao vivo: com alguém olhando o site, o notebook a
                            cada 10 s e o celular a cada 30 s; sem ninguém, 60 s e 120 s;
  POST /api/ingest/capa/X   as capas (miniaturas de 270 px), uma vez cada, só as que faltam;
  POST /api/ingest/tela     a tela do celular (adb screencap), só enquanto alguém olha o /memame.
Nada disso toca no celular nem usa a trava de publicação: só lê (dumpsys, /proc, screencap).

Antes de sair do notebook, tudo passa por limpar(): saem as contas e nomes do .env (menos os nomes
das marcas, que são públicos), os caminhos de arquivo e a cidade da saída da VPN.
PINOQUIO_SITE_URL e PINOQUIO_SITE_TOKEN ficam no .env (o token é o INGEST_TOKEN do site).
O notebook tem pouca memória: os comandos externos rodam com nice e com intervalos longos.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import re
import subprocess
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
PROJETOS = {
    "phyjs": {"titulo": "PhyJs", "site": "https://phyjs.reinanbr.com",
              "resumo": "física e matemática em vídeos curtos",
              "descricao": "Provas, equações e conceitos de física e matemática, animados com Manim, em "
                           "visuais que se alternam (papel, lousa, jornal, café, mostarda, planta). Três "
                           "vídeos por dia e, aos domingos, o céu da semana."},
    "gpcvsf": {"titulo": "gpcvsf", "site": "https://data.reinanbr.com",
               "resumo": "o mundo em dados: clima, geografia e mapas",
               "descricao": "Mapas, imagens de satélite e gráficos feitos na hora com dados abertos: o "
                            "tempo agora no Brasil e no mundo, bacias de rios, cidades comparadas. Até "
                            "três vídeos por dia, com a fonte dos dados na legenda."},
    "invest": {"titulo": "invest", "site": "https://invest.reinanbr.com", "resumo": "finanças",
               "descricao": "Finanças pessoais e mercado em vídeos curtos. Ainda sem contas ligadas."},
    "ilumitvale": {"titulo": "ilumitvale", "site": "https://ilumitvale.reinanbr.com",
                   "resumo": "citações com arte",
                   "descricao": "Citações em português com arte. Ainda sem contas ligadas."},
    "cminme": {"titulo": "cminme", "site": "https://cminme.com", "resumo": "cinema",
               "descricao": "Cinema, só com material autorizado. Ainda sem contas ligadas."},
}
TIPO = {"prova": "Prova", "equacao": "Equação", "conceito": "Conceito", "noticia": "Céu da semana",
        "informe": "Informe", "clima": "Clima", "geo": "Geografia", "dados": "Dados"}
TEMPLATE = {"satellite-view": "Satélite", "world-weather": "Tempo no mundo", "river-basin": "Bacia de rio",
            "city-compare": "Cidades comparadas", "hot-vs-cold": "Mais quente e mais frio", "globe": "Globo"}
MODO = {"false-color": "falsa cor", "urban": "urbano", "true-color": "cor real", "physical": "relevo"}
APPS = {"com.instagram.android": "Instagram", "com.zhiliaoapp.musically": "TikTok", "com.ss.android.ugc.trill": "TikTok",
        "com.twitter.android": "X", "com.kwai.video": "Kwai", "kwai.lite.video": "Kwai",
        "com.google.android.youtube": "YouTube", "com.eeaglevpn.vpn": "VPN"}
TERMICO_NOME = {0: "normal", 1: "leve", 2: "moderado", 3: "severo", 4: "crítico", 5: "emergência", 6: "desligando"}
PILOTOS = {"eqpost-piloto.service": "phyjs", "datapost-piloto.service": "gpcvsf", "eqpost.service": "geração do phyjs"}

INTERVALO_STATUS = 30
INTERVALO_FILA = 300        # `piloto --status` abre um Python por marca: a cada 5 min, só das ativas
INTERVALO_AGENDA = 1800     # `agenda` idem: a cada 30 min
INTERVALO_CAPAS = 600
PC_VIVO, PC_CALMO = 10, 60
CEL_VIVO, CEL_CALMO = 30, 120
INTERVALO_TELA = 2.0
LARGURA_TELA = 480
CAPA_LARGURA = 270
CAPAS_POR_VEZ = 8
DIAS_FEITOS = 14


def log(msg: str) -> None:
    print(f"{datetime.now():%Y-%m-%d %H:%M:%S} {msg}", flush=True)


def _json(arq: Path) -> dict:
    try:
        return json.loads(arq.read_text(encoding="utf-8"))
    except Exception:
        return {}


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
            if nome in ("PINOQUIO_SITE_URL",) or valor.lower() in PROJETOS:
                continue
            valores.append(valor)
    return sorted(set(valores), key=len, reverse=True)   # "PhyJs.org" antes de "PhyJs"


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
        return re.sub(r"publicando como ‹conta›", "publicando", s)
    if isinstance(x, list):
        return [limpar(v) for v in x]
    if isinstance(x, dict):
        return {k: limpar(v) for k, v in x.items()}
    return x


# ───────────────────────────── capas ─────────────────────────────

_capas: dict[str, Path] = {}   # id → capa.jpg, montado a cada estado


def capa_id(marca: str, pasta: Path) -> str | None:
    arq = pasta / "capa.jpg"
    if not arq.exists():
        return None
    st = arq.stat()
    h = hashlib.sha1(f"{st.st_size}:{st.st_mtime_ns}".encode()).hexdigest()[:8]
    cid = re.sub(r"[^a-z0-9_-]+", "-", f"{marca}-{pasta.name}".lower())[:100] + "-" + h
    _capas[cid] = arq
    return cid


def miniatura(arq: Path) -> bytes:
    from PIL import Image
    with Image.open(arq) as img:
        img = img.convert("RGB")
        img.thumbnail((CAPA_LARGURA, CAPA_LARGURA * 2))
        buf = io.BytesIO()
        img.save(buf, "JPEG", quality=72, optimize=True)
    return buf.getvalue()


# ───────────────────────────── estatísticas ─────────────────────────────

def estatisticas(nome: str, pacotes: Path, itens: dict) -> dict:
    base = RAIZ / nome
    publicados = defaultdict(int)
    for chave, e in itens.items():
        if "#" not in chave and e.get("status") == "publicado":
            publicados[chave.rsplit(":", 1)[1]] += 1
    views = defaultdict(int)
    por_pasta: dict[str, dict] = defaultdict(dict)
    for chave, l in _json(base / "metricas.json").get("leituras", {}).items():
        if "#" in chave or not isinstance(l.get("views"), (int, float)):
            continue
        pasta, rede = chave.rsplit(":", 1)
        views[rede] += int(l["views"])
        por_pasta[pasta][rede] = int(l["views"])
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
        "erros_semana": apr.get("erros_da_semana", []), "_views_por_pasta": por_pasta,
    }


# ───────────────────────────── vídeos feitos e planejados ─────────────────────────────

def _descricao_gpcvsf(texto: str) -> str:
    """'satellite-view spot=Chapada dos Veadeiros mode=false-color' → 'Satélite · Chapada dos Veadeiros (falsa cor)'."""
    tpl, _, resto = texto.strip().partition(" ")
    params = dict(re.findall(r"(\w+)=(.*?)(?=\s+\w+=|$)", resto))
    modo = params.pop("mode", None) or params.pop("style", None)
    valores = [v for k, v in params.items() if k not in ("size", "units")]
    txt = TEMPLATE.get(tpl, tpl) + (f" · {', '.join(valores)}" if valores else "")
    return txt + (f" ({MODO.get(modo, modo)})" if modo else "")


def _video(nome: str, pacotes: Path, pasta: str, itens: dict, views: dict, historico: dict) -> dict:
    p = pacotes / pasta
    leg = _json(p / "legendas.json")
    post = _json(p / "post.json")
    ver = _json(p / "verificacao.json")
    v = {"pasta": pasta, "data": pasta[:10], "titulo": servidor._titulo(pacotes, pasta), "capa": capa_id(nome, p)}
    if post:   # gpcvsf
        v.update(tipo=TIPO.get(leg.get("slot"), leg.get("slot")), assunto=TEMPLATE.get(post.get("template"), post.get("template")),
                 visual=post.get("theme"), duracao=post.get("duration_s"))
    else:      # phyjs
        h = historico.get(pasta, {})
        v.update(tipo=TIPO.get(h.get("tipo"), h.get("tipo")), assunto=h.get("categoria"), visual=h.get("estilo"),
                 duracao=h.get("duracao"))
    if not v.get("duracao"):
        v["duracao"] = (ver.get("resumo") or {}).get("duracao")
    if isinstance(leg.get("trilha"), dict):
        v["trilha"] = f'{leg["trilha"].get("titulo")}, de {leg["trilha"].get("autor")}'
    cc = _json(p / "trilha_cc.json")
    if cc.get("titulo"):
        v["trilha_youtube"] = f'{cc["titulo"]}, de {cc["autor"]} ({cc.get("licenca", "CC")})'
    redes = {}
    for rede in REDES:
        e = itens.get(f"{pasta}:{rede}")
        if not e:
            continue
        quando = str(e.get("publicado_em") or "")
        redes[rede] = {"status": e.get("status"), "quando": quando[:16].replace("T", " ") if quando else "",
                       "tentativas": e.get("tentativas"), "views": views.get(pasta, {}).get(rede),
                       "detalhe": TELA_SALVA.sub("", e.get("obs") or e.get("ultimo_erro") or "")[:220]}
    v["redes"] = redes
    v["views_total"] = sum(x for x in views.get(pasta, {}).values())
    return v


_agenda: dict[str, dict] = {}


def agenda(nome: str) -> list[dict]:
    """A programação dos próximos 7 dias (o `agenda` da marca, com nice, a cada 30 min)."""
    c = _agenda.get(nome)
    if c and time.monotonic() - c["em"] < INTERVALO_AGENDA:
        return c["itens"]
    itens: list[dict] = []
    try:
        if nome == "phyjs":
            r = subprocess.run(["nice", "-n", "15", str(RAIZ / "phyjs" / "eq"), "agenda", "--dias", "7"],
                               cwd=RAIZ / "phyjs", capture_output=True, text=True, timeout=120)
            dia = None
            for linha in r.stdout.splitlines()[1:]:
                if not linha.strip():
                    continue
                campos = re.split(r"\s{2,}", linha.strip())
                if re.fullmatch(r"\d{4}-\d\d-\d\d", campos[0]):
                    dia, campos = campos[0], campos[2:]
                if dia and len(campos) >= 6:
                    _post, situacao, categoria, tipo, ident, titulo = campos[:6]
                    itens.append({"data": dia, "tipo": TIPO.get(tipo, tipo), "assunto": categoria, "titulo": titulo,
                                  "situacao": situacao, "pasta": f"{dia}_{ident}"})
        elif nome == "gpcvsf":
            r = subprocess.run(["nice", "-n", "15", sys.executable, "-m", "datapost", "agenda", "--dias", "7"],
                               cwd=RAIZ / "gpcvsf", capture_output=True, text=True, timeout=120)
            dia = None
            for linha in r.stdout.splitlines():
                m = re.match(r"^(\d{4}-\d\d-\d\d) ", linha)
                if m:
                    dia = m.group(1)
                    continue
                m = re.match(r"^\s+(\d+)\. (\w+)\s+(.*?)\s*(gerado)?\s*$", linha)
                if dia and m:
                    itens.append({"data": dia, "tipo": TIPO.get(m.group(2), m.group(2)), "assunto": None,
                                  "titulo": _descricao_gpcvsf(m.group(3)),
                                  "situacao": "gerado" if m.group(4) else "planejado", "pasta": f"{dia}_{m.group(2)}"})
    except Exception as e:
        log(f"agenda de {nome}: {type(e).__name__}: {str(e)[:120]}")
        return c["itens"] if c else []
    _agenda[nome] = {"em": time.monotonic(), "itens": itens}
    return itens


# ───────────────────────────── linha do tempo do dia ─────────────────────────────

L_DATA = re.compile(r"^(\d{4}-\d\d-\d\d) (\d\d:\d\d:\d\d) (.*)$")
L_HORA = re.compile(r"^(\d\d:\d\d:\d\d) (.*)$")
L_FIM = re.compile(r"(✔|✖) (publicar|reenvio) terminou com código (-?\d+)")
L_REDE = re.compile(r"^(instagram|tiktok|x|kwai|youtube): publicando")
L_VIDEO = re.compile(r"post \d+ de \d+ \((\w+)\) · vídeo: (\S+)")
L_PRONTO = re.compile(r"pronto em (\d+)s")


def _ler_cauda(arq: Path, limite: int = 700_000) -> list[str]:
    if not arq.exists():
        return []
    with arq.open("rb") as f:
        f.seek(max(0, arq.stat().st_size - limite))
        return f.read().decode("utf-8", "replace").splitlines()[1:]


def linha_do_tempo(nome: str, hoje: str, pacotes: Path, ativo: bool = False) -> dict:
    """As rodadas do piloto de hoje (publicar, reenvio, gerar), rede a rede, e as pausas por calor.
    Uma rodada morta de fora (falta de memória: o systemd mata o piloto) não escreve "terminou":
    sem o piloto ativo, ela fecha na última linha, como interrompida."""
    execs: list[dict] = []
    pausas: list[dict] = []
    atual = rede = pausa = None
    reenvio = False
    dia = None
    for l in _ler_cauda(RAIZ / nome / "saida" / "piloto.log"):
        m = L_DATA.match(l)
        if m:
            dia, hora, resto = m.groups()
            if dia != hoje:
                continue
            if resto.startswith("reenvio ("):
                reenvio = True
                continue
            if resto.startswith("→ ") or resto.startswith("gerando com antecedência"):
                tipo = ("gerar" if resto.startswith("gerando") or " hoje " in resto
                        else "reenvio" if (reenvio or "--reenvio" in resto) else "publicar")
                if atual and tipo == "publicar" and atual["tipo"] == "reenvio" and atual["inicio"] == hora:
                    continue   # a linha "→ ./eq publicar … --reenvio" logo depois de "reenvio (…)"
                if atual and tipo == "gerar" and atual["tipo"] == "gerar" and not atual.get("fim"):
                    continue   # "gerando com antecedência" e o "→ ./eq hoje" dela são a mesma rodada
                if atual and not atual.get("fim"):
                    _fechar(atual, hoje)
                atual = {"inicio": hora, "fim": None, "tipo": tipo, "redes": [], "ultima": hora,
                         "descricao": resto[2:][:140] if resto.startswith("→ ") else resto[:140], "segundos": 0}
                reenvio = False
                rede = None
                execs.append(atual)
                continue
            f = L_FIM.search(resto)
            if f and atual:
                atual["fim"], atual["codigo"] = hora, int(f.group(3))
                atual["resultado"] = "ok" if f.group(1) == "✔" else "erro"
                if rede and not rede.get("fim"):
                    rede["fim"], rede["resultado"] = hora, rede.get("resultado") or "interrompida"
                atual = rede = None
            continue
        m = L_HORA.match(l)
        if not (m and dia == hoje):
            mp = L_PRONTO.search(l)
            if mp and atual and atual["tipo"] == "gerar":
                atual["segundos"] += int(mp.group(1))
            continue
        hora, resto = m.groups()
        r = resto.strip()
        if atual:
            atual["ultima"] = hora
        if r.startswith("(celular quente"):
            pausa = {"inicio": hora, "fim": None, "motivo": r.strip("()")[:160]}
            pausas.append(pausa)
            continue
        if r.startswith("(celular esfriou") and pausa:
            pausa["fim"], pausa["detalhe"] = hora, r.strip("()")[:160]
            pausa = None
            continue
        if not atual:
            continue
        mv = L_VIDEO.search(r)
        if mv:
            atual["video"] = servidor._titulo(pacotes, mv.group(2))
            atual["post"] = TIPO.get(mv.group(1), mv.group(1))
            continue
        mr = L_REDE.match(r)
        if mr:
            if rede and not rede.get("fim"):
                rede["fim"], rede["resultado"] = hora, rede.get("resultado") or "interrompida"
            rede = {"rede": mr.group(1), "inicio": hora, "fim": None, "resultado": None, "passos": 0}
            atual["redes"].append(rede)
            continue
        if rede and not rede.get("fim"):
            rede["passos"] += 1
            if r.startswith("✔ publicado"):
                rede["fim"], rede["resultado"] = hora, "publicado"
            elif r.startswith("✖"):
                rede["fim"], rede["resultado"], rede["detalhe"] = hora, "erro", r[:200]
            elif r.startswith("⚠"):
                rede["aviso"] = r[:200]
    for e in execs:
        if not e.get("fim") and (e is not atual or not ativo or (e["tipo"] == "gerar" and e["segundos"])):
            _fechar(e, hoje)
        e.pop("ultima", None)
    return {"execucoes": execs, "pausas": pausas}


def _fechar(e: dict, hoje: str) -> None:
    """Fecha uma rodada sem "terminou": a geração termina no início mais a soma dos renders ("pronto
    em Ns"); as outras foram mortas de fora (o systemd encerra o piloto inteiro na falta de memória)
    e fecham na última linha com hora, como interrompidas."""
    if e["tipo"] == "gerar" and e["segundos"]:
        ini = datetime.strptime(f"{hoje} {e['inicio']}", "%Y-%m-%d %H:%M:%S")
        e["fim"], e["resultado"] = (ini + timedelta(seconds=e["segundos"])).strftime("%H:%M:%S"), "ok"
        return
    e["fim"], e["resultado"] = e.get("ultima", e["inicio"]), "interrompida"
    for r in e["redes"]:
        if not r.get("fim"):
            r["fim"], r["resultado"] = e["fim"], "interrompida"


def eventos_termico(hoje: str) -> tuple[list[dict], list[str]]:
    """Do log do vigia de temperatura: os intervalos de celular quente de hoje e as últimas linhas
    que não são a leitura de rotina (para o cartão das máquinas)."""
    intervalos, notas, aberto = [], [], None
    for l in _ler_cauda(RAIZ / "phyjs" / "saida" / "termico.log", 200_000):
        m = L_DATA.match(l)
        if not m:
            continue
        dia, hora, resto = m.groups()
        if re.match(r"CPU \d", resto):
            continue
        notas.append(f"{dia[8:10]}/{dia[5:7]} {hora[:5]} {resto}")
        if dia != hoje:
            continue
        if "celular quente" in resto:
            aberto = {"inicio": hora, "fim": None, "motivo": resto.replace("🌡 ", "")[:160]}
            intervalos.append(aberto)
        elif "celular ok" in resto and aberto:
            aberto["fim"], aberto = hora, None
        elif "congel" in resto.lower():
            intervalos.append({"inicio": hora, "fim": None, "motivo": resto[:160], "pc": True})
        elif "solt" in resto.lower():
            for i in reversed(intervalos):
                if i.get("pc") and not i.get("fim"):
                    i["fim"] = hora
                    break
    return intervalos, notas[-10:]


# ───────────────────────────── o celular e o notebook ─────────────────────────────

def _cpu(linha: str, anterior: tuple | None) -> tuple[float | None, tuple]:
    v = [int(x) for x in linha.split()[1:]]
    idle, total = v[3] + (v[4] if len(v) > 4 else 0), sum(v)
    if anterior and total > anterior[0]:
        return round(100 * (1 - (idle - anterior[1]) / (total - anterior[0])), 1), (total, idle)
    return None, (total, idle)


def _meminfo(texto: str) -> dict:
    m = {}
    for linha in texto.splitlines():
        k, _, v = linha.partition(":")
        if v.strip():
            m[k.strip()] = int(v.split()[0]) * 1024
    return m


_ant: dict = {"pc_cpu": None, "cel_cpu": None, "cel": None, "cel_em": -1e9, "procs_em": -1e9, "procs": []}


def ler_pc(vivo: bool) -> tuple[dict, dict]:
    from eqpost import termico
    import shutil
    pc = termico.ler_pc()
    cpu, _ant["pc_cpu"] = _cpu(Path("/proc/stat").read_text().splitlines()[0], _ant["pc_cpu"])
    mem = _meminfo(Path("/proc/meminfo").read_text())
    disco = shutil.disk_usage(RAIZ)
    la = Path("/proc/loadavg").read_text().split()
    est = termico.ler_estado()
    try:
        rodando = [PILOTOS.get(u, u) for u in termico.unidades_ativas() if u in PILOTOS]
    except Exception:
        rodando = []
    pub = {
        "cpu_pct": cpu, "cpu_c": pc.get("cpu"), "nucleos": os.cpu_count(),
        "carga": [float(la[0]), float(la[1]), float(la[2])],
        "ram_total_gb": round(mem.get("MemTotal", 0) / 2**30, 1),
        "ram_livre_gb": round(mem.get("MemAvailable", 0) / 2**30, 2),
        "ram_pct": round(100 * (1 - mem.get("MemAvailable", 0) / max(1, mem.get("MemTotal", 1)))),
        "swap_pct": round(100 * (1 - mem.get("SwapFree", 0) / mem["SwapTotal"])) if mem.get("SwapTotal") else None,
        "disco_livre_gb": round(disco.free / 2**30, 1), "disco_pct": round(100 * disco.used / disco.total),
        "ligado_s": int(float(Path("/proc/uptime").read_text().split()[0])),
        "tomada": pc.get("tomada"), "bateria": pc.get("bateria"), "bateria_estado": pc.get("carga_estado"),
        "pilotos_rodando": rodando, "pilotos_congelados": [PILOTOS.get(u, u) for u in (est.get("congelados") or [])],
        "descanso_render_ate": est.get("render_livre_em"), "descanso_celular_ate": est.get("celular_livre_em"),
    }
    priv = {}
    if vivo and time.monotonic() - _ant["procs_em"] > 30:
        try:
            r = subprocess.run(["ps", "-eo", "comm=,pcpu=,rss=", "--sort=-pcpu"], capture_output=True, text=True, timeout=10)
            procs = []
            for linha in r.stdout.splitlines()[:8]:
                partes = linha.split()
                if len(partes) >= 3:
                    procs.append({"nome": " ".join(partes[:-2]), "cpu": float(partes[-2]), "ram_mb": round(int(partes[-1]) / 1024)})
            _ant["procs"], _ant["procs_em"] = procs, time.monotonic()
        except Exception:
            pass
    priv["processos"] = _ant["procs"]
    return pub, priv


def _tempo_tela(ligada: bool | None) -> int:
    """Segundos de tela ligada hoje, somados pelo próprio agente entre leituras (aproximado)."""
    arq = RAIZ / "phyjs" / "saida" / ".site_tela.json"
    st = _json(arq)
    hoje, agora = date.today().isoformat(), time.time()
    if st.get("dia") != hoje:
        st = {"dia": hoje, "segundos": 0, "ligada": None, "t": agora}
    if st.get("ligada") and st.get("t"):
        st["segundos"] += min(agora - st["t"], 300)
    st["ligada"], st["t"] = ligada, agora
    try:
        arq.write_text(json.dumps(st), encoding="utf-8")
    except OSError:
        pass
    return int(st["segundos"])


def ler_celular() -> dict:
    import adbutils
    serial = os.environ.get("CELULAR_SERIAL") or None
    try:
        d = adbutils.adb.device(serial=serial)
        out = d.shell("head -1 /proc/stat; echo @@; head -3 /proc/meminfo; echo @@; cat /proc/uptime; echo @@; "
                      "dumpsys battery; echo @@; dumpsys thermalservice; echo @@; "
                      "dumpsys window | grep -E 'mCurrentFocus=|isKeyguardShowing' | head -3; echo @@; "
                      "dumpsys power | grep -m1 'mWakefulness='; echo @@; df /data | tail -1", timeout=20)
    except Exception:
        return {"conectado": False}
    partes = out.split("@@")
    if len(partes) < 8:
        return {"conectado": True, "erro": "leitura incompleta"}
    stat, mem, upt, bat, term, win, pwr, df = partes[:8]

    def num(rx, s, div=1.0):
        m = re.search(rx, s)
        return float(m.group(1)) / div if m else None

    cpu, _ant["cel_cpu"] = _cpu(stat.strip(), _ant["cel_cpu"])
    m = _meminfo(mem)
    atuais = term.split("Current temperatures from HAL:", 1)[-1].split("Current cooling devices", 1)[0]
    sensores = {x.group(2): float(x.group(1)) for x in re.finditer(r"mValue=([\d.]+), mType=\d+, mName=(\w+)", atuais)}
    status = num(r"Thermal Status: (\d+)", term)
    foco = re.search(r"mCurrentFocus=Window\{\S+ \S+ ([\w.]+)", win)
    pacote = foco.group(1).split("/")[0] if foco else ""
    bloqueado = "isKeyguardShowing=true" in win
    if pacote in APPS:
        app = APPS[pacote]
    elif "launcher" in pacote:
        app = "tela inicial"
    elif pacote in ("NotificationShade", "com.android.systemui") or "StatusBar" in pacote:
        app = "tela de bloqueio" if bloqueado else "sistema"
    else:
        app = "outro app" if pacote else None
    acordado = re.search(r"mWakefulness=(\w+)", pwr)
    ligada = (acordado.group(1) == "Awake") if acordado else None
    dfm = re.search(r"\s(\d+)\s+(\d+)\s+(\d+)\s+(\d+)%", df)
    carregando = bool(re.search(r"\n\s*(AC|USB|Wireless) powered: true", bat))
    return {
        "conectado": True, "cpu_pct": cpu,
        "ram_total_gb": round(m.get("MemTotal", 0) / 2**30, 1), "ram_livre_gb": round(m.get("MemAvailable", 0) / 2**30, 2),
        "ram_pct": round(100 * (1 - m.get("MemAvailable", 0) / max(1, m.get("MemTotal", 1)))),
        "ligado_s": int(float(upt.split()[0])) if upt.split() else None,
        "tela": None if ligada is None else ("ligada" if ligada else "apagada"), "tela_hoje_s": _tempo_tela(ligada),
        "bloqueado": bloqueado, "app": app,
        "bateria": int(v) if (v := num(r"\n\s*level: (\d+)", bat)) is not None else None, "carregando": carregando,
        "temp_bateria_c": num(r"\n\s*temperature: (\d+)", bat, 10.0), "temp_pele_c": sensores.get("SKIN"),
        "temp_processador_c": sensores.get("AP"),
        "termico": int(status) if status is not None else None,
        "termico_nome": TERMICO_NOME.get(int(status)) if status is not None else None,
        "armazenamento_livre_gb": round(int(dfm.group(3)) / 2**20, 1) if dfm else None,
        "armazenamento_pct": int(dfm.group(4)) if dfm else None,
    }


def _vpn_dos_logs() -> dict:
    ultimo = None
    for nome in ("phyjs", "gpcvsf"):
        dia = None
        for l in _ler_cauda(RAIZ / nome / "saida" / "piloto.log", 300_000):
            md = re.match(r"^(\d{4}-\d\d-\d\d) ", l)
            if md:
                dia = md.group(1)
            mm = re.match(r"^(\d\d:\d\d:\d\d) internet do celular sai por ([^(·\n]+?) \(", l)
            if mm and dia:
                quando = f"{dia} {mm.group(1)}"
                if not ultimo or quando > ultimo[0]:
                    ultimo = (quando, mm.group(2).strip())
    return {"pais": ultimo[1], "em": ultimo[0]} if ultimo else {}


def sistema(vivo: bool, celular_agora: bool) -> dict:
    """{"publico", "privado", "amostra"} do celular, do notebook e da VPN."""
    pc_pub, pc_priv = ler_pc(vivo)
    if celular_agora or _ant["cel"] is None:
        try:
            _ant["cel"] = ler_celular()
        except Exception as e:
            _ant["cel"] = {"conectado": None, "erro": type(e).__name__}
        _ant["cel_em"] = time.time()
    cel = dict(_ant["cel"])
    cel["lido_em"] = datetime.fromtimestamp(_ant["cel_em"]).astimezone().isoformat(timespec="seconds")
    _intervalos, notas = eventos_termico(date.today().isoformat())
    pub = {"pc": pc_pub, "celular": cel, "vpn": _vpn_dos_logs(), "eventos": notas,
           "lido_em": datetime.now().astimezone().isoformat(timespec="seconds"),
           "ritmo": {"pc_s": PC_VIVO if vivo else PC_CALMO, "celular_s": CEL_VIVO if vivo else CEL_CALMO}}
    amostra = {"pc_cpu": pc_pub["cpu_pct"], "pc_ram": pc_pub["ram_pct"], "pc_c": pc_pub["cpu_c"],
               "cel_cpu": cel.get("cpu_pct"), "cel_ram": cel.get("ram_pct"), "cel_c": cel.get("temp_pele_c"),
               "cel_bat": cel.get("bateria")}
    return {"publico": limpar(pub), "privado": limpar(pc_priv), "amostra": amostra}


# ───────────────────────────── estado do dia ─────────────────────────────

def montar() -> dict:
    est = servidor.estado()
    hoje = est["hoje"]
    corte = (date.today() - timedelta(days=DIAS_FEITOS - 1)).isoformat()
    _capas.clear()
    marcas, privado_marcas, erros_todos = [], {}, []
    for m, (nome, arq_cfg, _, _) in zip(est["marcas"], servidor.MARCAS):
        cfg = servidor._cfg(arq_cfg)
        pub = cfg.get("publicacao") or {}
        pacotes = Path(pub.get("pacotes") or pub.get("pasta") or (arq_cfg.parent / "saida"))
        arq_estado = Path(pub.get("estado") or (arq_cfg.parent / "publicacoes.json"))
        itens = _json(arq_estado).get("itens", {})
        proj = PROJETOS.get(nome, {"titulo": nome, "resumo": "", "descricao": "", "site": None})
        ativa = bool(m.get("redes"))
        log_m = m.get("log") or {}
        atual = log_m.get("atual") or {}
        fila = [l for l in ((m.get("fila") or {}).get("linhas") or []) if not l.startswith("celular:")]
        d = {"nome": nome, "titulo": proj["titulo"], "descricao": proj["resumo"], "ativa": ativa,
             "redes": m.get("redes"), "horarios": m.get("horarios"),
             "projeto": {"descricao": proj["descricao"], "site": proj["site"]}}
        if ativa:
            stats = estatisticas(nome, pacotes, itens)
            views = stats.pop("_views_por_pasta")
            erros_todos += stats.pop("erros_semana", [])
            historico = {Path(h.get("pasta", "")).name: h for h in _json(RAIZ / nome / "estado.json").get("historico", [])}
            pastas = sorted({p.name for p in pacotes.glob("20??-??-??_*") if p.is_dir() and not p.name.endswith(".tmp")
                             and corte <= p.name[:10] <= hoje and (p / "video.mp4").exists()}
                            | {k.rsplit(":", 1)[0] for k in itens if "#" not in k and corte <= k[:10] <= hoje},
                            reverse=True)
            feitos = [_video(nome, pacotes, p, itens, views, historico) for p in pastas if (pacotes / p).is_dir()]
            planejados = []
            for a in agenda(nome):
                if a["data"] < hoje or any(e.get("status") == "publicado" for k, e in itens.items()
                                           if k.startswith(a["pasta"] + ":")):
                    continue
                p = pacotes / a["pasta"]
                if p.is_dir():
                    a = {**a, "capa": capa_id(nome, p)}
                    if not a.get("titulo") or nome == "gpcvsf":
                        a["titulo_video"] = servidor._titulo(pacotes, a["pasta"]) if (p / "legendas.json").exists() else None
                planejados.append(a)
            d.update(
                agora={"ativo": log_m.get("ativo", False), "rede": atual.get("rede") if log_m.get("ativo") else None,
                       "desde": atual.get("desde"),
                       "video": servidor._titulo(pacotes, log_m["video"]) if log_m.get("video") else None,
                       "linhas": [l for l in (log_m.get("linhas") or []) if COM_HORA.match(l)][-10:]},
                fila=fila, stats=stats, feitos=feitos, planejados=planejados,
                videos=[{"titulo": v["titulo"], "pasta": v["pasta"], "redes": v["redes"]} for v in m.get("videos", [])],
                linha_do_tempo=linha_do_tempo(nome, hoje, pacotes, ativo=bool(log_m.get("ativo"))),
                totais={"videos": len({p.name for p in pacotes.glob("20??-??-??_*") if p.is_dir()}),
                        "desde": min((p.name[:10] for p in pacotes.glob("20??-??-??_*") if p.is_dir()), default=None)},
            )
        marcas.append(d)
        privado_marcas[nome] = {"log": log_m.get("linhas") or [], "fila": fila,
                                "log_idade": f"log de {round((log_m.get('idade_s') or 0) / 60)} min atrás"}
    intervalos, _notas = eventos_termico(hoje)
    publico = {"gerado_em": datetime.now().astimezone().isoformat(timespec="seconds"), "hoje": hoje,
               "marcas": marcas, "eventos": est["eventos"][:60], "linha_do_tempo_maquinas": intervalos,
               "sistema": (_ant.get("ultimo_sistema") or {})}
    privado = {"marcas": privado_marcas, "termico": est.get("termico", ""),
               "erros_semana": sorted(erros_todos, key=lambda e: -e[1])[:12]}
    return {"publico": limpar(publico), "privado": limpar(privado)}


# ───────────────────────────── envio ─────────────────────────────

class Site:
    def __init__(self, url: str, token: str):
        import requests
        self.url = url.rstrip("/")
        self.s = requests.Session()
        self.s.headers.update({"Authorization": f"Bearer {token}", "User-Agent": "pinoquio-agente/2"})

    def _post(self, caminho: str, **kw) -> dict:
        r = self.s.post(f"{self.url}{caminho}", timeout=20, **kw)
        r.raise_for_status()
        return r.json()

    def status(self, dados: dict) -> dict:
        return self._post("/api/ingest/status", json=dados)

    def sistema(self, dados: dict) -> dict:
        return self._post("/api/ingest/sistema", json=dados)

    def tela(self, jpeg: bytes) -> dict:
        return self._post("/api/ingest/tela", data=jpeg, headers={"Content-Type": "image/jpeg"})

    def capa(self, cid: str, jpeg: bytes) -> dict:
        return self._post(f"/api/ingest/capa/{cid}", data=jpeg, headers={"Content-Type": "image/jpeg"})

    def capas(self) -> set[str]:
        r = self.s.get(f"{self.url}/api/ingest/capas", timeout=20)
        r.raise_for_status()
        return set(r.json().get("ids", []))

    def pedido(self) -> bool:
        r = self.s.get(f"{self.url}/api/ingest/pedido", timeout=10)
        r.raise_for_status()
        return bool(r.json().get("tela"))


def capturar_tela() -> bytes | None:
    """A tela do celular em JPEG pequeno (adb screencap; não toca em nada, não usa a trava)."""
    import adbutils
    from PIL import Image
    d = adbutils.adb.device(serial=os.environ.get("CELULAR_SERIAL") or None)
    img = d.screenshot()
    if not isinstance(img, Image.Image):
        return None
    img = img.convert("RGB")
    if img.width > LARGURA_TELA:
        img = img.resize((LARGURA_TELA, round(img.height * LARGURA_TELA / img.width)), Image.LANCZOS)
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=60, optimize=True)
    return buf.getvalue()


def sincronizar_capas(site: Site) -> int:
    """Manda as capas que o site ainda não tem (no máximo CAPAS_POR_VEZ por rodada)."""
    faltam = [c for c in _capas if c not in site.capas()][:CAPAS_POR_VEZ]
    for cid in faltam:
        site.capa(cid, miniatura(_capas[cid]))
    return len(faltam)


def fila_uma_vez() -> None:
    """Uma consulta do `piloto --status` das marcas ativas, com prioridade baixa."""
    for nome, arq_cfg, cmd, cwd in servidor.MARCAS:
        redes = (servidor._cfg(arq_cfg).get("publicacao") or {}).get("redes") or {}
        if not any(r.get("ativo", True) is not False and r.get("conta") for r in redes.values()):
            continue
        try:
            r = subprocess.run(["nice", "-n", "15", *cmd], cwd=cwd, capture_output=True, text=True, timeout=60)
            servidor._fila[nome] = {"linhas": [l.strip() for l in r.stdout.splitlines() if l.strip()],
                                    "em": datetime.now().strftime("%H:%M:%S")}
        except Exception:
            pass


def _fila_loop() -> None:
    while True:
        fila_uma_vez()
        time.sleep(INTERVALO_FILA)


def rodar(site: Site) -> None:
    threading.Thread(target=_fila_loop, daemon=True).start()
    t_status = t_sis = t_cel = t_capas = 0.0
    vivo = tela = False
    falhas = 0
    while True:
        agora = time.monotonic()
        try:
            fez = False
            if agora >= t_sis:
                s = sistema(vivo, celular_agora=agora >= t_cel)
                if agora >= t_cel:
                    t_cel = agora + (CEL_VIVO if vivo else CEL_CALMO)
                _ant["ultimo_sistema"] = s["publico"]
                r = site.sistema(s)
                vivo, tela = bool(r.get("vivo")), bool(r.get("tela"))
                t_sis = agora + (PC_VIVO if vivo else PC_CALMO)
                fez = True
            if agora >= t_status:
                r = site.status(montar())
                tela = bool(r.get("tela"))
                t_status = agora + INTERVALO_STATUS
                fez = True
            if agora >= t_capas and _capas:
                n = sincronizar_capas(site)
                if n:
                    log(f"{n} capa(s) enviada(s)")
                t_capas = agora + (60 if n == CAPAS_POR_VEZ else INTERVALO_CAPAS)
            if tela:
                jpeg = capturar_tela()
                if jpeg:
                    tela = bool(site.tela(jpeg).get("tela"))
            elif not fez:
                tela = site.pedido()
            if falhas:
                log("envio de volta ao normal")
            falhas = 0
        except Exception as e:
            falhas += 1
            if falhas in (1, 10) or falhas % 100 == 0:
                log(f"falha ao enviar ({falhas}x): {type(e).__name__}: {str(e)[:160]}")
            time.sleep(min(30, 2 * falhas))
            continue
        time.sleep(INTERVALO_TELA if tela else 3)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--uma-vez", action="store_true", help="um envio de cada e sai")
    ap.add_argument("--mostrar", action="store_true", help="só imprime o JSON (estado e sistema), sem enviar")
    a = ap.parse_args()
    if a.mostrar:
        fila_uma_vez()
        s = sistema(False, True)
        _ant["ultimo_sistema"] = s["publico"]
        print(json.dumps({"sistema": s, "estado": montar()}, ensure_ascii=False, indent=2))
        return 0
    url, token = os.environ.get("PINOQUIO_SITE_URL", ""), os.environ.get("PINOQUIO_SITE_TOKEN", "")
    if not url or len(token) < 24:
        print("✖ falta PINOQUIO_SITE_URL ou PINOQUIO_SITE_TOKEN no .env", file=sys.stderr)
        return 2
    site = Site(url, token)
    if a.uma_vez:
        fila_uma_vez()
        s = sistema(False, True)
        _ant["ultimo_sistema"] = s["publico"]
        print("sistema:", json.dumps(site.sistema(s), ensure_ascii=False))
        print("estado:", json.dumps(site.status(montar()), ensure_ascii=False))
        print("capas enviadas:", sincronizar_capas(site))
        return 0
    log(f"agente do site ligado: {url}")
    rodar(site)
    return 0


if __name__ == "__main__":
    sys.exit(main())
