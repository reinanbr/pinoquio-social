"""Rodízio de visuais: cada post sai com um estilo diferente do post anterior.

Um estilo muda as cores, o padrão do fundo, a fonte e o formato do selo do topo. A ordem segue a
ordem de publicação (post 1, 2, 3 do dia, depois o dia seguinte), então dois posts seguidos nunca
saem com a mesma cara. Astronomia (fundo de céu estrelado e cartas celestes) só usa estilos escuros.

config.yaml:
  estilos:
    rodizio: true                    # false = todo post sai com o tema fixo de config.yaml → tema
    usar: [papel, lousa, mostarda, planta, jornal, cafe]   # quais entram no rodízio, nessa ordem

Um roteiro pode fixar o seu: `estilo: papel`. Prévia de um estilo: ./eq render <id> --estilo jornal
"""
from __future__ import annotations

import copy
from datetime import date

# padrao (fundo): grade | caderno | pontos | milimetrado | giz | colunas | poster | topografia | nada
# selo: pilula | faixa | contorno | etiqueta
# brilho: opacidade dos halos atrás do conteúdo (0 = sem halo)
#
# Escolhidos para NÃO parecer vídeo de IA (pesquisa de 13/12/2026): o visual padrão dos vídeos
# feitos com Claude/IA é o 3Blue1Brown (fundo escuro, amarelo/azul) ou o "AI default" de interface
# (fundo #0a0a0a–#1a1a1a, ciano #00d4ff com brilho, degradê roxo→azul, fonte Inter, halos). Aqui:
# referências de impressão (caderno, jornal, pôster, planta técnica, lousa, mapa), sem degradê
# roxo, sem ciano neon, sem halo, e alternando fundo claro e escuro de um post para o outro.
ESTILOS: dict[str, dict] = {
    # o visual "clássico" (o que saiu até 12/12/2026): azul-marinho com grade (fora do rodízio)
    "noturno": dict(
        claro=False, padrao="grade", selo="pilula", fonte="Adwaita Sans", brilho=0.035,
        fundo="#0B1020", grade="#1B2A4A", texto="#F1F5F9", texto_suave="#94A3B8",
        primaria="#FFD166", secundaria="#4CC9F0", destaque="#EF476F", verde="#06D6A0"),
    # folha de caderno: papel creme, pauta azul, margem vermelha, tinta azul e serifa
    "papel": dict(
        claro=True, padrao="caderno", selo="faixa", fonte="FreeSerif", brilho=0,
        fundo="#FBF7EE", grade="#C9D8EE", texto="#1E2430", texto_suave="#5E6675",
        primaria="#C2410C", secundaria="#1D4ED8", destaque="#B3123B", verde="#0F7B55"),
    # quadro-negro verde, cores de giz, moldura de madeira
    "lousa": dict(
        claro=False, padrao="giz", selo="contorno", fonte="Adwaita Sans", brilho=0,
        fundo="#1D3328", grade="#3A5A4A", texto="#F5F2E8", texto_suave="#B4C6B9",
        primaria="#FFE38A", secundaria="#F5C9A0", destaque="#FF9DA7", verde="#BDF08F"),
    # pôster suíço: amarelo-mostarda chapado, tinta preta, azul-marinho e tijolo, formas geométricas
    "mostarda": dict(
        claro=True, padrao="poster", selo="faixa", fonte="Adwaita Sans", brilho=0,
        fundo="#F2C14E", grade="#DFA935", texto="#161616", texto_suave="#4A3B1C",
        primaria="#14213D", secundaria="#8C1C13", destaque="#161616", verde="#1E5631"),
    # planta técnica (blueprint): azul com papel milimetrado branco
    "planta": dict(
        claro=False, padrao="milimetrado", selo="etiqueta", fonte="Adwaita Sans", brilho=0,
        fundo="#0F3B69", grade="#4C7FB5", texto="#F2F7FF", texto_suave="#B5CBE6",
        primaria="#FFE066", secundaria="#D6E9FF", destaque="#FF9A76", verde="#9BE8C8"),
    # jornal: papel-jornal cinza-claro, tinta preta, um só vermelho, fios de coluna, serifa
    "jornal": dict(
        claro=True, padrao="colunas", selo="faixa", fonte="FreeSerif", brilho=0,
        fundo="#EDEAE2", grade="#B9B4A8", texto="#111111", texto_suave="#555049",
        primaria="#C8102E", secundaria="#2F2F2F", destaque="#111111", verde="#2E6B3F"),
    # escuro quente (nada de preto/azul/roxo): café com curvas de nível de mapa topográfico
    "cafe": dict(
        claro=False, padrao="topografia", selo="contorno", fonte="Adwaita Sans", brilho=0,
        fundo="#2A1E17", grade="#4A3628", texto="#F6EBDD", texto_suave="#C9B6A0",
        primaria="#F2A65A", secundaria="#A8D5B0", destaque="#E76F51", verde="#B5D96B"),
}

