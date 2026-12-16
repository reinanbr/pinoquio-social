"""Piloto automático — `./eq piloto`: gera e publica sozinho, com o PC ligado em casa.

O timer do systemd (deploy/eqpost-piloto.timer, na raiz do projeto) chama isto a cada 10 minutos. Cada chamada:
  1. acha o post mais antigo que já passou da hora (automacao.horarios) e ainda não saiu em
     todas as redes; atrasados (até automacao.atraso_max_dias) saem primeiro, um por vez — mas
     vídeo nunca publicado só sai até automacao.atraso_novos_dias depois do seu dia (padrão 0: só
     os posts do dia; um atrasado só completa as redes que faltaram);
  2. se ele ainda não foi gerado, gera só ele; depois publica (./eq publicar --data D --post S),
     dentro da janela do dia e com automacao.intervalo_min minutos desde o último post da marca;
  3. sem post da fila vencido, faz um reenvio (vídeo apagado a pedido e subido de novo; ver
     reenviar), se houver e couber;
  4. sem nada para publicar agora, gera com antecedência os posts de hoje e amanhã que faltam.

O celular é um só para todas as marcas: se outra publicação estiver usando o celular, esta
rodada só espera a próxima. Tudo vai para saida/piloto.log.

Outras marcas (invest, ilumitvale, cminme…) usam o mesmo piloto com o próprio publicar.yaml
(./eq --config …/publicar.yaml piloto). Lá, o bloco "marca" diz como gerar um post:
    marca:
      nome: invest
      raiz: ${PINOQUIO}/invest                 # onde rodar o comando
      posts: [mercado, destaque]               # posts do dia, na ordem (casam com automacao.horarios)
      gerar: [python3, -m, investpost, pacote, --data, "{data}", --post, "{post}"]
e o comando deixa {publicacao.pacotes}/<data>_<post>/ com video.mp4 + legendas.json (como o
gpcvsf). O comando sai com código 3 quando não há conteúdo para o post (ex.: fila vazia): o
post é pulado nesse dia.
"""
from __future__ import annotations

import fcntl
import json
import subprocess
import sys
from datetime import date, datetime, time, timedelta
from pathlib import Path

from eqpost import config as cfgmod, termico
from eqpost import publicar

PADRAO = {
    "ativo": True,
    "horarios": ["09:00", "12:30", "18:30", "21:00"],  # 1º, 2º, 3º post do dia e o boletim de domingo
    "janela": ["07:30", "23:30"],                      # fora disso não publica (atrasados esperam)
    "intervalo_min": 20,                               # minutos entre dois posts da marca
    "atraso_max_dias": 3,                              # mais velho que isso não sai mais
    "atraso_novos_dias": 0,                            # vídeo nunca publicado só sai no próprio dia
    "gerar_dias": 2,                                   # hoje + amanhã gerados com antecedência
    "reenvio_intervalo_min": 120,                      # entre dois reenvios na mesma rede
    "reenvio_folga_min": 45,                           # reenvio só longe do próximo horário de post
}
ARQ_TRAVA = cfgmod.RAIZ / ".piloto.lock"
SEM_CONTEUDO = 3  # código de saída do "gerar" de uma marca quando não há o que postar


def marca(cfg: dict) -> dict | None:
    """Bloco "marca" do config (outra marca, com gerador próprio) ou None (phyjs)."""
    m = cfg.get("marca")
    return m if m and m.get("gerar") else None


def trava_do_piloto(cfg: dict) -> Path:
    m = marca(cfg)
    return cfgmod.RAIZ / f".piloto-{m['nome']}.lock" if m else ARQ_TRAVA


def posts_da_marca(cfg: dict, d: date) -> list[str]:
    m = marca(cfg)
    if m:
        dias = m.get("posts_por_dia_da_semana") or {}
        return list(dias.get(str(d.isoweekday())) or m["posts"])
    from eqpost.agenda import posts_do_dia
    from eqpost.conteudo import carregar_todos
    return posts_do_dia(d, cfg, carregar_todos(idioma=cfg["idioma"]))


def _sem_conteudo_arq(cfg: dict) -> Path:
    return cfgmod.resolver(cfg["publicacao"]["pacotes"]) / ".sem_conteudo.json"


def sem_conteudo(cfg: dict) -> set[str]:
    """Posts (data_slot) que o gerador da marca disse não ter conteúdo: o piloto pula."""
    arq = _sem_conteudo_arq(cfg) if marca(cfg) else None
    if not arq or not arq.exists():
        return set()
    hoje = date.today().isoformat()
    return {k for k, v in json.loads(arq.read_text()).items() if v == hoje}


