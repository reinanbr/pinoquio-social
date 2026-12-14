"""Textos fixos que aparecem no vídeo/legendas, por idioma (config: idioma: en | pt)."""
from __future__ import annotations

TEXTOS = {
    "en": {
        "selos": {
            ("matematica", "prova"): "",  # sem selo: o vídeo é só a prova (pedido de 13/12/2026)
            ("matematica", "historia"): "EQUATION STORIES",
            ("matematica", "conceito"): "MATH IN 1 MINUTE",
            ("fisica", "prova"): "PHYSICS DERIVATION",
            ("fisica", "historia"): "PHYSICS STORIES",
            ("fisica", "conceito"): "PHYSICS IN 1 MINUTE",
            ("astronomia", "prova"): "ASTRO DERIVATION",
            ("astronomia", "historia"): "ASTRONOMY STORIES",
            ("astronomia", "conceito"): "ASTRONOMY CONCEPT",
            ("astronomia", "noticia"): "ASTRONOMY UPDATE",
            ("metodos_numericos", "prova"): "NUMERICAL METHODS",
            ("metodos_numericos", "conceito"): "NUMERICAL METHODS",
            ("metodos_numericos", "historia"): "NUMERICAL METHODS",
        },
        "selo_padrao": {"prova": "PROOF", "historia": "EQUATION STORIES", "conceito": "CONCEPT",
                        "noticia": "SCIENCE UPDATE", "equacao": ""},  # sem "do dia" no vídeo (13/12/2026)
        "qed": "Q.E.D. ∎",
        "qed_fala": "Quod erat demonstrandum.",
        "rotulo_final": {"historia": "FUN FACT", "conceito": "FUN FACT", "noticia": "OBSERVING TIP",
                         "equacao": "FUN FACT"},
        "exemplo": "EXAMPLE",
        "unidade": "unit:",
        "ac": "{} BC",
        "legenda_curiosidade": "Fun fact: {}",
        "legenda_dica": "Observing tip: {}",
        "legenda_salvar": "Save this for later. More at {}",
        "legenda_mais": "More at {}",
        "legenda_fontes": "Sources:",
        "legenda_musica": 'Music: "{titulo}" by {autor}',
    },
    "pt": {
        "selos": {
            ("matematica", "prova"): "",  # sem selo: o vídeo é só a prova (pedido de 13/12/2026)
            ("matematica", "historia"): "HISTÓRIA DA EQUAÇÃO",
            ("matematica", "conceito"): "MATEMÁTICA EM 1 MINUTO",
            ("fisica", "prova"): "DEDUÇÃO DE FÍSICA",
            ("fisica", "historia"): "HISTÓRIA DA FÍSICA",
            ("fisica", "conceito"): "FÍSICA EM 1 MINUTO",
            ("astronomia", "prova"): "DEDUÇÃO ASTRONÔMICA",
            ("astronomia", "historia"): "HISTÓRIA DA ASTRONOMIA",
            ("astronomia", "conceito"): "CONCEITO DE ASTRONOMIA",
            ("astronomia", "noticia"): "INFORME ASTRONÔMICO",
            ("metodos_numericos", "prova"): "MÉTODOS NUMÉRICOS",
            ("metodos_numericos", "conceito"): "MÉTODOS NUMÉRICOS",
            ("metodos_numericos", "historia"): "MÉTODOS NUMÉRICOS",
        },
        "selo_padrao": {"prova": "PROVA", "historia": "HISTÓRIA DA EQUAÇÃO", "conceito": "CONCEITO",
                        "noticia": "INFORME", "equacao": ""},  # sem "do dia" no vídeo (13/12/2026)
        "qed": "C.Q.D. ∎",
        "qed_fala": "Como queríamos demonstrar.",
        "rotulo_final": {"historia": "CURIOSIDADE", "conceito": "CURIOSIDADE", "noticia": "DICA DE OBSERVAÇÃO",
                         "equacao": "CURIOSIDADE"},
        "exemplo": "EXEMPLO",
        "unidade": "unidade:",
        "ac": "{} a.C.",
        "legenda_curiosidade": "Curiosidade: {}",
        "legenda_dica": "Dica de observação: {}",
        "legenda_salvar": "Salve para revisar depois. Mais em {}",
        "legenda_mais": "Mais em {}",
        "legenda_fontes": "Fontes:",
        "legenda_musica": 'Música: "{titulo}", de {autor}',
    },
}


def t(cfg: dict) -> dict:
    return TEXTOS.get(cfg.get("idioma", "en"), TEXTOS["en"])


def selo(item, cfg: dict) -> str:
    if getattr(item, "selo", None):
        return item.selo
    tx = t(cfg)
    chave = (item.categoria, item.tipo)
    if chave in tx["selos"]:  # "" = sem selo no topo
        return tx["selos"][chave]
    return tx["selo_padrao"].get(item.tipo, "")


def formatar_ano(ano: int | None, cfg: dict | None = None) -> str | None:
    if ano is None:
        return None
    if ano < 0:
        return t(cfg or {})["ac"].format(-ano)
    return str(ano)
