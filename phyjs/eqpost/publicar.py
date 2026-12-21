"""Publica os posts do dia nas redes pelos apps de um celular Android (ADB) — `./eq publicar`.

Cada chamada publica UM post: o de --post, ou o próximo post do dia (na ordem de agenda.posts)
que ainda não saiu em todas as redes. Com 3 posts por dia, rode 3 vezes (manhã, tarde, noite).

Antes de tudo confere a rede do celular: VPN ligada, cobrindo os apps, e internet saindo por um
país fora de publicacao.vpn.paises_bloqueados e diferente de publicacao.vpn.pais_local (saída pelo
país do celular = VPN sem túnel: reconecta pelo app). Depois, para cada rede de publicacao.redes:
  1. abre o app, confere a conta ativa e troca para a conta configurada se precisar
     (nunca publica sem confirmar a conta);
  2. copia o vídeo para a galeria do celular e abre-o no app pelo "Compartilhar";
  3. segue os passos do app (eqpost/apps_celular.py): avançar, legenda, publicar;
  4. anota o resultado em publicacoes.json.
"""
from __future__ import annotations

import fcntl
import hashlib
import json
import os
import random
import re
import subprocess
import time
import unicodedata
from datetime import date, datetime, timedelta
from pathlib import Path

from eqpost import apps_celular, termico
from eqpost.agenda import carregar_estado
from eqpost.celular import Celular, Falha, SemCelular, casa, conectar, log, pausa
from eqpost.config import RAIZ, resolver

ARQ_ESTADO = RAIZ / "publicacoes.json"   # trocado por publicacao.estado (outra marca, outro histórico)
ARQ_PIN = RAIZ / ".pin_celular"
ARQ_TRAVA = RAIZ / ".publicar.lock"      # sempre o mesmo: um celular, uma publicação por vez
JA_FOI = ("publicado", "verificar")  # nunca publica de novo
# "pulado": a rede tem limite por dia (publicacao.redes.<rede>.max_por_dia) e o vídeo não foi
# para ela; não conta como publicado, mas também não fica pendente
RESOLVIDO = (*JA_FOI, "pulado")
# "reenviar" (16/12/2026): a versão que estava na rede foi apagada a pedido (o YouTube do phyjs tinha 9
# Shorts parados no limite diário de envios e 3 bloqueados por direitos autorais) e o vídeo sobe de
# novo. O item leva "reenvio": true e sai da fila normal: o piloto reenvia aos poucos, nas folgas
# entre os posts do dia, até publicacao.redes.<rede>.reenvios_por_dia por dia (piloto.reenviar).
ST_REENVIAR = "reenviar"


# ───────────────────────────── estado ─────────────────────────────

def ler_estado() -> dict:
    if ARQ_ESTADO.exists():
        return json.loads(ARQ_ESTADO.read_text(encoding="utf-8"))
    return {"itens": {}}