def _anotar_sem_conteudo(cfg: dict, d: date, slot: str) -> None:
    """Vale só pelo dia de hoje: amanhã o piloto tenta de novo (a fila pode ter crescido)."""
    arq = _sem_conteudo_arq(cfg)
    dados = json.loads(arq.read_text()) if arq.exists() else {}
    dados[f"{d.isoformat()}_{slot}"] = date.today().isoformat()
    arq.parent.mkdir(parents=True, exist_ok=True)
    arq.write_text(json.dumps(dados, indent=1))


def gerar_marca(cfg: dict, d: date, slot: str | None) -> int:
    m = marca(cfg)
    slots = [slot] if slot else [s for s in posts_da_marca(cfg, d)
                                 if s not in dict(publicar.posts_gerados(d, cfg))]
    r = 0
    for s in slots:
        cmd = [str(x).replace("{data}", d.isoformat()).replace("{post}", s) for x in m["gerar"]]
        log("→ " + " ".join(cmd))
        r = subprocess.run(cmd, cwd=m.get("raiz") or None).returncode
        if r == SEM_CONTEUDO:
            log(f"  sem conteúdo para {d} {s}: pulado hoje")
            _anotar_sem_conteudo(cfg, d, s)
        elif r != 0:
            return r
    return r


def log(msg: str) -> None:
    print(f"{datetime.now():%Y-%m-%d %H:%M:%S} {msg}", flush=True)


def _hora(s: str) -> time:
    h, m = s.split(":")
    return time(int(h), int(m))


def conf(cfg: dict) -> dict:
    if cfg["publicacao"].get("estado"):  # outra marca, outro histórico de publicações
        publicar.ARQ_ESTADO = cfgmod.resolver(cfg["publicacao"]["estado"])
    return {**PADRAO, **(cfg.get("automacao") or {})}


def celular_livre() -> bool:
    """A trava do celular (a mesma do ./eq publicar das duas marcas) está livre agora?"""
    with open(publicar.ARQ_TRAVA, "a") as f:
        try:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return False
        fcntl.flock(f, fcntl.LOCK_UN)
    return True


def ultimo_post(estado: dict) -> datetime | None:
    vezes = [datetime.fromisoformat(e["publicado_em"]) for e in estado["itens"].values()
             if e.get("publicado_em")]
    return max(vezes) if vezes else None


def redes_ativas(cfg: dict) -> list[str]:
    pub = cfg["publicacao"]
    return [r for r in pub.get("redes") or {} if (pub["redes"][r] or {}).get("ativo", True)]


def _eq(args: list[str], cfg_arg: str | None) -> int:
    cmd = [sys.executable, "-m", "eqpost", *(["--config", cfg_arg] if cfg_arg else []), *args]
    log("→ ./eq " + " ".join(args))
    return subprocess.run(cmd, cwd=cfgmod.RAIZ).returncode


def proximo(cfg: dict, agora: datetime) -> tuple[date, str, int, Path | None] | None:
    """(data, slot, posição, pasta ou None se não gerado) do post mais antigo vencido e pendente."""
    c = conf(cfg)
    horarios = [_hora(h) for h in c["horarios"]]
    pulados = sem_conteudo(cfg)
    redes = redes_ativas(cfg)
    estado = publicar.ler_estado()
    max_tent = int(cfg["publicacao"].get("max_tentativas", 3))
    hoje = agora.date()
    inicio = str(c.get("inicio") or "")  # nada antes desta data (AAAA-MM-DD) entra na fila
    novos_dias = int(c.get("atraso_novos_dias", c["atraso_max_dias"]))
    for k in range(int(c["atraso_max_dias"]), -1, -1):
        d = hoje - timedelta(days=k)
        if inicio and d.isoformat() < inicio:
            continue
        gerados = dict(publicar.posts_gerados(d, cfg))
        for pos, slot in enumerate(posts_da_marca(cfg, d)):
            if datetime.combine(d, horarios[min(pos, len(horarios) - 1)]) > agora:
                break
            pasta = gerados.get(slot)
            if pasta is None and f"{d.isoformat()}_{slot}" in pulados:
                continue
            if pasta is None or publicar.pendente(pasta, redes, estado, max_tent, cfg["publicacao"]):
                # vídeo novo de um dia já vencido não sai mais (só os posts do dia, 3 por marca:
                # pedido de 14/12/2026); um que já saiu em alguma rede ainda completa as outras
                if k > novos_dias and not (pasta and ja_saiu(pasta, estado)):
                    continue
                return d, slot, pos, pasta
    return None


