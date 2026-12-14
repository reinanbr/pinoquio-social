"""Classifica o conteúdo dos posts em três categorias:

    todas_as_redes  TikTok, Kwai, YouTube Shorts e Instagram. Pode ser sensual (+18 "leve":
                    biquíni, lingerie, roupa justa), mas sem partes íntimas expostas.
    so_instagram    não vai para TikTok/Kwai/Shorts de jeito nenhum: nádegas expostas,
                    close nas partes íntimas cobertas, possível exposição (na dúvida) ou
                    legenda com conteúdo adulto.
    nenhuma         nem no Instagram: seio, genital ou ânus expostos, ou sinal de que a
                    pessoa pode ser menor de idade.

A análise visual usa o NudeNet (modelo local, nada é enviado para a internet). Para vídeo,
são analisados vários quadros espalhados pela duração.

O detector erra às vezes. Por isso o lado da dúvida é sempre o mais restrito, e o motivo de
cada decisão fica registrado para revisão (veja revisao.json no README).
"""
import re
from typing import Optional

import cv2

TODAS = "todas_as_redes"
SO_INSTA = "so_instagram"
NENHUMA = "nenhuma"
ORDEM = [TODAS, SO_INSTA, NENHUMA]  # do mais liberado ao mais restrito

PLATAFORMAS = {
    TODAS: ["tiktok", "kwai", "youtube_shorts", "instagram"],
    SO_INSTA: ["instagram"],
    NENHUMA: [],
}

# ------------------------------------------------------------------ limites (ajustáveis)
# Notas do NudeNet vão de 0 a 1. Área = fração da imagem ocupada pela caixa detectada.
LIMITES = {
    "explicito": 0.50,          # seio/genital/ânus expostos a partir disso: nenhuma
    "explicito_duvida": 0.30,   # entre isso e "explicito": na dúvida, só Instagram
    "explicito_forte": 0.70,    # em vídeo, um único quadro acima disso já basta para nenhuma
    "nadegas_expostas": 0.45,   # nádegas expostas (fio dental etc.): só Instagram
    "anus_coberto": 0.45,
    "genital_coberto": 0.45,    # genital coberto em close ...
    "genital_coberto_area": 0.06,  # ... ocupando pelo menos 6% da imagem: só Instagram
    "coberto_nota": 0.35,       # partes íntimas cobertas contam a partir desta nota ...
    "close_area": 0.25,         # ... e somando 25% da imagem ou mais: close, só Instagram
    "sensual_nota": 0.40,       # marca o post como sensual (continua liberado)
    "quadros_sensuais": 0.25,   # vídeo sensual: pelo menos 25% dos quadros
}

EXPLICITO = {
    "FEMALE_BREAST_EXPOSED": "seio exposto",
    "FEMALE_GENITALIA_EXPOSED": "genital exposto",
    "MALE_GENITALIA_EXPOSED": "genital exposto",
    "ANUS_EXPOSED": "ânus exposto",
}
COBERTAS = {"FEMALE_BREAST_COVERED", "FEMALE_GENITALIA_COVERED", "BUTTOCKS_COVERED"}
SENSUAIS = COBERTAS | {"BELLY_EXPOSED", "BUTTOCKS_EXPOSED"}

# ------------------------------------------------------------------ texto da legenda

# Qualquer sinal de menor de idade bloqueia o post (e, no nome da conta, a conta inteira).
_MENOR = re.compile(
    r"\b(teens?|teenager|t33n|te3n|t3en|novinha|novinhas|menor de idade|menor de edad|underage|"
    r"jail ?bait|school ?girl|colegial|barely ?legal|lolita|loli|"
    r"sweet ?(sixteen|16)|quincea[ñn]era|quince a[ñn]os|xv a[ñn]os|15 anos|debutante|"
    r"1[0-7] ?(anos|a[ñn]os|years? old|yo|y/o|y\.o))\b",
    re.IGNORECASE,
)
_MENOR_NO_NOME = re.compile(
    r"(teen|t33n|te3n|t3en|novinha|lolit|schoolgirl|colegial|jailbait|barelylegal|underage)",
    re.IGNORECASE,
)