def gravar_estado(estado: dict) -> None:
    tmp = ARQ_ESTADO.with_suffix(".tmp")
    tmp.write_text(json.dumps(estado, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(ARQ_ESTADO)


def anotar(estado: dict, chave: str, **campos) -> None:
    estado["itens"].setdefault(chave, {"tentativas": 0}).update(campos)
    gravar_estado(estado)


def agora() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


# ───────────────────────────── vídeo e textos ─────────────────────────────

def pacotes_externos(data: date, pasta: Path) -> list[tuple[str, Path]]:
    """[(slot, pasta)] de pacotes prontos de outro projeto: {pasta}/{data}_*/ com video.mp4 e
    legendas.json (este com "slot" e "ordem"), na ordem de publicação."""
    achados = []
    for d in sorted(pasta.glob(f"{data.isoformat()}_*")):
        leg = d / "legendas.json"
        if not (d / "video.mp4").exists() or not leg.exists():
            continue
        meta = json.loads(leg.read_text(encoding="utf-8"))
        achados.append((meta.get("ordem", 99), meta.get("slot") or d.name.split("_", 1)[-1], d))
    achados.sort(key=lambda a: (a[0], a[2].name))
    return [(slot, d) for _, slot, d in achados]


def posts_gerados(data: date, cfg: dict) -> list[tuple[str, Path]]:
    """[(slot, pasta)] dos posts já gerados da data (estado.json), na ordem de publicação."""
    if cfg["publicacao"].get("pacotes"):
        return pacotes_externos(data, resolver(cfg["publicacao"]["pacotes"]))
    from eqpost.agenda import posts_do_dia
    ordem = posts_do_dia(data, cfg)
    regs = [r for r in carregar_estado()["historico"]
            if r["data"] == data.isoformat() and (resolver(r["pasta"]) / "video.mp4").exists()]
    regs.sort(key=lambda r: ordem.index(r.get("slot")) if r.get("slot") in ordem else 99)
    return [(r.get("slot") or "?", resolver(r["pasta"])) for r in regs]


def redes_do_pacote(pasta: Path, redes: list[str]) -> list[str]:
    """Redes em que este vídeo pode sair: o pacote pode restringir (legendas.json → "redes",
    ex.: ["instagram"] para um vídeo que só cabe lá)."""
    try:
        so = json.loads((pasta / "legendas.json").read_text(encoding="utf-8")).get("redes")
    except (OSError, ValueError, AttributeError):
        so = None
    return [r for r in redes if r in so] if so else list(redes)


# Recusa do app: o envio terminou em "Não postado"/"Tentar novamente", ou o perfil não ganhou o post.
# Foi o que o Instagram do phyjs fez de 23:32 de 13/12 a 03:15 de 14/12/2026 (4 tentativas, todas recusadas).
RECUSA = re.compile(r"(o app mostrou '.+' depois de publicar|o perfil continuou com)")


def data_do_video(pasta: Path) -> date | None:
    try:
        return date.fromisoformat(pasta.name[:10])
    except ValueError:
        return None


def ultima_recusa(estado: dict, rede: str) -> datetime | None:
    """Quando a rede recusou um envio pela última vez, se não saiu nenhum post nela depois disso."""
    recusas, saidas = [], []
    for e in estado["itens"].values():
        if e.get("rede") != rede or not e.get("publicado_em"):
            continue
        quando = datetime.fromisoformat(e["publicado_em"])
        if e.get("status") == "publicado":
            saidas.append(quando)
        elif e.get("status") == "verificar" and (e.get("recusado") or RECUSA.search(str(e.get("ultimo_erro") or ""))):
            recusas.append(quando)
    if not recusas or (saidas and max(saidas) > max(recusas)):
        return None
    return max(recusas)


def publicados_hoje(estado: dict, rede: str, reenvio: bool) -> int:
    """Quantos saíram hoje nesta rede: só os posts normais, ou só os reenvios."""
    hoje_iso = date.today().isoformat()
    return sum(1 for x in estado["itens"].values()
               if x.get("rede") == rede and x.get("status") == "publicado"
               and bool(x.get("reenvio")) == reenvio
               and str(x.get("publicado_em") or "").startswith(hoje_iso))


def fora_da_rede(pasta: Path, rede: str, pub: dict, estado: dict,
                 reenvio: bool = False) -> tuple[str, bool] | None:
    """(motivo, definitivo) para este vídeo não ir para esta rede agora, pelas regras da rede em
    publicacao.redes.<rede>; definitivo = não vai mais (fica "pulado"); senão, só não vai por enquanto.

    atraso_max_dias: N → a rede só recebe vídeos de até N dias (0 = só os do dia). 14/12/2026: o
      Instagram do phyjs volta só com os vídeos novos, sem a fila dos dias em que ficou fora.
    pausa_apos_recusa_h: H → depois de uma recusa, a rede descansa H horas (o 1º post que sair
      encerra a pausa). 14/12/2026: depois da 1ª recusa da madrugada vieram mais 3 tentativas em 2 h,
      todas recusadas; o bloqueio só passou de manhã.
    reenvios_por_dia: N → reenvios (vídeo apagado a pedido e subido de novo) por dia, fora do
      max_por_dia dos posts normais; um reenvio que não cabe hoje espera o dia seguinte (nunca "pulado")."""
    conf = (pub.get("redes") or {}).get(rede) or {}
    limite, d = conf.get("atraso_max_dias"), data_do_video(pasta)
    if not reenvio and limite is not None and d and (date.today() - d).days > int(limite):
        return f"vídeo de {d:%d/%m}: {rede} só recebe vídeos de até {limite} dia(s)", True
    if reenvio:
        por_dia = int(conf.get("reenvios_por_dia", 1))
        ja_hoje = publicados_hoje(estado, rede, reenvio=True)
        if ja_hoje >= por_dia:
            return f"reenvios: limite de {por_dia} por dia ({ja_hoje} hoje); continua amanhã", False
    # limite por dia (14/12/2026: Instagram do phyjs com 1 por dia depois do bloqueio de envios): o 1º
    # vídeo do dia vai; os outros não vão para essa rede, nem depois. Só conta o que saiu de verdade:
    # "verificar" de um envio recusado não ocupa a vaga do dia; reenvios têm a cota deles
    por_dia = None if reenvio else conf.get("max_por_dia")
    if por_dia:
        ja_hoje = publicados_hoje(estado, rede, reenvio=False)
        if ja_hoje >= int(por_dia):
            return f"limite de {por_dia} por dia ({ja_hoje} hoje)", True
    horas = conf.get("pausa_apos_recusa_h")
    recusa = ultima_recusa(estado, rede) if horas else None
    if recusa:
        volta = recusa + timedelta(hours=float(horas))
        if datetime.now().astimezone() < volta:
            return (f"{rede} recusou um envio em {recusa:%d/%m %H:%M}; pausa de {horas} h, "
                    f"volta depois de {volta:%d/%m %H:%M}"), False
    return None


def pendente(pasta: Path, redes: list[str], estado: dict, max_tent: int, pub: dict | None = None) -> bool:
    """Ainda falta publicar este vídeo em alguma rede (sem ter esgotado as tentativas)? Com `pub`,
    uma rede que não recebe este vídeo agora (fora_da_rede) não conta. Reenvio não conta: ele tem
    a fila dele (reenvios_pendentes)."""
    for rede in redes_do_pacote(pasta, redes):
        e = estado["itens"].get(f"{pasta.name}:{rede}", {})
        if e.get("reenvio"):
            continue
        if e.get("status") not in RESOLVIDO and e.get("tentativas", 0) < max_tent:
            if pub and fora_da_rede(pasta, rede, pub, estado):
                continue
            return True
    return False


def reenvios_pendentes(estado: dict, redes: list[str], max_tent: int) -> list[dict]:
    """Itens com reenvio pedido que ainda não subiram (nem esgotaram as tentativas), do vídeo mais
    antigo para o mais novo."""
    itens = [e for k, e in estado["itens"].items()
             if e.get("reenvio") and "#" not in k and e.get("rede") in redes
             and e.get("status") in (ST_REENVIAR, "erro") and e.get("tentativas", 0) < max_tent]
    return sorted(itens, key=lambda e: (e.get("data") or "", e.get("pasta") or ""))


def escolher_post(gerados: list[tuple[str, Path]], post: str | None, redes: list[str],
                  cfg: dict) -> tuple[str | None, Path | None, str]:
    """(slot, pasta, motivo): o post pedido (nome ou número 1, 2, 3…) ou o próximo pendente."""
    if post:
        for n, (slot, pasta) in enumerate(gerados, 1):
            if post in (slot, str(n)):
                return slot, pasta, ""
        nomes = ", ".join(f"{n}={slot}" for n, (slot, _) in enumerate(gerados, 1)) or "nenhum gerado"
        return None, None, f"o post '{post}' não foi gerado para essa data (gerados: {nomes})"
    if not gerados:
        return None, None, "não há posts gerados para essa data (rode ./eq hoje, ou use --pasta)"
    estado = ler_estado()
    max_tent = int(cfg["publicacao"].get("max_tentativas", 3))
    for slot, pasta in gerados:
        if pendente(pasta, redes, estado, max_tent, cfg["publicacao"]):
            return slot, pasta, ""
    return None, None, f"os {len(gerados)} posts gerados para essa data já foram publicados (ou esgotaram as tentativas)"


def caber(legenda: str, limite: int) -> str:
    """Legenda dentro do limite do campo do app. Encurta o parágrafo mais longo, como na geração
    das legendas; as hashtags (último parágrafo, só #tags) ficam inteiras. Reserva 2 caracteres
    para o espaço que escrever() põe depois de uma #hashtag final."""
    if len(legenda) <= limite - 2:
        return legenda
    from eqpost.legendas import _montar
    blocos = [b.strip() for b in legenda.strip().split("\n\n") if b.strip()]
    tags = blocos.pop().split() if blocos and all(t.startswith("#") for t in blocos[-1].split()) else []
    return _montar(blocos, tags, limite - 2)


def textos_da_rede(pasta: Path, rede: str, sem_musica: bool = False, credito_cc: str | None = None) -> dict:
    from eqpost.trilha_cc import BLOCO_MUSICA, trocar_credito
    legendas = json.loads((pasta / "legendas.json").read_text(encoding="utf-8"))
    valor = legendas[rede]
    if isinstance(valor, dict):  # YouTube: título + descrição
        textos = {"legenda": valor["descricao"], "titulo": valor["titulo"]}
    else:
        textos = {"legenda": valor, "titulo": valor.strip().splitlines()[0][:100]}
    if credito_cc:   # trilha Creative Commons (trilha_cc.py): o crédito dela no lugar do da trilha do arquivo
        textos["legenda"] = trocar_credito(textos["legenda"], credito_cc)
    elif sem_musica:   # vídeo silencioso: sem o crédito "Música: …" (o parágrafo some inteiro; o
        # gpcvsf escreve "🎵 Música: …", por isso o BLOCO_MUSICA aceita um símbolo na frente)
        blocos = [b for b in textos["legenda"].split("\n\n") if not BLOCO_MUSICA.match(b.strip())]
        textos["legenda"] = "\n\n".join(blocos)
    return textos


# ───────────────────────────── passos ─────────────────────────────

def preencher(obj, conta: str, nome: str, chave: str | None = None):
    """Troca {conta} e {nome} nos passos: escapados para regex, menos no campo 'nome' (rótulo)."""
    if isinstance(obj, str):
        bruto = chave == "nome"
        return (obj.replace("{conta}", conta if bruto else re.escape(conta))
                   .replace("{nome}", nome if bruto else re.escape(nome)))
    if isinstance(obj, list):
        return [preencher(x, conta, nome, chave) for x in obj]
    if isinstance(obj, dict):
        return {k: preencher(v, conta, nome, k) for k, v in obj.items()}
    return obj


def _norm(s: str) -> str:
    """Minúsculas, sem acentos nem pontuação (Göransson == goransson; S.T.A.Y. == stay)."""
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().casefold()
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


def escolher_trilha(trilhas: list, pasta: Path) -> dict | None:
    """Trilha buscada na biblioteca de sons do app (só se publicacao.trilhas estiver ligada): a
    mesma faixa embutida no vídeo (legendas.json → trilha), para todas as redes ouvirem a mesma
    música; sem ela, uma de publicacao.trilhas sorteada pelo nome da pasta."""
    if not trilhas:
        return None
    try:
        embutida = json.loads((pasta / "legendas.json").read_text(encoding="utf-8")).get("trilha")
    except (FileNotFoundError, json.JSONDecodeError):
        embutida = None
    if embutida and embutida.get("titulo") and embutida.get("autor"):
        conhecida = next((t for t in trilhas if _norm(t["titulo"]) == _norm(embutida["titulo"])
                          and _norm(t["autor"]) == _norm(embutida["autor"])), None)
        return conhecida or {"titulo": embutida["titulo"], "autor": embutida["autor"]}
    return random.Random(f"trilha-{pasta.name}").choice(trilhas)


def escolher_som(cel: Celular, som: dict, trilha: dict, avisos: list) -> None:
    """Põe a trilha pela biblioteca de sons do app: abre o seletor, busca "título autor",
    toca nos primeiros resultados até o som escolhido ter o título E o autor esperados, e volta
    ao editor. Levanta Falha se não conseguir."""
    titulo, autor = _norm(trilha["titulo"]), _norm(trilha["autor"])
    busca = trilha.get("busca") or f"{trilha['titulo']} {trilha['autor']}"

    def escolhido() -> tuple[str, str]:
        """(título, autor) da 1ª linha da folha de sons, que é o som escolhido."""
        nos = cel.nos()
        tit = sorted((n for n in nos if cel.achar([som["escolhido"]["titulo"]], [n])), key=lambda n: n["caixa"][1])
        aut = sorted((n for n in nos if cel.achar([som["escolhido"]["autor"]], [n])), key=lambda n: n["caixa"][1])
        return (tit[0]["texto"] if tit else ""), (aut[0]["texto"] if aut else "")

    no = cel.esperar(som["abrir"], 30, avisos)   # 20/12/2026: 15 s foi pouco com o app lento
    if not no:
        raise Falha("o botão de adicionar som não apareceu")
    cel.tocar(no)
    pausa(2.5, 4)
    for indice in range(som.get("tentativas", 3)):
        # 20/12/2026 09:45: depois de trocar de faixa a folha de sons demorou a carregar, e a lupa
        # estava na tela logo depois dos 10 s de espera; agora são 25 s, e a demora vai para o log
        t0 = time.monotonic()
        lupa = cel.esperar(som["pesquisar"], 45, avisos)   # 21/12: medida em 22 s
        if not lupa:
            raise Falha("a busca de sons não apareceu")
        if time.monotonic() - t0 > 8:
            log(f"    a lupa da busca de sons demorou {time.monotonic() - t0:.0f} s para aparecer")
        cel.tocar(lupa)
        pausa(1.5, 2.5)
        # 14/12/2026: o banner "Continuar editando esta publicação?" (de uma edição interrompida)
        # desceu por cima do campo de busca. Só esse aviso é tratado aqui: os comuns ("fechar"…)
        # fechariam a própria folha de sons.
        rascunho = [a for a in avisos if "Continuar editando" in str(a.get("seletor", {}).get("texto", ""))]
        # 19/12/2026 13:13: o campo apareceu logo depois dos 10 s de espera. Medido em 20/12: 9, 13 e
        # 19 s (a página de busca carrega pela VPN). Agora são 35 s.
        t0 = time.monotonic()
        campo = cel.esperar(som["campo"], 50, rascunho)   # 21/12: medido em 29 s
        if campo and time.monotonic() - t0 > 8:
            log(f"    o campo de busca de sons demorou {time.monotonic() - t0:.0f} s para aparecer")
        if not campo and rascunho and cel.fechar_aviso(cel.nos(), rascunho):
            # 19/12/2026: o aviso desceu no fim da espera e cobriu o campo (que some da tela);
            # fechado o aviso, espera o campo mais uma vez
            campo = cel.esperar(som["campo"], 20, rascunho)
        if not campo and cel.teclado_aberto():
            # 20/12/2026 09:10 (e 19/12 13:13): o campo não apareceu na leitura da tela durante a
            # espera, mas estava lá, focado e com o teclado aberto, na captura logo depois. Esconder
            # o teclado (voltar) deixa o campo na tela; aí ele é procurado mais uma vez.
            if cel.pasta_capturas:
                cel.captura(cel.pasta_capturas, "tiktok_som_sem_campo")
            log("    o campo de busca não apareceu na leitura da tela, mas o teclado está aberto: "
                "escondendo o teclado e procurando de novo")
            cel.d.press("back")
            pausa(1, 1.6)
            campo = cel.esperar(som["campo"], 10, rascunho)
        if not campo:
            raise Falha("o campo de busca de sons não apareceu")
        cel.digitar(campo, busca)
        # confere o texto do campo antes de buscar: às vezes ele fica só com uma letra (13/12/2026:
        # resultados "G", "GTA", "G-Eazy" para qualquer faixa) e aí a lista não é da busca
        for _ in range(3):
            pausa(0.8, 1.4)
            atual = next((n["texto"] for n in cel.nos() if cel.achar(som["campo"], [n])), None)
            if atual is not None and _norm(atual) == _norm(busca):
                break
            log(f"    campo de busca com {atual!r} em vez de {busca!r}: escrevendo de novo")
            campo = cel.esperar(som["campo"], 5, []) or campo
            cel.digitar(campo, busca)
        else:
            raise Falha(f"o campo de busca de sons não ficou com '{busca}'")
        cel.shell(["input", "keyevent", "KEYCODE_ENTER"])
        fim = time.monotonic() + 20  # pela VPN a busca às vezes demora
        while True:
            time.sleep(random.uniform(2, 3))
            botoes = cel.botoes_por_cor(*som["resultado_cor"], area=som.get("resultado_area", (0, 0, 1, 1)))
            if len(botoes) > indice or time.monotonic() > fim:
                break
        if indice >= len(botoes):
            raise Falha(f"a busca '{busca}' não trouxe o som")
        antes = escolhido()
        cel.tocar(botoes[indice])
        pausa(2.5, 3.5)
        # 19/12/2026: com o celular quente a folha demora a trocar o som escolhido, e a leitura logo
        # depois do toque vinha vazia ou com o som anterior (18/12: "resultado 1 era 'Happy
        # Birthday'", o som da busca anterior). Espera até 8 s a linha mudar antes de comparar.
        tit, aut = escolhido()
        fim_leitura = time.monotonic() + 8
        while (not (_norm(tit) == titulo and _norm(aut).startswith(autor))
               and (not tit or (tit, aut) == antes) and time.monotonic() < fim_leitura):
            time.sleep(1)
            tit, aut = escolhido()
        if _norm(tit) == titulo and _norm(aut).startswith(autor):
            break
        x1, y1, x2, y2 = botoes[indice]["caixa"]
        x, y = (x1 + x2) // 2, (y1 + y2) // 2
        log(f"    resultado {indice + 1} era '{tit}' ({aut.split('·')[0].strip()}): tentando o próximo "
            f"({len(botoes)} botões; toque em {x},{y})")
        if cel.pasta_capturas:   # 19/12/2026: para entender leituras repetidas do som da manhã
            cel.captura(cel.pasta_capturas, f"tiktok_som_resultado{indice + 1}")
    else:
        raise Falha(f"nenhum dos primeiros resultados era '{trilha['titulo']}' de {trilha['autor']}")
    cel.voltar()  # fecha a folha de sons
    pausa(1, 2)
    topo = cel.esperar([som["confere_editor"]], 8, [])
    if not topo or _norm(topo["texto"]) != titulo:
        raise Falha(f"o editor não mostra a trilha escolhida ({topo and topo['texto']!r})")


ARQ_TRILHAS_APP = "trilhas_no_app.json"   # em saida/.celular/: quantas vezes cada faixa foi achada


def _trilhas_app(cel: Celular) -> tuple[Path | None, dict]:
    """Quantas vezes cada faixa foi achada ou faltou na biblioteca de sons de cada app
    (19/12/2026: no TikTok, S.T.A.Y. foi achada 7 vezes em 8 e No Time for Caution 3 em 9)."""
    if not cel.pasta_capturas:
        return None, {}
    arq = cel.pasta_capturas.parent / ARQ_TRILHAS_APP
    try:
        return arq, json.loads(arq.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return arq, {}


def _anotar_trilha_app(cel: Celular, rede: str, tr: dict, achou: bool) -> None:
    arq, dados = _trilhas_app(cel)
    if arq is None:
        return
    c = dados.setdefault(rede, {}).setdefault(f"{tr['titulo']} — {tr['autor']}", {"achada": 0, "faltou": 0})
    c["achada" if achou else "faltou"] += 1
    try:
        arq.write_text(json.dumps(dados, ensure_ascii=False, indent=1), encoding="utf-8")
    except OSError:
        pass


def _taxa_trilha(dados: dict, rede: str, tr: dict) -> float:
    """Chance de achar a faixa no app, com 1 acerto e 1 falta de partida (faixa nova = 0,5)."""
    c = dados.get(rede, {}).get(f"{tr['titulo']} — {tr['autor']}", {})
    return (c.get("achada", 0) + 1) / (c.get("achada", 0) + c.get("faltou", 0) + 2)


def voltar_ao_editor(cel: Celular, editor: list, som: dict) -> bool:
    """Depois de uma falha na trilha: volta ao editor e diz se ele ficou SEM som (aí dá para
    publicar sem trilha). Se ficou algum outro som (o TikTok aplica um sozinho ao abrir o
    seletor), devolve False."""
    for _ in range(3):
        if cel.achar(editor):
            break
        cel.voltar()
    topo = cel.achar([som["confere_editor"]])
    return bool(cel.achar(editor) and topo and cel.achar([som["sem_som"]], [topo]))


def conferir_rotulo_duracao(cel: Celular, no: dict, passo: dict, esperado: float) -> None:
    """A miniatura da galeria do app traz a duração do vídeo ("0:57"): tem de bater com o arquivo
    (±1,5 s). Se não bate, o app está vendo outro arquivo ou um corte, e nada segue."""
    x1, y1, x2, y2 = no["caixa"]
    rotulos = [n for n in cel.nos() if any(casa(n, s, cel.tela) for s in passo["duracao_rotulo"])
               and x1 <= n["centro"][0] <= x2 and y1 <= n["centro"][1] <= y2]
    m = next((re.search(r"(?:(\d+):)?(\d+):(\d{2})", r["texto"] or r["desc"]) for r in rotulos
              if re.search(r"\d:\d{2}", r["texto"] or r["desc"])), None)
    if not m:
        raise Falha(f"{passo['nome']}: a miniatura não mostra a duração do vídeo")
    visto = int(m.group(1) or 0) * 3600 + int(m.group(2)) * 60 + int(m.group(3))
    if abs(visto - esperado) > 1.5:
        raise Falha(f"{passo['nome']}: a galeria mostra {m.group(0)}, mas o vídeo tem {esperado:.1f} s")
    log(f"    duração na galeria: {m.group(0)} (arquivo: {esperado:.1f} s)")


def rodar(cel: Celular, passos: list, textos: dict, avisos: list, app: dict | None = None):
    """Executa os passos em ordem. Ao chegar num passo 'publicar', para e devolve
    (elemento do botão, passo) sem tocar. Sem passo 'publicar', devolve (None, None)."""
    for p in passos:
        if p.get("voltar"):
            if p.get("ate"):  # volta até a tela que tem estes seletores (no máximo 3 vezes)
                for _ in range(3):
                    if cel.achar(p["ate"]):
                        break
                    cel.voltar()
            else:
                cel.voltar()
            continue
        if p.get("tocar_em"):  # toque numa posição (tela que a acessibilidade não lê), com conferência
            fx, fy = p["tocar_em"]
            w, h = cel.tela
            log(f"    {p['nome']}")
            cel.tocar({"caixa": (int((fx - 0.3) * w), int(fy * h) - 40, int((fx + 0.3) * w), int(fy * h) + 40)})
            pausa(1.5, 2.5)
            if p.get("confere") and not cel.esperar(p["confere"], p.get("espera", 8), []):
                raise Falha(f"{p['nome']}: a tela esperada não abriu")
            continue
        if p.get("tocar_icone"):  # linha achada pelo ícone na captura (a acessibilidade não a lê)
            log(f"    {p['nome']}")
            modelo = RAIZ / "assets" / "celular" / p["tocar_icone"]
            fim = time.time() + p.get("espera_icone", 8)   # a lista/menu pode demorar a abrir
            while (no := cel.icone_na_tela(modelo, p.get("area", (0, 0, 1, 1)))) is None and time.time() < fim:
                pausa(1.0, 1.6)
            if no is None:
                raise Falha(f"{p['nome']}: o ícone {p['tocar_icone']} não apareceu na tela")
            x1, y1, x2, y2 = no["caixa"]
            no["caixa"] = (x1, y1, min(cel.tela[0] - 40, x2 + int(0.5 * cel.tela[0])), y2)  # a linha toda
            cel.tocar(no)
            pausa(1.5, 2.5)
            if p.get("confere") and not cel.esperar(p["confere"], p.get("espera", 8), []):
                raise Falha(f"{p['nome']}: a tela esperada não abriu")
            continue
        if p.get("som"):
            trilha = textos.get("trilha")
            if not trilha or not (app or {}).get("som"):
                continue
            rotulo = f"{trilha['titulo']} — {trilha['autor']}"
            # a faixa do vídeo pode não estar na biblioteca do app: tenta até 3 das conhecidas
            # (publicacao.trilhas), primeiro as do mesmo compositor. A legenda do TikTok não traz
            # crédito de música (o app mostra o som), então nada no texto fica errado.
            # 19/12/2026: entre as reservas, primeiro as do mesmo compositor e, dentro delas, as que o
            # app mais achou até hoje (saida/.celular/trilhas_no_app.json)
            rede = textos.get("rede", "")
            _, achadas = _trilhas_app(cel)
            reservas = sorted((t for t in textos.get("trilhas_reserva") or []
                               if _norm(t["titulo"]) != _norm(trilha["titulo"])),
                              key=lambda t: (_norm(t["autor"]) != _norm(trilha["autor"]),
                                             -_taxa_trilha(achadas, rede, t)))[:3]
            e = None
            for k, tr in enumerate([trilha, *reservas]):
                if k:
                    voltar_ao_editor(cel, p["editor"], app["som"])
                    log(f"    '{rotulo}' não está na biblioteca do app ({e}); tentando "
                        f"'{tr['titulo']} — {tr['autor']}'")
                try:
                    escolher_som(cel, app["som"], tr, avisos)
                    log(f"    trilha: {tr['titulo']} — {tr['autor']}")
                    _anotar_trilha_app(cel, rede, tr, True)
                    e = None
                    break
                except Falha as erro:
                    e = erro
                    if not re.search(r"resultados|não trouxe", str(erro)):
                        break  # falha de tela, não de faixa: outra faixa não resolveria
                    _anotar_trilha_app(cel, rede, tr, False)
            if e is not None:
                if textos.get("trilha_obrigatoria"):  # o vídeo enviado é o mudo: não publica sem som
                    raise Falha(f"trilha '{rotulo}' não encontrada na biblioteca do app ({e}); nada foi "
                                f"publicado. Para subir o vídeo com a trilha embutida: "
                                f"./eq publicar --redes {textos.get('rede', '<rede>')} --trilha-embutida, ou "
                                f"outra faixa da biblioteca: --trilha-app 'No Time for Caution'")
                if not voltar_ao_editor(cel, p["editor"], app["som"]):
                    raise Falha(f"trilha '{rotulo}': {e}; o editor ficou com outro som")
                log(f"    ⚠ sem trilha ({rotulo}: {e}); seguindo com o áudio original")
            continue
        if p.get("rolar"):  # rola a tela para cima até um dos seletores aparecer (na área deles)
            alvos = p.get("tocar") or p.get("ligar")
            w, h = cel.tela
            for _ in range(int(p["rolar"])):
                if cel.achar(alvos):
                    break
                cel.d.swipe(w // 2, int(h * 0.7), w // 2, int(h * 0.4), 0.3)
                pausa(0.8, 1.3)
        if p.get("ligar"):  # interruptor que tem de ficar LIGADO (ex.: ocultar o número de curtidas)
            if cel.esperar(p["ligar"], p.get("espera", 10), avisos) is None:
                raise Falha(f"{p['nome']}: a opção não apareceu na tela")

            def interruptor():
                """O elemento marcável na mesma linha do rótulo (o rótulo em si não é marcável)."""
                nos = cel.nos()
                rotulo = cel.achar(p["ligar"], nos)
                if not rotulo:
                    return None
                cy = (rotulo["caixa"][1] + rotulo["caixa"][3]) / 2
                linha = [n for n in nos if n["marcavel"] and n["caixa"][1] <= cy <= n["caixa"][3]]
                return min(linha, key=lambda n: abs(n["centro"][0] - rotulo["centro"][0])) if linha else None

            chave = interruptor()
            if chave is None:
                raise Falha(f"{p['nome']}: não achei o interruptor")
            if chave["marcado"]:
                log(f"    {p['nome']}: já estava ligado")
            else:
                cel.tocar(chave)
                pausa(1.2, 2.0)
                chave = interruptor()
                if not (chave and chave["marcado"]):
                    raise Falha(f"{p['nome']}: o interruptor não ligou")
                log(f"    {p['nome']}: ligado")
            continue
        seletores = p.get("tocar") or p.get("campo") or p.get("publicar")
        # "sem_avisos": passo dentro de um menu aberto. 15/12/2026, 09:24 (Kwai do phyjs): com o
        # menu ⋮ aberto, o robô "fechou um aviso" (botão laranja + X de uma propaganda dentro do
        # menu) e o toque fechou o menu inteiro; "Configurações" nunca apareceu. Aqui nada é fechado.
        avs = [] if p.get("sem_avisos") else avisos
        if p.get("insistir"):
            # O toque do passo anterior às vezes não pega (editor do Kwai ainda carregando,
            # 13/12/2026): se o botão dele continua na tela e este passo não aparece, toca de novo
            # (no máximo 2 vezes). Só seletores exclusivos da tela anterior: nunca o "Publicar".
            fim, vezes = time.monotonic() + p.get("espera", 20), 0
            while True:
                no = cel.esperar(seletores, min(12, max(1, fim - time.monotonic())), avs)
                if (no is not None and no["habilitado"]) or time.monotonic() >= fim or vezes >= 2:
                    break
                botao_antes = cel.achar(p["insistir"])
                if botao_antes and botao_antes["habilitado"]:
                    vezes += 1
                    log(f"    {p['nome']}: a tela não mudou; tocando de novo no botão anterior")
                    cel.tocar(botao_antes)
                    pausa(1.4, 2.4)
            if no is None or not no["habilitado"]:
                no = cel.esperar(seletores, max(1, fim - time.monotonic()), avs)
        else:
            no = cel.esperar(seletores, p.get("espera", 20), avs)
        if no is None or not no["habilitado"]:
            if p.get("opcional"):
                continue
            raise Falha(f"{p['nome']}: " + ("não apareceu na tela" if no is None else "o botão está desativado"))
        if "tocar" in p:
            log(f"    {p['nome']}")
            if p.get("duracao_rotulo") and textos.get("duracao"):
                conferir_rotulo_duracao(cel, no, p, float(textos["duracao"]))
            cel.tocar(no)
            pausa(1.4, 2.8)
        elif "escrever" in p:
            log(f"    {p['nome']} ({cel.escrever(no, textos[p['escrever']])})")
        elif "publicar" in p:
            log(f"    {p['nome']}")
            return no, p
    return None, None


def preparar_app(cel: Celular, rede: str, conf: dict):
    """(definição do app com {conta}/{nome} preenchidos, pacote instalado, tela de compartilhar)."""
    base = apps_celular.APPS[rede]
    conta = str(conf.get("conta") or "")
    if not conta:
        raise Falha(f"defina a conta de '{rede}' em config.yaml → publicacao.redes.{rede}.conta")
    app = preencher(base, conta, str(conf.get("nome") or conta))
    # "meio: galeria" (padrão do Instagram desde 14/12/2026): abre o vídeo pela galeria do próprio app,
    # sem o "Compartilhar" do Android; "meio: compartilhar" no config volta ao caminho antigo
    if app.get("galeria") and (conf.get("meio") or app.get("meio")) == "galeria":
        app["abrir"] = app["galeria"]
    # "pacote" no config força um app (ex.: a conta só está logada no Kwai Lite)
    pacotes = [conf["pacote"]] if conf.get("pacote") else app["pacotes"]
    pacote = next((p for p in pacotes if cel.instalado(p)), None)
    if not pacote:
        raise Falha(f"app não instalado ({' ou '.join(pacotes)})")
    return app, pacote, cel.tela_de_compartilhar(pacote, app["compartilhar"])


def garantir_conta(cel: Celular, app: dict, pacote: str, aquecer: int = 0) -> str:
    """Abre o app (rolando o feed `aquecer` vezes, como quem abriu para olhar), confere a conta
    ativa e troca se precisar. Devolve 'certa' ou 'trocada'; levanta Falha se não conseguir
    confirmar a conta configurada."""
    conta = app["conta"]
    avisos = app.get("avisos", []) + apps_celular.AVISOS
    trocas = 0
    for tentativa in (1, 2, 3, 4, 5):
        if tentativa >= 4 and not trocas:
            break
        cel.abrir_app(pacote)
        if tentativa == 1 and aquecer > 0:
            cel.fechar_aviso(cel.nos(), avisos)
            log(f"    olhando o feed ({aquecer} deslizes)")
            cel.aquecer(aquecer, pacote)
        try:
            rodar(cel, conta["ver"], {}, avisos)
        except Falha as e:
            # 14/12/2026 (globo do gpcvsf): no olhar do feed, o TikTok abriu o menu de um vídeo
            # ("Baixar / Não tenho interesse…") e o Kwai entrou numa live; a aba Perfil ficou escondida
            # e o post não saiu. Voltar fecha a folha / sai da live; se nem assim, o app é fechado e
            # aberto de novo (sem rolar o feed).
            log(f"    {e}: voltando para a tela do app")
            for _ in range(2):
                cel.voltar()
                pausa(1.2, 2.0)
            try:
                if cel.em_primeiro_plano() != pacote:
                    cel.abrir_app(pacote)
                    pausa(2, 3)
                rodar(cel, conta["ver"], {}, avisos)
            except Falha:
                log("    ainda sem a tela da conta: fechando o app e abrindo de novo")
                cel.fechar_app(pacote)
                pausa(1.5, 2.5)
                continue
        if cel.esperar(conta["ativa"], 15, avisos):
            return "trocada" if trocas else "certa"
        # 15/12/2026: uma troca que não pegou já não encerra a tentativa: troca mais uma vez; só depois
        # da segunda desiste (a sessão expirada, que nenhuma troca resolve, sai antes: ver "login").
        if trocas >= 2:
            break
        # Só troca de conta se a tela da conta carregou mesmo; senão os passos de "trocar"
        # tocariam em qualquer coisa que estivesse na tela (feed, aviso...).
        if conta.get("perfil") and not cel.achar(conta["perfil"]):
            log("    a tela da conta não carregou: abrindo o app de novo")
            continue
        log("    outra conta ativa: trocando" if not trocas else
            "    a troca não pegou (continua a outra conta): trocando de novo")
        rodar(cel, conta["trocar"], {}, avisos)
        trocas += 1
        pausa(3.5, 5.5)
        if conta.get("login") and cel.achar(conta["login"]):
            # a conta pedida saiu do app (sessão expirada): volta para a que estava ativa e avisa.
            # Trocar de novo não adianta e o robô não faz login (15/12/2026, Kwai do phyjs).
            for _ in range(3):
                if not cel.achar(conta["login"]):
                    break
                cel.voltar()
                pausa(1.5, 2.2)
            raise Falha("a sessão desta conta expirou no app: ao escolhê-la, abriu a tela de login. "
                        "Entre de novo nela pelo celular (o robô não faz login)")
    raise Falha("não deu para confirmar a conta configurada" + (f" (a troca não deu certo, {trocas}×)" if trocas else ""))


ESPERA_ENVIO_MAX = 360   # s a mais, se o app ainda mostrar o envio em andamento
ENVIANDO = re.compile(r"\b(Compartilhando|Publicando|Enviando|Finalizando|Concluindo|Processando|Carregando o "
                      r"(reel|vídeo)|Sharing|Posting|Uploading|Finishing|Processing)\b", re.I)
REENVIAR = [{"texto": r"^(Tentar novamente|Try again|Retry)$"}]
ENVIO_FALHOU = re.compile(r"(Não postado|Not posted|Não foi possível (publicar|compartilhar|enviar)|Falha (ao|no) (publicar|envio)|"
                          r"Tentar novamente|Couldn't (post|share|upload)|Upload failed|Try again)", re.I)


def contar_posts(cel: Celular, app: dict, pacote: str) -> int | None:
    """Número de posts no perfil (app["contador_posts"]), abrindo a aba do perfil; None se não achar."""
    conf = app.get("contador_posts")
    if not conf:
        return None
    try:
        if cel.em_primeiro_plano() != pacote:
            cel.abrir_app(pacote)
            pausa(2, 3)
        for _ in range(3):
            no = cel.achar(conf["campo"])
            if no:
                m = re.search(r"(\d[\d.,]*)", f"{no['desc']} {no['texto']}")
                return int(re.sub(r"[.,]", "", m.group(1))) if m else None
            aba = cel.achar(conf["aba"])
            if aba:
                cel.tocar(aba)
            pausa(2, 3)
    except Exception:
        return None
    return None


def _miniaturas_visiveis(cel: Celular, conf: dict) -> tuple[list[dict], int]:
    """(miniaturas de reel do perfil, de cima para baixo, da esquerda para a direita; y onde começa a
    barra flutuante do app). A miniatura de "Rascunhos" tem outro id e não entra."""
    nos = cel.nos()
    reels = [n for n in nos if any(casa(n, s, cel.tela) for s in conf["reel"])]
    reels.sort(key=lambda n: (n["centro"][1], n["centro"][0]))
    barras = [n["caixa"][1] for n in nos if re.search(r"(^|/)tab_bar$", n.get("id") or "")
              and n["caixa"][1] > cel.tela[1] * 0.5]
    return reels, min(barras) if barras else int(cel.tela[1] * 0.87)


def assistir_publicado(cel: Celular, app: dict, pacote: str, video: Path, capturas: Path,
                       rede: str) -> tuple[str, str] | None:
    """Abre o reel recém-publicado no perfil e assiste comparando com o arquivo enviado.
    Devolve ("verificar", motivo) se saiu cortado, ou None (inteiro, ou rede sem essa conferência)."""
    from eqpost import conferir
    conf = app.get("assistir_publicado")
    if not conf:
        return None
    motivo = "não achei o reel no perfil"
    for indice in range(3):     # reels fixados vêm antes do mais novo: tenta os 3 primeiros
        try:
            cel.abrir_app(pacote)
            pausa(2, 3)
            for chave in ("perfil", "aba"):
                no = cel.esperar(conf[chave], 15, app.get("avisos", []) + apps_celular.AVISOS)
                if not no:
                    raise Falha(f"não achei {chave} para assistir ao reel")
                cel.tocar(no)
                pausa(2, 3)
            reels, topo_barra = _miniaturas_visiveis(cel, conf)
            # 15/12/2026, 10:42 (globo do gpcvsf): nenhuma miniatura na árvore. Logo depois de postar
            # o topo do perfil cresce e a fileira de reels pode sair inteira da tela: rola uma vez
            # antes de desistir; se nem assim, guarda a tela para ver o que havia no lugar.
            if len(reels) <= indice:
                cel.deslizar(random.uniform(0.45, 0.55), 0.72, random.uniform(0.45, 0.55), 0.38,
                             random.uniform(0.35, 0.55))
                pausa(1.2, 1.8)
                reels, topo_barra = _miniaturas_visiveis(cel, conf)
            if len(reels) <= indice:
                if indice == 0:   # com indice > 0 o motivo da miniatura anterior é o que vale (15/12, 15:44)
                    c = cel.captura(capturas, f"{rede}_sem_reel")
                    motivo = f"não achei o reel no perfil, nem rolando (tela em {c.with_suffix('.png')})"
                break
            # 14/12/2026: o toque seco (d.click) parou de abrir o reel: a tela ficava no perfil, e a
            # conferência gravava o perfil ("o vídeo na tela não foi reconhecido", gpcvsf 10:43). O
            # toque humano (120–270 ms, desde 6e486b0 nunca vira toque longo) abre. Só na parte de
            # cima da miniatura: a barra flutuante do app cobre o pé dela. Se não abrir, mais uma vez.
            # 14/12/2026, 15:52 (Rio Doce): nenhum dos 3 toques abriu. A fileira de miniaturas fica no
            # pé do perfil (y≈1578 numa tela de 2340) e a barra flutuante (tab_bar) começa em y≈2047:
            # se o topo do perfil cresce (aviso de post compartilhado, nota, banner), a fileira inteira
            # desce para trás da barra e o toque cai nela. Agora o alvo é só a parte visível acima da
            # barra; se sobrar pouco, o perfil rola para cima antes de tocar.
            x1, y1, x2, y2 = reels[indice]["caixa"]
            if min(y2, topo_barra) - y1 < 220:
                cel.deslizar(random.uniform(0.45, 0.55), 0.72, random.uniform(0.45, 0.55), 0.38,
                             random.uniform(0.35, 0.55))
                pausa(1.2, 1.8)
                reels, topo_barra = _miniaturas_visiveis(cel, conf)
                if len(reels) <= indice:
                    if indice == 0:
                        c = cel.captura(capturas, f"{rede}_sem_reel")
                        motivo = f"o reel sumiu da tela depois de rolar o perfil (tela em {c.with_suffix('.png')})"
                    break
                x1, y1, x2, y2 = reels[indice]["caixa"]
            baixo = min(y1 + int((y2 - y1) * 0.6), topo_barra - 30)
            alvo = {**reels[indice], "caixa": (x1, y1, x2, max(baixo, y1 + 40))}
            for _ in range(2):
                cel.tocar(alvo)
                pausa(2, 2.5)
                if not cel.achar(conf["aba"]):
                    break
            else:
                motivo = (f"o toque na miniatura não abriu o reel (miniatura y {y1}–{y2}, "
                          f"barra do app em y {topo_barra})")
                continue
            res = conferir.assistir(cel, video, log=log)
        except Exception as e:   # o post já saiu: um erro aqui não pode virar "erro" (o piloto postaria de novo)
            motivo = str(e)[:200]
            break
        finally:
            try:
                cel.voltar()
            except Exception:
                pass
        if res["resultado"] == "completo":
            log(f"    {rede}: o reel publicado toca inteiro ({res.get('maximo_visto')} s de {res['duracao_arquivo']} s)")
            return None
        if res["resultado"] == "cortado":
            c = cel.captura(capturas, f"{rede}_cortado")
            return "verificar", f"o reel publicado está cortado: {res['motivo']} (tela em {c.with_suffix('.png')})"
        motivo = res.get("motivo", "inconclusivo")
        log(f"    miniatura {indice + 1}: {motivo} (quadros reconhecidos: {res.get('reconhecidas', 0)})")
        if res.get("reconhecidas", 0) >= 4:
            break       # era o nosso vídeo, só não deu para fechar a conta
    log(f"    ⚠ {rede}: não deu para conferir a duração no app ({motivo})")
    return None


def _duracao(video: Path) -> float:
    try:
        r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                            str(video)], capture_output=True, text=True, timeout=60)
        return float(r.stdout.strip())
    except (ValueError, OSError, subprocess.SubprocessError):
        return 60.0


def publicar_rede(cel: Celular, rede: str, app: dict, pacote: str, tela, pasta: Path, pub: dict,
                  ensaio: bool, capturas: Path) -> tuple[str, str]:
    """Devolve (resultado, detalhe); resultado: publicado, verificar, erro ou ensaio_ok."""
    avisos = app.get("avisos", []) + apps_celular.AVISOS
    etapa = "conferir a conta"
    tocou_publicar = False
    posts_antes = None
    try:
        # "aquecimento" do app vence o global: em X e YouTube a rolagem esconde as barras de navegação
        situacao = garantir_conta(cel, app, pacote, random.randint(*app.get("aquecimento", pub.get("aquecimento", [0, 0]))))
        log(f"    conta {'conferida' if situacao == 'certa' else 'trocada e conferida'}")
        posts_antes = None if ensaio else contar_posts(cel, app, pacote)
        etapa = "copiar o vídeo para o celular"
        pela_galeria = bool(app.get("abrir"))
        trilha = None if pub.get("trilha_embutida") else (
            pub.get("trilha_app") or escolher_trilha(pub.get("trilhas") or [], pasta))
        # com trilha da biblioteca do app, sobe a versão sem a música do arquivo (senão mistura)
        local, nome = pasta / "video.mp4", pasta.name
        if trilha and app.get("som") and (pasta / "video_sem_trilha.mp4").exists():
            local, nome = pasta / "video_sem_trilha.mp4", f"{pasta.name}_sem_trilha"
        # 17/12/2026: nas redes com trilha_cc (YouTube), uma faixa Creative Commons no lugar da trilha
        # do arquivo, em qualquer duração, com o crédito que a licença pede (eqpost/trilha_cc.py)
        credito_cc = None
        dir_cc = (pub.get("redes", {}).get(rede) or {}).get("trilha_cc")
        if dir_cc and local.name == "video.mp4":
            from eqpost import trilha_cc
            try:
                local, dados_cc = trilha_cc.preparar(pasta, resolver(dir_cc))
                nome, credito_cc = f"{pasta.name}_cc", trilha_cc.bloco_credito(dados_cc)
                log(f'    trilha Creative Commons: "{dados_cc["titulo"]}", de {dados_cc["autor"]} ({dados_cc["licenca"]})')
            except Exception as e:  # sem a faixa CC, vale a regra de antes (acima de 60 s, sem trilha)
                log(f"    ⚠ trilha Creative Commons: {str(e)[:160]}; segue a regra de antes")
        # 15/12/2026: o YouTube bloqueou ("Bloqueado · Direitos autorais: não é permitido usar conteúdo
        # protegido por direitos autorais em Shorts com mais de 60 segundos") o Hubble (76 s), o Kepler e
        # a Velocidade de Escape, todos com a trilha do Zimmer. Acima do limite da rede, sobe a versão
        # silenciosa (video_sem_trilha.mp4) e a legenda perde a linha "Música: …".
        limite_trilha = (pub.get("redes", {}).get(rede) or {}).get("sem_trilha_acima_s", app.get("sem_trilha_acima_s"))
        sem_musica = False
        if (limite_trilha and local.name == "video.mp4" and (pasta / "video_sem_trilha.mp4").exists()
                and _duracao(local) > float(limite_trilha)):
            local, nome, sem_musica = pasta / "video_sem_trilha.mp4", f"{pasta.name}_sem_trilha", True
            log(f"    vídeo de {_duracao(local):.0f} s, acima de {float(limite_trilha):.0f} s com música protegida "
                f"nesta rede: vai a versão sem a trilha")
        # nome único por render (13/12/2026: o Wien refeito foi por cima do arquivo antigo de mesmo
        # nome e saiu no Instagram com ~16 s de 57): nada no celular reaproveita dados da versão velha
        st = local.stat()
        nome = f"{nome}_{hashlib.sha1(f'{st.st_size}:{st.st_mtime_ns}'.encode()).hexdigest()[:6]}.mp4"
        uri = cel.enviar_video(local, pub["pasta_no_celular"], nome, mais_recente=pela_galeria)
        etapa = "abrir o vídeo no app"
        if cel.liberar_videos(pacote):
            log("    acesso a vídeos (Fotos e vídeos) liberado para o app")
        if pela_galeria:  # o app ignora o "Compartilhar": escolhe o vídeo no álbum dele (o 1º)
            if cel.video_mais_recente() != f"{pub['pasta_no_celular']}/{nome}":
                raise Falha("o vídeo não ficou como o mais recente da galeria")
            cel.abrir_app(pacote)
            rodar(cel, app["abrir"], {"duracao": _duracao(local)}, avisos)
        else:
            cel.d.press("home")  # sem fechar o app: reabrir do zero traz avisos de inicialização
            pausa(1.5, 3.5)
            cel.abrir_no_app(pacote, tela, uri)
        # o 1º passo com seletores diz se o vídeo abriu (o passo "som" traz o do editor)
        primeiro = next(p for p in app["passos"] if not p.get("voltar"))
        abriu = (primeiro.get("editor") or primeiro.get("tocar") or primeiro.get("campo")
                 or primeiro.get("publicar"))
        espera_abrir = max(primeiro.get("espera", 20), 45 if primeiro.get("som") else 0)
        if not pela_galeria and not primeiro.get("opcional") and not cel.esperar(abriu, espera_abrir, avisos):
            log("    o app não abriu o vídeo: compartilhando de novo")
            cel.d.press("home")
            pausa(2, 4)
            cel.abrir_no_app(pacote, tela, uri)
            # 20/12/2026 21:08: depois do 2º compartilhamento o robô seguiu direto e o editor do
            # TikTok só apareceu depois da espera do botão de som. Agora espera o editor de novo.
            if not cel.esperar(abriu, espera_abrir, avisos):
                log("    o app ainda não mostrou o editor depois do 2º compartilhamento")
        etapa = "seguir os passos do app"
        conhecidas = list(pub.get("trilhas") or [])
        random.Random(f"reserva-{pasta.name}").shuffle(conhecidas)
        if trilha:
            conhecidas.sort(key=lambda t: _norm(t["autor"]) != _norm(trilha["autor"]))
        textos = {**textos_da_rede(pasta, rede, sem_musica, credito_cc), "trilha": trilha, "rede": rede, "trilhas_reserva": conhecidas,
                  "trilha_obrigatoria": pub.get("trilha_obrigatoria", True)}
        if app.get("max_legenda") and len(textos["legenda"]) > app["max_legenda"] - 2:
            textos["legenda"] = caber(textos["legenda"], app["max_legenda"])
            log(f"    legenda encurtada para {len(textos['legenda'])} caracteres (limite do app: {app['max_legenda']})")
        no, passo = rodar(cel, app["passos"], textos, avisos, app)
        if no is None:
            raise Falha("os passos deste app (apps_celular.py) não têm um passo 'publicar'")
        if ensaio:
            c = cel.captura(capturas, f"{rede}_ensaio")
            return "ensaio_ok", f"pronto para publicar (tela salva em {c.with_suffix('.png')})"
        tocou_publicar = True
        cel.tocar(no)
        etapa = "confirmar a publicação"
        if passo.get("confirmar"):
            pausa(2, 4)
            confirma = cel.esperar(passo["confirmar"], 10, avisos)
            if confirma and confirma["habilitado"]:
                log(f"    confirmando: '{(confirma['texto'] or confirma['desc'] or confirma['id'])[:50]}'")
                cel.captura(capturas, f"{rede}_confirmar")  # para conferir depois qual folha apareceu
                cel.tocar(confirma)
        # o botão fica desativado enquanto o app processa o envio: espera até 90 s ele sair da tela
        if not cel.sumiu(passo["publicar"], 90):
            raise Falha("o botão de publicar continuou na tela")
        # 13/12/2026: o Wien (57 s) saiu no Instagram com só os primeiros ~16,7 s (dois blocos entre
        # quadros-chave) nas duas vezes: o app ainda estava enviando quando o robô saiu dele, depois de
        # 60 s fixos. A espera agora cresce com a duração do vídeo e só termina quando o app não mostra
        # mais nenhum aviso de envio em andamento (até ESPERA_ENVIO_MAX).
        dur = _duracao(local)
        espera = max(float(pub.get("espera_envio", 60)), float(pub.get("envio_s_por_s", 2.5)) * dur)
        log(f"    enviando (aguardando {espera:.0f} s com o app aberto · vídeo de {dur:.0f} s)")
        cel.esperar_acordado(espera)
        extra, visto, reenvios = 0.0, "", 0
        while extra < ESPERA_ENVIO_MAX:
            texto = " | ".join(f"{n['texto']} {n['desc']}" for n in cel.nos())
            falhou = ENVIO_FALHOU.search(texto)
            # 14/12/2026: o Wien voltou com "Não postado · Tentaremos novamente quando houver uma conexão
            # melhor" (uma queda da VPN). O post continua guardado no app: "Tentar novamente" reenvia
            # o mesmo, sem duplicar. Até 3 vezes, com um respiro antes; depois, conferir no app.
            botao = cel.achar(REENVIAR) if falhou else None
            if botao and reenvios < 3:
                reenvios += 1
                c = cel.captura(capturas, f"{rede}_reenvio{reenvios}")
                log(f"    o app mostrou '{falhou.group(0)}': tocando em 'Tentar novamente' ({reenvios}ª vez; "
                    f"tela em {c.with_suffix('.png')})")
                cel.esperar_acordado(random.uniform(20, 45))
                botao = cel.achar(REENVIAR)
                if botao:
                    cel.tocar(botao)
                cel.esperar_acordado(max(45.0, espera * 0.6))
                continue
            if falhou:
                c = cel.captura(capturas, f"{rede}_envio")
                return "verificar", f"o app mostrou '{falhou.group(0)}' depois de publicar (tela em {c.with_suffix('.png')})"
            m = ENVIANDO.search(texto)
            if not m:
                break
            if m.group(0) != visto:
                visto = m.group(0)
                log(f"    o app ainda mostra '{visto}': esperando terminar")
            cel.esperar_acordado(15)
            extra += 15
        if extra >= ESPERA_ENVIO_MAX:
            c = cel.captura(capturas, f"{rede}_envio")
            return "verificar", f"o envio ainda aparecia em andamento depois de {espera + extra:.0f} s (tela em {c.with_suffix('.png')})"
        if posts_antes is not None:
            depois = None
            for _ in range(4):   # o post pode levar alguns segundos para entrar na contagem
                depois = contar_posts(cel, app, pacote)
                if depois is not None and depois > posts_antes:
                    break
                cel.esperar_acordado(20)
            if depois is None or depois <= posts_antes:
                c = cel.captura(capturas, f"{rede}_sem_post")
                return "verificar", (f"o perfil continuou com {depois} posts (antes: {posts_antes}): o post pode não ter "
                                     f"saído (tela em {c.with_suffix('.png')})")
            log(f"    perfil: {posts_antes} → {depois} posts")
        if not ensaio:
            etapa = "assistir ao post publicado"
            ruim = assistir_publicado(cel, app, pacote, local, capturas, rede)
            if ruim:
                return ruim
        # 15/12/2026: 9 Shorts do phyjs marcados "publicado" nunca saíram ("O limite diário de envios
        # foi alcançado") e 3 foram bloqueados por direitos autorais. Agora o robô procura o Short na
        # aba Shorts do canal logo depois de enviar. O post já saiu do celular: erro aqui não vira "erro".
        if not ensaio and rede == "youtube" and app.get("conferir_canal", True):
            etapa = "conferir o Short no canal"
            try:
                from eqpost import metricas
                ruim = metricas.conferir_youtube_enviado(cel, app, pacote, pasta)
            except Exception as e:
                log(f"    ⚠ youtube: não deu para conferir no canal ({str(e)[:120]})")
                ruim = None
            if ruim:
                return ruim
        return "publicado", ""
    except Exception as e:  # qualquer erro vira registro (com a tela salva)
        c = cel.captura(capturas, f"{rede}_erro")
        detalhe = f"{etapa}: {e} (tela salva em {c.with_suffix('.png')})"
        # 14/12/2026: a Amazônia (gpcvsf) deu "legenda não apareceu" no Instagram, mas o reel tinha subido
        # sem legenda; com o erro contado como tentativa, o piloto ia mandar de novo (post duplicado).
        # Se o perfil ganhou post, vira "verificar" (não tenta de novo).
        if not ensaio and not tocou_publicar and posts_antes is not None:
            try:
                cel.esperar_acordado(20)          # deixa terminar um envio que tenha começado
                cel.fechar_app(pacote)
                depois = contar_posts(cel, app, pacote)
            except Exception:
                depois = None
            if depois is not None and depois > posts_antes:
                return "verificar", (f"{detalhe}; mas o perfil foi de {posts_antes} para {depois} posts: o post saiu, "
                                     "talvez sem legenda: conferir no app")
        return ("verificar" if tocou_publicar else "erro"), detalhe
    finally:
        try:
            if ensaio or not tocou_publicar:
                cel.fechar_app(pacote)  # descarta o que ficou pela metade
            cel.d.press("home")
        except Exception:
            pass


# ───────────────────────────── rede do celular ─────────────────────────────

def checar_rede(cel: Celular, pub: dict, pacotes: dict) -> tuple[list[str], dict, dict | None]:
    """(problemas, info da VPN, país de saída). Sem problemas = pode publicar."""
    problemas = []
    vpn = cel.vpn()
    if not vpn["ativa"]:
        problemas.append("a VPN do celular está desligada")
    else:
        for rede, pacote in pacotes.items():
            uid = cel.uid(pacote)
            if uid is not None and not any(a <= uid <= b for a, b in vpn["faixas"]):
                problemas.append(f"{rede} ({pacote}) está fora da VPN (túnel dividido): inclua o app na VPN")
    pais = cel.pais_de_saida()
    bloqueados = {c.upper() for c in (pub["vpn"].get("paises_bloqueados") or [])}
    if pais is None:
        problemas.append("não deu para descobrir por qual país a internet do celular sai")
    elif pais["codigo"].upper() in bloqueados:
        problemas.append(f"a internet do celular está saindo por {pais['pais']} ({pais['ip']}), "
                         "país bloqueado em publicacao.vpn.paises_bloqueados")
    if sem_tunel(pub, vpn, pais):
        problemas.append(f"a VPN aparece ligada, mas a internet sai por {pais['pais']}, o país do próprio "
                         "celular (publicacao.vpn.pais_local): o túnel não está passando o tráfego")
    return problemas, vpn, pais


def sem_tunel(pub: dict, vpn: dict, pais: dict | None) -> bool:
    """O Android diz "VPN ativa", mas a internet sai pelo país do próprio celular
    (publicacao.vpn.pais_local). Foi assim em 14/12/2026 (o app mostrava "Tap to Connect") e em
    16/12/2026 18:31, quando 3 posts saíram pelo Brasil com a saída escolhida nos EUA."""
    local = str(pub["vpn"].get("pais_local") or "").upper()
    return bool(local and pais and vpn.get("ativa") and str(pais.get("codigo", "")).upper() == local)


def _ler_pin() -> str | None:
    """PIN do celular: PIN_CELULAR no .env da raiz (fora do git). .pin_celular ainda vale, por
    compatibilidade com instalações antigas."""
    from eqpost.config import carregar_env
    carregar_env()
    pin = os.environ.get("PIN_CELULAR") or os.environ.get("EQPOST_PIN_CELULAR")
    if not pin and ARQ_PIN.exists():
        pin = ARQ_PIN.read_text(encoding="utf-8").strip()
    return pin or None


# ───────────────────────────── modos ─────────────────────────────

def diagnostico(cel: Celular, cfg: dict, pub: dict, redes: list[str], gerados: list[tuple[str, Path]],
                data: date) -> int:
    print(f"Celular: {cel.prop('ro.product.model')} (Android {cel.prop('ro.build.version.release')}), "
          f"serial {cel.serial}")
    print(f"Tela: {'BLOQUEADA' if cel.bloqueado() else 'desbloqueada'}"
          f"{' · PIN no .env' if _ler_pin() else ''}")
    chip = cel.prop("gsm.sim.operator.iso-country").upper() or "sem chip"
    print(f"Chip: {chip} · idioma {cel.prop('persist.sys.locale')} · fuso {cel.prop('persist.sys.timezone')}")
    pacotes, apps = {}, {}
    for rede in redes:
        try:
            apps[rede] = preparar_app(cel, rede, pub["redes"][rede])
            pacotes[rede] = apps[rede][1]
        except Falha as e:
            apps[rede] = e
    problemas, vpn, pais = checar_rede(cel, pub, pacotes)
    if vpn["ativa"]:
        cobre = "todos os apps" if vpn["faixas"] == [(0, 99999)] else f"uids {vpn['faixas']}"
        byp = {True: ", contornável pelos apps", False: ", não contornável", None: ""}[vpn["contornavel"]]
        print(f"VPN: ligada ({vpn['pacote'] or '?'}), cobre {cobre}{byp}")
    else:
        print("VPN: DESLIGADA")
    if pais:
        print(f"Internet sai por: {pais['pais']} ({pais['cidade']}) · IP {pais['ip']}")
    print()
    for rede in redes:
        conf = pub["redes"][rede]
        a = apps[rede]
        if isinstance(a, Falha):
            print(f"{rede:<10} ✖ {a}")
            continue
        app, pacote, tela = a
        perms = cel.permissoes_concedidas(pacote)
        local = sorted(p for p in perms if p.startswith("ACCESS_") and "LOCATION" in p)
        videos = "sim" if {"READ_MEDIA_VIDEO", "READ_EXTERNAL_STORAGE"} & perms else "não (o publicar libera)"
        print(f"{rede:<10} {pacote} {cel.versao(pacote)} · conta {conf.get('conta')}"
              + (f" ({conf['nome']})" if conf.get("nome") else ""))
        print(f"{'':<10} compartilhar: {tela.split('/')[-1] if tela else 'nenhuma tela (o Android vai perguntar)'}"
              + f" · vídeos: {videos}"
              + (f" · ⚠ LOCALIZAÇÃO PERMITIDA ({', '.join(local)}): revogue" if local else " · sem localização"))
    print()
    if chip == "BR":
        print("ℹ O chip é brasileiro: a VPN muda o IP, mas o TikTok e o Kwai também usam o país do chip\n"
              "  e o país de cadastro da conta para definir a região. Veja o README (Publicação).")
    estado = ler_estado()
    for n, (slot, pasta) in enumerate(gerados, 1):
        print(f"Post {n} de {data} ({slot}): {pasta.relative_to(RAIZ) if pasta.is_relative_to(RAIZ) else pasta}")
        for rede in redes:
            e = estado["itens"].get(f"{pasta.name}:{rede}", {})
            print(f"  {rede:<10} {e.get('status', 'pendente')}"
                  + (f" em {e['publicado_em']}" if e.get("publicado_em") else "")
                  + (f" — {e['ultimo_erro']}" if e.get("status") == "erro" else ""))
    if not gerados:
        print(f"Posts de {data}: ainda não gerados (./eq hoje)")
    if problemas:
        print("\n✖ Não dá para publicar agora:")
        for p in problemas:
            print(f"  - {p}")
        return 1
    print("\n✔ Rede do celular ok para publicar.")
    return 0


def inspecionar(cel: Celular, capturas: Path) -> int:
    c = cel.captura(capturas, "inspecao")
    app = cel.d.app_current()
    print(f"App: {app.get('package')}  tela: {app.get('activity')}\n")
    for n in cel.nos():
        if not (n["texto"] or n["desc"] or n["id"]):
            continue
        marcas = ("C" if n["clicavel"] else "-") + ("S" if n["selecionado"] else "") + ("" if n["habilitado"] else " (desativado)")
        idc = n["id"].split(":id/")[-1]
        print(f"[{marcas}] {n['classe'].split('.')[-1][:16]:<16} id={idc[:30]:<30} texto={n['texto'][:40]!r:<42} "
              f"desc={n['desc'][:50]!r}  {n['centro']}")
    print(f"\nTela salva em {c.with_suffix('.png')} (e a estrutura em .xml)")
    return 0


def executar(args, cfg: dict) -> int:
    global ARQ_ESTADO
    pub = cfg["publicacao"]
    if pub.get("estado"):
        ARQ_ESTADO = resolver(pub["estado"])
    pub["trilha_embutida"] = getattr(args, "trilha_embutida", False)
    if getattr(args, "trilha_app", None):  # força a faixa da biblioteca do app (título; autor opcional)
        titulo, _, autor = args.trilha_app.partition(" — ")
        conhecida = next((t for t in pub.get("trilhas") or [] if _norm(t["titulo"]) == _norm(titulo)
                          and (not autor or _norm(t["autor"]) == _norm(autor))), None)
        if not conhecida and not autor:
            print(f"✖ --trilha-app '{titulo}' não está em publicacao.trilhas: use 'Título — Autor'")
            return 1
        pub["trilha_app"] = conhecida or {"titulo": titulo.strip(), "autor": autor.strip()}
    todas = list(pub.get("redes") or {})
    redes = [r.strip() for r in args.redes.split(",")] if args.redes else \
        [r for r in todas if (pub["redes"][r] or {}).get("ativo", True)]
    desconhecidas = [r for r in redes if r not in apps_celular.APPS or r not in todas]
    if desconhecidas:
        print(f"✖ rede(s) sem configuração: {', '.join(desconhecidas)} "
              f"(config.yaml → publicacao.redes; apps conhecidos: {', '.join(apps_celular.APPS)})")
        return 2

    data = date.fromisoformat(args.data) if args.data else date.today()
    gerados = posts_gerados(data, cfg)
    motivo = ""
    if args.pasta:
        pasta = resolver(args.pasta)
    else:
        _slot, pasta, motivo = escolher_post(gerados, getattr(args, "post", None), redes, cfg)
    if pasta and not (pasta / "video.mp4").exists():
        print(f"✖ {pasta} não tem video.mp4")
        return 2
    # verificador (13/12/2026): vídeo incompleto ou com conteúdo onde o celular corta não sobe;
    # o pacote reprovado é refeito e conferido de novo antes de pegar o celular
    if (pasta and not (args.inspecionar or args.diagnostico or args.contas)
            and not getattr(args, "sem_verificar", False)):
        from eqpost import verificar
        slot_pasta = next((s for s, p in gerados if p == pasta), getattr(args, "post", None))
        pasta = verificar.garantir(pasta, data, None if args.pasta else slot_pasta, cfg, log)
        if pasta is None:
            return verificar.REPROVADO
        gerados = posts_gerados(data, cfg)
    capturas = resolver(cfg["saida"]["pasta"]) / ".celular" / date.today().isoformat()

    trava = open(ARQ_TRAVA, "w")
    try:
        fcntl.flock(trava, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        print("✖ já há uma publicação rodando (./eq publicar)")
        return 2

    tela_antes = None
    try:
        cel = conectar(args.serial or pub.get("serial"))
        cel.pasta_capturas = capturas
        if args.inspecionar:
            return inspecionar(cel, capturas)
        if args.diagnostico:
            return diagnostico(cel, cfg, pub, redes, gerados, data)

        so_contas = args.contas
        if not so_contas and not pasta:
            print(f"✖ {data}: {motivo}")
            return 2
        # temperatura e descanso do celular (termico.py, 13/12/2026): quente → tela apagada até esfriar
        if not so_contas and not termico.esperar_celular(cel.shell, cfg, log):
            return termico.PAUSA
        tela_antes = cel.manter_acordado()  # restaurado no finally
        cel.acordar(_ler_pin())

        apps = {}
        for rede in redes:
            try:
                apps[rede] = preparar_app(cel, rede, pub["redes"][rede])
            except Falha as e:
                log(f"{rede}: {e}; pulando.")
        exigir = pub["vpn"].get("exigir", True) and not args.ignorar_vpn
        problemas, vpn, pais = checar_rede(cel, pub, {r: a[1] for r, a in apps.items()})
        # VPN desligada: liga pelo app (eEagle VPN, caminho gravado com o usuário em 14/12/2026).
        # "Ligada" sem túnel (saída pelo país do celular): reconecta no mesmo servidor do app.
        religar = pub["vpn"].get("religar", True) and not args.ignorar_vpn
        if religar and (not vpn["ativa"] or sem_tunel(pub, vpn, pais)):
            from eqpost import vpn_app
            if vpn["ativa"]:
                log(f"a VPN aparece ligada, mas a internet sai por {pais['pais']} (sem túnel): "
                    "reconectando pelo app, no mesmo servidor")
            else:
                log("a VPN está desligada: ligando pelo app")
            try:
                vpn_app.reconectar(cel, pub["vpn"].get("pais_local")) if vpn["ativa"] else vpn_app.ligar(cel)
            except Falha as e:
                log(f"✖ não deu para ligar a VPN: {e}")
            problemas, vpn, pais = checar_rede(cel, pub, {r: a[1] for r, a in apps.items()})
        saida = None
        if pais:
            saida = f"{pais['pais']} ({pais['cidade']}) · VPN {'ligada' if vpn['ativa'] else 'DESLIGADA'}"
            log(f"internet do celular sai por {saida}")
        if problemas:
            for p in problemas:
                log(f"✖ {p}")
            if exigir:
                log("nada foi publicado (para ignorar: --ignorar-vpn)")
                return 2

        if so_contas:
            falhas = 0
            for rede, (app, pacote, _tela) in apps.items():
                log(f"{rede}: conferindo a conta {pub['redes'][rede]['conta']}")
                cel.acordar(_ler_pin())
                try:
                    log(f"    conta {'conferida' if garantir_conta(cel, app, pacote) == 'certa' else 'trocada e conferida'}")
                except Falha as e:
                    falhas += 1
                    c = cel.captura(capturas, f"{rede}_conta")
                    log(f"    ✖ {e} (tela salva em {c.with_suffix('.png')})")
                finally:
                    cel.d.press("home")
            return 1 if falhas else 0

        estado = ler_estado()
        if args.refazer_erros:
            for chave, e in estado["itens"].items():
                if chave.startswith(f"{pasta.name}:") and e.get("status") == "erro":
                    e["tentativas"] = 0
            gravar_estado(estado)
        cel.limpar_videos_antigos(pub["pasta_no_celular"])
        max_tent = int(pub.get("max_tentativas", 3))
        posicao = next((f"post {n} de {len(gerados)} ({s}) · " for n, (s, p) in enumerate(gerados, 1)
                        if p == pasta), "")
        log(f"{posicao}vídeo: {pasta.name}{' (ENSAIO: nada será publicado)' if args.ensaio else ''}")
        feitos = falhas = 0
        pausa_termica = False
        permitidas = redes_do_pacote(pasta, list(apps))
        for rede, (app, pacote, tela) in apps.items():
            if rede not in permitidas:
                log(f"{rede}: este vídeo não vai para {rede} (o pacote é só para {', '.join(permitidas) or '—'}); pulando.")
                continue
            chave = f"{pasta.name}:{rede}"
            e = estado["itens"].get(chave, {})
            if not args.ensaio and e.get("status") in JA_FOI:
                log(f"{rede}: já {e['status']} em {e.get('publicado_em', '?')}; pulando.")
                continue
            if not args.ensaio and e.get("status") == "pulado":
                log(f"{rede}: pulado ({e.get('ultimo_erro')}).")
                continue
            reenvio = bool(e.get("reenvio"))
            if reenvio != bool(getattr(args, "reenvio", False)):
                log(f"{rede}: " + ("reenvio pedido: sobe pela fila de reenvios (./eq publicar … --reenvio)"
                                   if reenvio else "não é reenvio; fica para a publicação normal") + "; pulando.")
                continue
            fora = None if args.ensaio else fora_da_rede(pasta, rede, pub, estado, reenvio=reenvio)
            if fora:
                motivo, definitivo = fora
                if definitivo:
                    anotar(estado, chave, data=data.isoformat(), pasta=pasta.name, rede=rede,
                           conta=pub["redes"][rede]["conta"], status="pulado", ultimo_erro=motivo)
                log(f"{rede}: {motivo}; este vídeo {'não vai' if definitivo else 'não vai agora'} para {rede}.")
                continue
            if not args.ensaio and e.get("tentativas", 0) >= max_tent:
                log(f"{rede}: {max_tent} tentativas com erro; ajuste apps_celular.py e use --refazer-erros.")
                falhas += 1
                continue
            if feitos:
                intervalo = random.uniform(*pub.get("pausa_entre_apps", [20, 60]))
                log(f"(pausa de {intervalo:.0f} s entre um app e outro)")
                cel.esperar_acordado(intervalo)
                if not termico.esperar_celular(cel.shell, cfg, log, descanso=False):
                    pausa_termica = True   # as redes que faltam ficam para a próxima rodada (sem contar tentativa)
                    break
            feitos += 1
            cel.acordar(_ler_pin())
            log(f"{rede}: {'ensaio' if args.ensaio else 'publicando'} como {pub['redes'][rede]['conta']}")
            resultado, detalhe = publicar_rede(cel, rede, app, pacote, tela, pasta, pub, args.ensaio, capturas)
            # por onde a internet saía (14/12/2026: sem isso não deu para separar o efeito da VPN do
            # efeito do tempo no bloqueio do Instagram)
            base = {"data": data.isoformat(), "pasta": pasta.name, "rede": rede,
                    "conta": pub["redes"][rede]["conta"], "saida_internet": saida}
            if resultado == "ensaio_ok":
                anotar(estado, chave, **base, ensaio={"em": agora(), "resultado": "ok"})
                log(f"    ensaio ok: {detalhe}")
            elif resultado == "publicado":
                anotar(estado, chave, **base, status="publicado", publicado_em=agora(), ultimo_erro=None)
                log("    ✔ publicado")
            elif resultado == "verificar":
                falhas += 1
                anotar(estado, chave, **base, status="verificar", publicado_em=agora(), ultimo_erro=detalhe,
                       recusado=bool(RECUSA.search(detalhe)))
                log(f"    ⚠ VERIFIQUE NO APP se foi publicado (não será tentado de novo): {detalhe}")
            elif args.ensaio:
                falhas += 1
                anotar(estado, chave, **base, ensaio={"em": agora(), "resultado": detalhe})
                log(f"    ✖ ensaio falhou: {detalhe}")
            else:
                falhas += 1
                tentativas = e.get("tentativas", 0) + 1
                anotar(estado, chave, **base, status="erro", tentativas=tentativas, ultimo_erro=detalhe)
                log(f"    ✖ erro (tentativa {tentativas} de {max_tent}): {detalhe}")
        if feitos and not args.ensaio:
            termico.marcar("celular")   # começa o descanso do celular
        return 1 if falhas else (termico.PAUSA if pausa_termica else 0)
    except SemCelular as e:
        print(f"✖ {e}")
        return 2
    finally:
        if tela_antes is not None:
            try:
                cel.restaurar_tela(tela_antes)
                termico.apagar_tela(cel.shell)   # descanso: tela apagada entre uma publicação e outra
            except Exception:
                pass
        trava.close()
