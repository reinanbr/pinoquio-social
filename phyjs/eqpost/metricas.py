"""Métricas: quantas visualizações cada post teve em cada rede, lidas no perfil do próprio app.

O robô abre o perfil da marca em cada app e lê o número de cada miniatura:

- YouTube: aba Shorts do canal. Cada miniatura traz o título, então o vídeo é achado pelo título,
  e ela também diz se o Short não saiu ("O limite diário de envios foi alcançado") ou se foi
  bloqueado ("Aviso importante": direitos autorais).
- TikTok (tv_play_count), Kwai (count_tv) e Instagram (aba Reels, "Número de visualizações N"):
  as miniaturas não dizem qual vídeo são, então valem pela ordem: a 1ª é o envio mais recente da
  marca naquela rede, a 2ª o anterior, e assim por diante (só os que estão no ar: "publicado" ou
  "verificar"; "apagado" fica de fora). Rascunhos e fixados são pulados.

As leituras vão para metricas.json, ao lado do publicacoes.json da marca, e alimentam o
aprendizado (eqpost/aprendizado.py). O X fica de fora por enquanto: o perfil não mostra as
visualizações na lista.

    ./eq metricas                       # phyjs, todas as redes lidas
    ./eq --config ../gpcvsf/publicar.yaml metricas --redes youtube tiktok
"""
from __future__ import annotations

import json
import random
import re
import time
import unicodedata
from datetime import datetime
from pathlib import Path

from eqpost.celular import Celular, Falha, log, pausa
from eqpost.config import RAIZ

REDES_LIDAS = ("youtube", "tiktok", "kwai", "instagram")
TELAS = 6            # telas de miniaturas lidas por rede (rolando entre elas)

YT_LIMITE = re.compile(r"limite di[aá]rio de envios", re.I)
YT_BLOQUEIO = re.compile(r"Aviso importante|Bloqueado|direitos autorais", re.I)
YT_VIEWS = re.compile(r",\s*((?:[\d.,]+\s*)?(?:mil|mi|bi|K|M)?)\s*visualiza", re.I)
IG_VIEWS = re.compile(r"visualiza\w*\s+([\d.,]+\s*(?:mil|mi|K|M)?)", re.I)


def numero(txt: str | None) -> int | None:
    """'93' → 93; '1.234' → 1234; '1,2 mil' → 1200; 'mil' → 1000; '3,4 mi' → 3400000; '12K' → 12000."""
    if not txt:
        return None
    t = txt.strip().lower().replace("\xa0", " ")
    m = re.match(r"^([\d.,]*)\s*(mil|mi|bi|k|m)?\b", t)
    if not m or (not m.group(1) and not m.group(2)):
        return None
    base, mult = m.group(1), {"mil": 1e3, "k": 1e3, "mi": 1e6, "m": 1e6, "bi": 1e9}.get(m.group(2) or "", 1)
    if not base:
        return int(mult)
    if mult > 1:   # "1,2 mil" / "1.2K": vírgula ou ponto é a casa decimal
        return int(round(float(base.replace(".", ",").replace(",", ".", 1).replace(",", "")) * mult))
    return int(re.sub(r"[.,]", "", base))


def _norm(t: str) -> str:
    t = unicodedata.normalize("NFKD", re.sub(r"#shorts\b", "", t or "", flags=re.I))
    return re.sub(r"[^a-z0-9]+", " ", "".join(c for c in t if not unicodedata.combining(c)).lower()).strip()


# ───────────────────────────── leitura das telas ─────────────────────────────

def _dentro(caixa, ponto) -> bool:
    x1, y1, x2, y2 = caixa
    return x1 <= ponto[0] <= x2 and y1 <= ponto[1] <= y2