# Legenda de conteúdo adulto: o post pode até parecer comportado, mas não vai para as
# redes de vídeo curto (que também proíbem divulgar essas plataformas).
_ADULTO = re.compile(
    r"(\bonly ?fans\b|\bonlyfans\b|\bfansly\b|\bprivacy\b|\bxvideos\b|\bpornhub\b|\bxxx\b|"
    r"\bporn[oô]?\b|\bnudes?\b|\bnaked\b|\bpelad[ao]s?\b|\bnsfw\b|\b18 ?\+|\+ ?18\b|🔞|"
    r"\bconte[uú]do adulto\b|\bsex ?tape\b|\bputaria\b|\bsafad[ao]\b|\bbuceta\b|\bxoxota\b|"
    r"\bpack do pezinho\b|\bvenda de pack\b|\bpack\b ?(vip|exclusivo))",
    re.IGNORECASE,
)


def menor_no_nome(conta: str) -> Optional[str]:
    m = _MENOR_NO_NOME.search(conta)
    return m.group(0) if m else None


def analisar_legenda(texto: str) -> dict:
    """Devolve {'piso': categoria mínima, 'motivos': [...], 'bloqueio_idade': bool}."""
    texto = texto or ""
    m = _MENOR.search(texto)
    if m:
        return {"piso": NENHUMA, "bloqueio_idade": True,
                "motivos": [f"legenda sugere menor de idade ('{m.group(0)}')"]}
    m = _ADULTO.search(texto)
    if m:
        return {"piso": SO_INSTA, "bloqueio_idade": False,
                "motivos": [f"legenda com conteúdo adulto ('{m.group(0)}')"]}
    return {"piso": TODAS, "bloqueio_idade": False, "motivos": []}


# ------------------------------------------------------------------ detecção visual

class Detector:
    """Carrega o NudeNet uma vez e devolve detecções compactas (guardáveis em cache)."""

    def __init__(self):
        from nudenet import NudeDetector  # import aqui: o modelo demora um pouco a carregar
        self._nd = NudeDetector()

    def _detectar(self, imagem) -> dict:
        if imagem.ndim == 2:
            imagem = cv2.cvtColor(imagem, cv2.COLOR_GRAY2BGR)
        h, w = imagem.shape[:2]
        dets = []
        for d in self._nd.detect(imagem):
            bw, bh = d["box"][2], d["box"][3]
            dets.append([d["class"], round(d["score"], 3), round(bw * bh / (w * h), 4)])
        return {"det": dets}

    def foto(self, caminho: str) -> list:
        imagem = cv2.imread(caminho, cv2.IMREAD_COLOR)
        if imagem is None:
            raise ValueError("não deu para abrir a imagem")
        return [self._detectar(imagem)]

    def video(self, caminho: str, por_segundo: float = 1.0, minimo: int = 6, maximo: int = 40) -> list:
        cap = cv2.VideoCapture(caminho)
        if not cap.isOpened():
            raise ValueError("não deu para abrir o vídeo")
        try:
            fps = cap.get(cv2.CAP_PROP_FPS) or 30
            total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
            duracao = total / fps if total else 0
            n = max(minimo, min(maximo, round(duracao * por_segundo))) if duracao else minimo
            quadros = []
            for i in range(n):
                t = duracao * (i + 0.5) / n
                cap.set(cv2.CAP_PROP_POS_MSEC, t * 1000)
                ok, imagem = cap.read()
                if not ok:
                    continue
                q = self._detectar(imagem)
                q["t"] = round(t, 2)
                quadros.append(q)
        finally:
            cap.release()
        if not quadros:
            raise ValueError("nenhum quadro do vídeo pôde ser lido")
        return quadros