# ordem do rodízio: claro e escuro se alternam (papel → lousa → mostarda → planta → jornal → café)
USAR_PADRAO = ["papel", "lousa", "mostarda", "planta", "jornal", "cafe"]
POSTS_POR_DIA_MAX = 4  # passo do rodízio de um dia para o outro (3 posts + boletim de domingo)


def ativos(cfg: dict) -> list[str]:
    conf = cfg.get("estilos") or {}
    nomes = [n for n in (conf.get("usar") or USAR_PADRAO) if n in ESTILOS or n in (conf.get("extra") or {})]
    return nomes or ["noturno"]


def definicao(cfg: dict, nome: str) -> dict:
    extra = (cfg.get("estilos") or {}).get("extra") or {}
    if nome in extra:
        return {**ESTILOS.get(extra[nome].get("base", "noturno"), ESTILOS["noturno"]), **extra[nome]}
    if nome not in ESTILOS:
        raise KeyError(f"estilo '{nome}' não existe (estilos: {', '.join([*ESTILOS, *extra])})")
    return ESTILOS[nome]


def so_escuro(item) -> bool:
    """Astronomia usa fundo de céu estrelado e cartas celestes: só funciona em estilo escuro."""
    return getattr(item, "categoria", "") == "astronomia" or getattr(item, "tipo", "") == "noticia"


def escolher(cfg: dict, data: date, posicao: int, item=None) -> str | None:
    """Nome do estilo do post `posicao` (0, 1, 2…) do dia `data`; None = tema fixo do config."""
    fixo = getattr(item, "estilo", None) if item is not None else None
    if fixo:
        return fixo
    if not (cfg.get("estilos") or {}).get("rodizio", True):
        return None
    nomes = ativos(cfg)
    i = data.toordinal() * POSTS_POR_DIA_MAX + posicao
    # 15/12/2026 (aprendizado): com visualizações lidas (./eq metricas), o visual é sorteado com o
    # peso aprendido (0,5 a 2; visual sem dados vale 1), sem repetir um visual já usado no dia.
    # Sem aprendizado.json, segue o rodízio fixo de antes.
    pesos = _pesos_visuais(cfg)
    if pesos:
        from eqpost import aprendizado
        cand = nomes
        if item is not None and so_escuro(item):
            cand = [n for n in nomes if not definicao(cfg, n).get("claro")] or ["noturno"]
        usados = {escolher(cfg, data, p) for p in range(posicao)}
        return aprendizado.sortear(cand, pesos, f"visual-{data.isoformat()}-{posicao}", usados)
    if item is not None and so_escuro(item):  # o próximo escuro da sequência (não repete o vizinho)
        for k in range(len(nomes)):
            nome = nomes[(i + k) % len(nomes)]
            if not definicao(cfg, nome).get("claro"):
                return nome
        return "noturno"
    return nomes[i % len(nomes)]


def _pesos_visuais(cfg: dict) -> dict:
    if (cfg.get("estilos") or {}).get("aprender") is False:   # estilos.aprender: false desliga
        return {}
    from eqpost import aprendizado
    from eqpost.config import RAIZ, resolver
    estado = (cfg.get("publicacao") or {}).get("estado")
    pasta = resolver(estado).parent if estado else RAIZ
    return aprendizado.pesos(pasta, "visual")


def aplicar(cfg: dict, nome: str | None) -> dict:
    """Cópia do config com o tema trocado pelo estilo `nome` (None = config intacto)."""
    if not nome:
        return cfg
    novo = copy.deepcopy(cfg)
    est = definicao(cfg, nome)
    novo["tema"] = {**novo["tema"], **{k: v for k, v in est.items() if k != "base"}, "nome": nome,
                    "fonte_arquivo": None}
    return novo