def _miniaturas(cel: Celular, rede: str) -> list[dict]:
    """Miniaturas da tela atual, na ordem da grade (linha a linha), sem rascunhos nem fixados."""
    nos = cel.nos()
    alto = cel.tela[1] * 0.9   # a barra de abas do app cobre o pé da tela
    saida = []
    if rede == "youtube":
        for n in nos:
            d = n["desc"]
            if "#shorts" not in d.lower() or n["caixa"][1] > alto:
                continue
            estado = "limite" if YT_LIMITE.search(d) else "bloqueado" if YT_BLOQUEIO.search(d) else "ok"
            m = YT_VIEWS.search(d)
            titulo = d[:d.lower().rfind("#shorts")].strip()
            saida.append({"titulo": titulo, "estado": estado, "views": numero(m.group(1)) if m else None,
                          "caixa": n["caixa"]})
    elif rede == "instagram":
        for n in nos:
            if re.search(r"preview_clip_thumbnail$", n["id"]) and n["caixa"][1] < alto:
                m = IG_VIEWS.search(n["desc"])
                fixado = bool(re.search(r"fixad|pinned", n["desc"], re.I))
                if not fixado:
                    saida.append({"views": numero(m.group(1)) if m else None, "caixa": n["caixa"]})
    else:
        moldura = r"(^|/)(gl6|thumb)$" if rede == "tiktok" else r"(^|/)thumb$"
        contador = r"(^|/)tv_play_count$" if rede == "tiktok" else r"(^|/)count_tv$"
        quadros = [n for n in nos if re.search(moldura, n["id"]) and n["caixa"][1] < alto]
        for q in quadros:
            dentro = [n for n in nos if _dentro(q["caixa"], n["centro"]) and n is not q]
            if any(re.search(r"(^|/)tv_draft$", n["id"]) or re.match(r"^Rascunhos", n["texto"] + n["desc"])
                   for n in dentro):
                continue
            if any(re.match(r"^(Fixado|Pinned)$", n["texto"]) for n in dentro):
                continue
            c = next((n for n in dentro if re.search(contador, n["id"])), None)
            if c is None:
                continue   # miniatura cortada no pé da tela: o número não apareceu
            saida.append({"views": numero(c["texto"]), "caixa": q["caixa"]})
    saida.sort(key=lambda t: (t["caixa"][1] // 40, t["caixa"][0]))
    return saida


def _juntar(lista: list[dict], nova: list[dict], rede: str) -> list[dict]:
    """Junta a tela nova (depois de rolar) à lista, achando onde as duas se sobrepõem: pelo título
    no YouTube; nas outras, pela sequência de números (a tela nova começa no meio da anterior)."""
    if rede == "youtube":
        vistos = {t["titulo"] for t in lista}
        return lista + [t for t in nova if t["titulo"] not in vistos]
    a, b = [t["views"] for t in lista], [t["views"] for t in nova]
    for k in range(max(0, len(a) - len(b)), len(a)):
        m = len(a) - k
        if m >= 2 and a[k:] == b[:m]:
            return lista + nova[m:]
    return lista   # sem sobreposição segura: para aqui (melhor menos dados que dados trocados)


def ler_rede(cel: Celular, app: dict, pacote: str, rede: str, telas: int = TELAS) -> list[dict]:
    """Abre o perfil da marca na rede (a conta já conferida) e lê as miniaturas, rolando."""
    from eqpost import apps_celular
    from eqpost.publicar import rodar
    avisos = app.get("avisos", []) + apps_celular.AVISOS
    cel.abrir_app(pacote)
    pausa(2, 3)
    rodar(cel, app["conta"]["ver"], {}, avisos)
    pausa(2, 3)
    if rede == "youtube":
        canal = [n for n in cel.nos() if n["desc"] == "Ver canal" and n["clicavel"]]
        if not canal:
            raise Falha("não achei 'Ver canal' na aba Você")
        cel.tocar(canal[-1])
        pausa(3, 4)
        cel.esperar([{"id": r"tabs_bar_text_tab_view$"}], 10, avisos)
        shorts = [n for n in cel.nos() if re.search(r"tabs_bar_text_tab_view$", n["id"]) and n["desc"] == "Shorts"]
        if not shorts:
            raise Falha("não achei a aba Shorts do canal")
        cel.tocar(shorts[0])
        pausa(3, 4)
    elif rede == "instagram":
        reels = [n for n in cel.nos() if re.search(r"profile_tab_icon_view$", n["id"]) and n["desc"] == "Reels"]
        if not reels:
            raise Falha("não achei a aba Reels do perfil")
        cel.tocar(reels[0])
        # o perfil recarrega logo depois de abrir a aba e volta ao topo (15/12/2026): espera assentar
        pausa(5, 6.5)
    # 15/12/2026 23:48: o TikTok do gpcvsf, logo depois da troca de conta, ainda não tinha a grade
    # do perfil e a leitura deu 0 miniaturas. Grade vazia: espera e lê de novo; sem nada, salva a tela
    for espera in range(3):
        if _miniaturas(cel, rede):
            break
        if espera == 2:
            log(f"    ⚠ {rede}: o perfil não mostrou nenhuma miniatura "
                f"(tela salva em {cel.captura(RAIZ / 'saida' / '.celular' / datetime.now().date().isoformat(), f'{rede}_metricas_vazio').with_suffix('.png')})")
            return []
        pausa(4, 6)
    lista: list[dict] = []
    for i in range(telas):
        tela = _miniaturas(cel, rede)
        lista = tela if i == 0 else _juntar(lista, tela, rede)
        if i < telas - 1:
            # deslize curto, reto e rápido. 15/12/2026: o deslize "humano" (lento, com curva) que
            # começa em cima de uma miniatura do Instagram não rola a grade (a tela ficava igual, e a
            # leitura parava em 2 reels); o rápido rola ~1 linha e meia, e a tela seguinte repete
            # parte da anterior (é por essa parte repetida que as duas se juntam)
            w, h = cel.tela
            x = int(w * random.uniform(0.42, 0.58))
            cel.d.swipe(x, int(h * 0.80), x + random.randint(-12, 12), int(h * 0.58), random.uniform(0.16, 0.24))
            pausa(1.6, 2.2)
    return lista


# ───────────────────────────── miniatura → vídeo ─────────────────────────────

def titulo_youtube(pasta: Path) -> str | None:
    try:
        d = json.loads((pasta / "legendas.json").read_text(encoding="utf-8"))
        y = d.get("youtube")
        if isinstance(y, dict) and y.get("titulo"):
            return y["titulo"]
        return (pasta / "youtube.txt").read_text(encoding="utf-8").replace("TÍTULO:", "").strip().splitlines()[0]
    except Exception:
        return None


# "verificar" que nunca chegou ao perfil (15/12/2026: Instagram do phyjs com "o perfil continuou com 60
# posts", "Tentar novamente"; a chave "#nao_saiu3"). Esses não ocupam miniatura e ficam fora da ordem.
NAO_SAIU = re.compile(r"(continuou com \d+ posts|Tentar novamente|não saiu|n[aã]o publicou|nao_saiu|"
                      r"registrou como publicado, m)", re.I)


def no_ar(estado: dict, rede: str) -> list[tuple[str, dict]]:
    """Envios da marca nessa rede que estão no ar, do mais novo ao mais velho. Entram também as
    versões com "#" na chave que seguem no ar (ex.: os reels cortados da Wien, 13/12/2026): elas
    ocupam miniatura no perfil, mas o aprendizado não as conta."""
    itens = []
    for k, e in estado["itens"].items():
        if not k.endswith(f":{rede}") or not e.get("publicado_em"):
            continue
        st = e.get("status")
        if st == "publicado" or (st == "verificar" and not NAO_SAIU.search(
                f"{k} {e.get('ultimo_erro') or ''} {e.get('obs') or ''}")):
            itens.append((k, e))
    itens.sort(key=lambda ke: ke[1]["publicado_em"], reverse=True)
    return itens


def mapear(miniaturas: list[dict], estado: dict, rede: str, pacotes: Path) -> dict[str, dict]:
    """{chave do estado: leitura} para as miniaturas lidas."""
    agora = datetime.now().astimezone().isoformat(timespec="seconds")
    itens = no_ar(estado, rede)
    saida: dict[str, dict] = {}
    if rede == "youtube":   # pelo título: vale para todo envio, até os que não saíram
        itens = [(k, e) for k, e in estado["itens"].items() if k.endswith(":youtube") and "#" not in k
                 and e.get("publicado_em") and e.get("status") in ("publicado", "verificar")]
        por_titulo: dict[str, list[dict]] = {}
        for t in miniaturas:
            por_titulo.setdefault(_norm(t["titulo"]), []).append(t)
        for chave, _ in itens:
            tit = titulo_youtube(pacotes / chave.rsplit(":", 1)[0])
            achadas = por_titulo.get(_norm(tit or ""), [])
            if achadas:   # título repetido (reenvio): vale a que está no ar
                t = next((x for x in achadas if x["estado"] == "ok"), achadas[0])
                saida[chave] = {"views": t["views"], "estado": t["estado"], "em": agora, "como": "titulo"}
        return saida
    for (chave, _), t in zip(itens, miniaturas):
        saida[chave] = {"views": t["views"], "em": agora, "como": "ordem"}
    return saida


# ───────────────────────────── gravação ─────────────────────────────

def arquivo(arq_estado: Path) -> Path:
    return arq_estado.with_name("metricas.json")


def ler(arq_estado: Path) -> dict:
    a = arquivo(arq_estado)
    if a.exists():
        try:
            return json.loads(a.read_text(encoding="utf-8"))
        except ValueError:
            pass
    return {"leituras": {}, "historico": []}


def gravar(arq_estado: Path, dados: dict) -> None:
    a = arquivo(arq_estado)
    tmp = a.with_suffix(".tmp")
    tmp.write_text(json.dumps(dados, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(a)


def registrar(arq_estado: Path, leituras: dict[str, dict], rede: str | None = None,
              grade: list[dict] | None = None) -> int:
    dados = ler(arq_estado)
    if rede and grade is not None:   # a grade lida, para conferir a associação depois
        dados.setdefault("grades", {})[rede] = {
            "em": datetime.now().astimezone().isoformat(timespec="seconds"),
            "miniaturas": [{k: v for k, v in t.items() if k != "caixa"} for t in grade]}
    for chave, l in leituras.items():
        dados["leituras"][chave] = l
        dados["historico"].append({"chave": chave, **{k: l[k] for k in ("views", "em") if k in l}})
    dados["historico"] = dados["historico"][-5000:]
    gravar(arq_estado, dados)
    return len(leituras)


def corrigir_youtube(estado: dict, leituras: dict[str, dict]) -> list[str]:
    """Envios que o YouTube não publicou (limite diário) ou bloqueou (direitos autorais) e que
    estão como "publicado" no histórico passam a "verificar", com o motivo. Devolve as chaves."""
    mudou = []
    for chave, l in leituras.items():
        e = estado["itens"].get(chave)
        if not e or e.get("status") != "publicado" or l.get("estado") not in ("limite", "bloqueado"):
            continue
        if l["estado"] == "limite":
            motivo = ("o YouTube não publicou: 'O limite diário de envios foi alcançado' (o Short ficou "
                      "parado no canal). Reenviar depois, à mão")
        else:
            motivo = ("o YouTube bloqueou por direitos autorais: Short com mais de 60 s e música protegida. "
                      "Desde 15/12 vídeos assim sobem sem a trilha")
        e.update(status="verificar", ultimo_erro=motivo, recusado=l["estado"] == "limite",
                 obs=f"conferido no canal em {l['em'][:16].replace('T', ' ')}")
        mudou.append(chave)
    return mudou


def conferir_youtube_enviado(cel: Celular, app: dict, pacote: str, pasta: Path) -> tuple[str, str] | None:
    """Logo depois de publicar no YouTube: acha o Short pelo título na aba Shorts do canal.
    ("verificar", motivo) se o YouTube não publicou ou bloqueou; None se saiu (ou não deu para ver)."""
    tit = titulo_youtube(pasta)
    if not tit:
        return None
    # 16/12/2026: 2 de 8 Shorts (09:32 e 16:13) não apareceram em 2 olhadas com ~25 s de intervalo.
    # Agora são 3 olhadas (a última ~1 min depois); sem achar, o log diz que títulos estavam no topo.
    esperas = [(20, 30), (45, 60)]
    for tentativa in range(len(esperas) + 1):
        try:
            mins = ler_rede(cel, app, pacote, "youtube", telas=1)
        except Exception as e:
            log(f"    ⚠ youtube: não deu para conferir no canal ({str(e)[:120]})")
            return None
        t = next((m for m in mins if _norm(m["titulo"]) == _norm(tit)), None)
        if t is None and tentativa < len(esperas):
            pausa(*esperas[tentativa])   # o Short recém-enviado pode demorar a aparecer na aba
            continue
        if t is None:
            vistos = "; ".join(f"'{m['titulo'][:40]}'" for m in mins[:3]) or "nenhum"
            log(f"    ⚠ youtube: o Short ainda não aparece na aba Shorts do canal (no topo: {vistos})")
            return None
        if t["estado"] == "limite":
            return "verificar", ("o YouTube não publicou: 'O limite diário de envios foi alcançado' "
                                 "(limite diário de envios: o app mostrou 'limite' depois de publicar)")
        if t["estado"] == "bloqueado":
            return "verificar", "o YouTube bloqueou o Short (Aviso importante: direitos autorais)"
        log("    youtube: o Short está no canal")
        return None
    return None


def coletar(cfg: dict, cel: Celular, redes: list[str], arq_estado: Path, pacotes: Path) -> dict:
    """Lê as redes pedidas, grava metricas.json e corrige o histórico do YouTube. Devolve um resumo."""
    from eqpost import publicar
    from eqpost.publicar import preparar_app, garantir_conta
    publicar.ARQ_ESTADO = arq_estado
    pub = cfg["publicacao"]
    resumo = {}
    for rede in redes:
        if rede not in REDES_LIDAS or rede not in (pub.get("redes") or {}):
            continue
        try:
            app, pacote, _ = preparar_app(cel, rede, pub["redes"][rede])
            log(f"{rede}: lendo as visualizações no perfil")
            garantir_conta(cel, app, pacote)
            mins = ler_rede(cel, app, pacote, rede)
        except Exception as e:
            log(f"    ✖ {rede}: {str(e)[:160]}")
            resumo[rede] = f"erro: {str(e)[:120]}"
            continue
        finally:
            try:
                cel.d.press("home")
            except Exception:
                pass
        estado = publicar.ler_estado()
        leituras = mapear(mins, estado, rede, pacotes)
        registrar(arq_estado, leituras, rede, mins)
        msg = f"{len(mins)} miniaturas, {len(leituras)} vídeos nossos"
        if rede == "youtube":
            mudou = corrigir_youtube(estado, leituras)
            if mudou:
                publicar.gravar_estado(estado)
                msg += f"; {len(mudou)} não estavam no ar (agora 'verificar')"
        log(f"    {msg}")
        resumo[rede] = msg
        pausa(4, 8)
    return resumo


def executar(args, cfg: dict) -> int:
    """./eq metricas: lê as visualizações no celular e refaz o aprendizado da marca."""
    import fcntl
    from eqpost import aprendizado, publicar
    from eqpost.celular import SemCelular, conectar
    from eqpost.config import resolver
    pub = cfg["publicacao"]
    arq_estado = resolver(pub["estado"]) if pub.get("estado") else publicar.ARQ_ESTADO
    pacotes = resolver(pub.get("pacotes") or pub.get("pasta") or cfg["saida"]["pasta"])
    redes = args.redes or [r for r in REDES_LIDAS if r in (pub.get("redes") or {})
                           and (pub["redes"][r] or {}).get("ativo", True) and (pub["redes"][r] or {}).get("conta")]
    trava = open(publicar.ARQ_TRAVA, "w")
    try:
        fcntl.flock(trava, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        print("✖ o celular está ocupado (uma publicação rodando): tente depois")
        return 2
    try:
        cel = conectar(pub.get("serial") or None)
    except SemCelular as e:
        print(f"✖ {e}")
        return 2
    tela_antes = cel.manter_acordado()
    try:
        cel.acordar(publicar._ler_pin())
        resumo = coletar(cfg, cel, redes, arq_estado, pacotes)
    finally:
        try:
            cel.restaurar_tela(tela_antes)
        except Exception:
            pass
    for rede, msg in resumo.items():
        print(f"{rede}: {msg}")
    arq = aprendizado.atualizar(cfg, arq_estado, pacotes)
    print(f"aprendizado: {arq}")
    return 0