# ------------------------------------------------------------------ decisão

def _pior(a: str, b: str) -> str:
    return a if ORDEM.index(a) >= ORDEM.index(b) else b


def avaliar_quadro(det: list) -> dict:
    """Categoria de uma imagem (ou quadro de vídeo) a partir das detecções do NudeNet."""
    L = LIMITES
    nota = {}
    area = {}
    for classe, s, a in det:
        if s > nota.get(classe, 0):
            nota[classe], area[classe] = s, a

    nivel, motivos, forca = TODAS, [], 0.0
    for classe, nome in EXPLICITO.items():
        s = nota.get(classe, 0)
        if s >= L["explicito"]:
            nivel = NENHUMA
            motivos.append(f"{nome} ({s:.2f})")
            forca = max(forca, s)
        elif s >= L["explicito_duvida"]:
            nivel = _pior(nivel, SO_INSTA)
            motivos.append(f"possível {nome} ({s:.2f}), na dúvida só Instagram")

    if nota.get("BUTTOCKS_EXPOSED", 0) >= L["nadegas_expostas"]:
        nivel = _pior(nivel, SO_INSTA)
        motivos.append(f"nádegas expostas ({nota['BUTTOCKS_EXPOSED']:.2f})")
    if nota.get("ANUS_COVERED", 0) >= L["anus_coberto"]:
        nivel = _pior(nivel, SO_INSTA)
        motivos.append(f"close íntimo ({nota['ANUS_COVERED']:.2f})")
    if (nota.get("FEMALE_GENITALIA_COVERED", 0) >= L["genital_coberto"]
            and area.get("FEMALE_GENITALIA_COVERED", 0) >= L["genital_coberto_area"]):
        nivel = _pior(nivel, SO_INSTA)
        motivos.append("close na região íntima coberta")
    area_coberta = sum(area[c] for c in COBERTAS if nota.get(c, 0) >= L["coberto_nota"])
    if area_coberta >= L["close_area"]:
        nivel = _pior(nivel, SO_INSTA)
        motivos.append(f"close nas partes íntimas cobertas ({area_coberta:.0%} da imagem)")

    sensual = any(nota.get(c, 0) >= L["sensual_nota"] for c in SENSUAIS)
    return {"nivel": nivel, "motivos": motivos, "sensual": sensual, "forca": forca}


def avaliar_item(quadros: list, tipo: str) -> dict:
    """Categoria de uma mídia: foto (1 quadro) ou vídeo (vários quadros)."""
    avaliacoes = [avaliar_quadro(q["det"]) for q in quadros]
    if tipo == "foto":
        a = avaliacoes[0]
        return {"nivel": a["nivel"], "motivos": a["motivos"], "sensual": a["sensual"]}

    L = LIMITES
    bloqueados = [(q, a) for q, a in zip(quadros, avaliacoes) if a["nivel"] == NENHUMA]
    restritos = [(q, a) for q, a in zip(quadros, avaliacoes) if a["nivel"] != TODAS]
    sensual = sum(a["sensual"] for a in avaliacoes) >= L["quadros_sensuais"] * len(avaliacoes)

    def descrever(lista):
        q, a = max(lista, key=lambda x: x[1]["forca"])
        return f"{len(lista)} de {len(avaliacoes)} quadros; ex. em {q.get('t', 0):.1f}s: {', '.join(a['motivos'])}"

    if len(bloqueados) >= 2 or any(a["forca"] >= L["explicito_forte"] for _, a in bloqueados):
        return {"nivel": NENHUMA, "motivos": [descrever(bloqueados)], "sensual": sensual}
    if restritos:
        motivos = [descrever(restritos)]
        if bloqueados:
            motivos.append("um quadro isolado com possível exposição: revise antes de publicar")
        return {"nivel": SO_INSTA, "motivos": motivos, "sensual": sensual}
    return {"nivel": TODAS, "motivos": [], "sensual": sensual}