def ja_saiu(pasta: Path, estado: dict) -> bool:
    """O vídeo já foi publicado (ou ficou para conferir) em alguma rede?"""
    return any(k.startswith(f"{pasta.name}:") and e.get("status") in publicar.JA_FOI
               for k, e in estado["itens"].items())


def faltando(cfg: dict, d: date) -> bool:
    gerados = dict(publicar.posts_gerados(d, cfg))
    pulados = sem_conteudo(cfg)
    return any(s not in gerados and f"{d.isoformat()}_{s}" not in pulados for s in posts_da_marca(cfg, d))


def rodar(args, cfg: dict) -> int:
    c = conf(cfg)
    if not c["ativo"]:
        log("piloto desligado (automacao.ativo: false)")
        return 0
    if marca(cfg) and not redes_ativas(cfg):
        log(f"{marca(cfg)['nome']}: nenhuma rede ativa em publicacao.redes (contas ainda não configuradas)")
        return 0
    trava = open(trava_do_piloto(cfg), "w")
    try:
        fcntl.flock(trava, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        log("outra rodada do piloto ainda está trabalhando")
        return 0
    cfg_arg = getattr(args, "config", None)
    agora = datetime.now()
    alvo = proximo(cfg, agora)
    if alvo:
        d, slot, pos, pasta = alvo
        ini, fim = (_hora(h) for h in c["janela"])
        ultimo = ultimo_post(publicar.ler_estado())
        espera = (ultimo + timedelta(minutes=float(c["intervalo_min"])) - agora.astimezone()) if ultimo else None
        if not ini <= agora.time() <= fim:
            log(f"{d} post {pos + 1} ({slot}) está na fila, mas fora da janela {c['janela'][0]}–{c['janela'][1]}")
        elif espera and espera.total_seconds() > 0:
            log(f"{d} post {pos + 1} ({slot}) na fila: intervalo entre posts, faltam {espera.seconds // 60 + 1} min")
        elif not celular_livre():
            log(f"{d} post {pos + 1} ({slot}) na fila: o celular está ocupado com outra publicação")
        elif (falta := termico.descanso_restante(cfg)) > 0:
            log(f"{d} post {pos + 1} ({slot}) na fila: celular descansando, faltam {falta:.0f} min")
        else:
            if pasta is None:
                ok, motivo = termico.pode_renderizar(cfg)
                if not ok:
                    log(f"{d} post {pos + 1} ({slot}) ainda não foi gerado; pausa do PC: {motivo}")
                    return 0
                log(f"{d} post {pos + 1} ({slot}) ainda não foi gerado: gerando agora")
                r = (gerar_marca(cfg, d, slot) if marca(cfg)
                     else _eq(["hoje", "--data", d.isoformat(), "--post", slot], cfg_arg))
                termico.marcar("render")
                if r == SEM_CONTEUDO and marca(cfg):
                    return 0
                if r != 0:
                    log("✖ não deu para gerar; tento de novo na próxima rodada")
                    return 1
            r = _eq(["publicar", "--data", d.isoformat(), "--post", slot], cfg_arg)
            if r == termico.PAUSA:
                log("⏸ publicação em pausa (temperatura/descanso do celular); continua na próxima rodada")
                return 0
            log(f"{'✔' if r == 0 else '✖'} publicar terminou com código {r}")
            return r
    else:
        r = reenviar(cfg, c, agora, cfg_arg)
        if r is not None:
            return r
    if not alvo and not getattr(args, "sem_gerar", False):
        for k in range(int(c["gerar_dias"])):
            d = agora.date() + timedelta(days=k)
            if faltando(cfg, d):
                ok, motivo = termico.pode_renderizar(cfg)
                if not ok:
                    log(f"posts de {d} por gerar; pausa do PC: {motivo}")
                    return 0
                log(f"gerando com antecedência os posts de {d}")
                try:
                    return gerar_marca(cfg, d, None) if marca(cfg) else _eq(["hoje", "--data", d.isoformat()], cfg_arg)
                finally:
                    termico.marcar("render")
    if getattr(args, "verbose", False) and not alvo:
        log("nada a fazer agora")
    return 0


def _proximo_horario(cfg: dict, c: dict, agora: datetime) -> datetime | None:
    """Próximo horário de post de hoje (pela posição de cada post do dia), ou None."""
    horarios = [_hora(h) for h in c["horarios"]]
    hoje = agora.date()
    vezes = [datetime.combine(hoje, horarios[min(pos, len(horarios) - 1)])
             for pos, _slot in enumerate(posts_da_marca(cfg, hoje))]
    return min((t for t in vezes if t > agora), default=None)


def reenviar(cfg: dict, c: dict, agora: datetime, cfg_arg: str | None) -> int | None:
    """Um reenvio (16/12/2026: os 12 Shorts do phyjs apagados do YouTube a pedido e subidos de novo):
    só sem post da fila vencido, dentro da janela, longe do próximo horário (reenvio_folga_min), com
    reenvio_intervalo_min desde o último reenvio da rede e dentro de reenvios_por_dia da rede
    (publicar.fora_da_rede). None = nada a reenviar agora (o piloto segue para gerar)."""
    pub = cfg["publicacao"]
    estado = publicar.ler_estado()
    max_tent = int(pub.get("max_tentativas", 3))
    fila = publicar.reenvios_pendentes(estado, redes_ativas(cfg), max_tent)
    if not fila:
        return None
    ini, fim = (_hora(h) for h in c["janela"])
    if not ini <= agora.time() <= fim:
        return None
    prox = _proximo_horario(cfg, c, agora)
    if prox and prox - agora < timedelta(minutes=float(c["reenvio_folga_min"])):
        log(f"reenvios na fila ({len(fila)}): esperam o post das {prox:%H:%M}")
        return 0
    ultimo = ultimo_post(estado)
    if ultimo and agora.astimezone() < ultimo + timedelta(minutes=float(c["intervalo_min"])):
        return None
    escolhido = None
    for e in fila:
        rede = e["rede"]
        vezes = [datetime.fromisoformat(x["publicado_em"]) for x in estado["itens"].values()
                 if x.get("reenvio") and x.get("rede") == rede and x.get("publicado_em")]
        if vezes and agora.astimezone() < max(vezes) + timedelta(minutes=float(c["reenvio_intervalo_min"])):
            continue
        d = date.fromisoformat(e["data"])
        slot, pasta = next(((s, p) for s, p in publicar.posts_gerados(d, cfg) if p.name == e["pasta"]),
                           (None, None))
        if pasta is None:
            continue
        if publicar.fora_da_rede(pasta, rede, pub, estado, reenvio=True):
            continue
        escolhido = (d, slot, rede, pasta)
        break
    if not escolhido:
        return None
    d, slot, rede, pasta = escolhido
    if not celular_livre():
        log(f"reenvio de {pasta.name} ({rede}) na fila: o celular está ocupado com outra publicação")
        return 0
    if (falta := termico.descanso_restante(cfg)) > 0:
        log(f"reenvio de {pasta.name} ({rede}) na fila: celular descansando, faltam {falta:.0f} min")
        return 0
    log(f"reenvio ({len(fila)} na fila): {pasta.name} → {rede}")
    r = _eq(["publicar", "--data", d.isoformat(), "--post", slot, "--redes", rede, "--reenvio"], cfg_arg)
    if r == termico.PAUSA:
        log("⏸ reenvio em pausa (temperatura/descanso do celular); continua na próxima rodada")
        return 0
    log(f"{'✔' if r == 0 else '✖'} reenvio terminou com código {r}")
    return r


def status(cfg: dict) -> int:
    """Resumo do que o piloto vai fazer (sem fazer nada)."""
    c = conf(cfg)
    agora = datetime.now()
    if marca(cfg):
        ativas = redes_ativas(cfg)
        print(f"marca {marca(cfg)['nome']} · redes: {', '.join(ativas) or 'nenhuma (contas ainda não configuradas)'}")
    print(f"horários: {', '.join(c['horarios'])} · janela {c['janela'][0]}–{c['janela'][1]} · "
          f"intervalo {c['intervalo_min']} min · atrasados até {c['atraso_max_dias']} dia(s)")
    ultimo = ultimo_post(publicar.ler_estado())
    print(f"último post publicado: {ultimo:%d/%m %H:%M}" if ultimo else "nenhum post publicado ainda")
    alvo = proximo(cfg, agora)
    print(f"próximo na fila: {alvo[0]} post {alvo[2] + 1} ({alvo[1]})" + ("" if alvo[3] else " — ainda não gerado")
          if alvo else "nada vencido na fila agora")
    fila = publicar.reenvios_pendentes(publicar.ler_estado(), redes_ativas(cfg),
                                       int(cfg["publicacao"].get("max_tentativas", 3)))
    if fila:
        print(f"reenvios na fila: {len(fila)} (" + ", ".join(f"{e['pasta']} → {e['rede']}" for e in fila[:4])
              + (" …" if len(fila) > 4 else "") + ")")
    print("celular: " + ("livre" if celular_livre() else "ocupado (publicação em andamento)"))
    return 0


if __name__ == "__main__":  # pragma: no cover
    print(json.dumps(PADRAO, indent=2))
