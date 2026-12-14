"""Tema visual, layout vertical 9:16 e utilitários de texto/tempo."""
from __future__ import annotations

import re
import textwrap
from dataclasses import dataclass

from eqpost.config import resolver

# Quadro Manim: 9 x 16 unidades (x de -4.5 a 4.5, y de -8 a 8).
# Zonas seguras: as plataformas cobrem ~10% do topo, ~25% de baixo e a lateral direita
# (botões). Todo o conteúdo importante fica entre y=-4.6 e y=6.6.
# Na largura (medido no Kwai em 13/12/2026, ver eqpost/verificar.py): o celular aumenta o vídeo
# para encher a tela e mostra só x≈65..1016 (de 1080); os botões cobrem x ≥ ~880. Antes a coluna
# tinha 7,2 (x de 108 a 972) e o "m·K" da lei de Wien ficou embaixo do "Comentar".
# Agora: coluna de 6,4 unidades (768 px) e a câmera anda DESVIO_X para a direita, então o x=0 das
# cenas fica 66 px à esquerda do centro e o conteúdo vai de x≈90 a x≈858 px. Fundo e marca
# d'água acompanham a câmera (continuam presos às bordas do quadro).
LARGURA_UTIL = 6.4
DESVIO_X = 0.55


@dataclass(frozen=True)
class Layout:
    selo_y: float = 6.35
    titulo_y: float = 5.25
    # marca d'água (site): canto inferior esquerdo, pequena, longe dos textos (pedido de 08/12/2026)
    marca_margem: float = 0.35        # da borda esquerda e de baixo do quadro (9 x 16)
    marca_fonte: float = 20
    # provas
    diagrama_centro_y: float = 2.35
    diagrama_altura: float = 4.6
    eq_com_diagrama_y: float = -1.05
    nota_com_diagrama_y: float = -2.85
    eq_sem_diagrama_y: float = 1.7
    nota_sem_diagrama_y: float = -0.9
    # histórias
    ano_y: float = 3.75
    texto_hist_y: float = 1.35
    tex_hist_y: float = -2.05
    slot_inferior_altura: float = 3.3
    cta_y: float = -3.72
    # blocos com desenho do céu (carta celeste grande na metade de baixo)
    ceu_ano_y: float = 4.2
    ceu_texto_topo: float = 3.62
    ceu_texto_altura_max: float = 2.15
    ceu_janela_y: float = -1.45
    ceu_janela_altura: float = 5.1
    ceu_janela_largura: float = 6.6   # x≈78..870 px com o DESVIO_X


LAYOUT = Layout()


@dataclass(frozen=True)
class Tema:
    fonte: str
    fundo: str
    grade: str
    texto: str
    texto_suave: str
    primaria: str
    secundaria: str
    destaque: str
    verde: str
    # rodízio de visuais (eqpost/estilos.py)
    nome: str = "noturno"
    claro: bool = False        # fundo claro (papel, menta)
    padrao: str = "grade"      # fundo: grade | caderno | pontos | milimetrado | giz | horizonte | aneis | nada
    selo: str = "pilula"       # selo do topo: pilula | faixa | contorno | etiqueta
    brilho: float = 0.035      # halos atrás do conteúdo (0 = sem)

    @classmethod
    def de_config(cls, cfg: dict) -> "Tema":
        t = cfg["tema"]
        fonte = t.get("fonte") or "Sans"
        if t.get("fonte_arquivo"):
            fonte = registrar_fonte(t["fonte_arquivo"]) or fonte
        extras = {k: t[k] for k in ("nome", "claro", "padrao", "selo", "brilho") if t.get(k) is not None}
        return cls(fonte=fonte, **extras, **{k: t[k] for k in (
            "fundo", "grade", "texto", "texto_suave", "primaria", "secundaria", "destaque", "verde")})


def registrar_fonte(arquivo: str) -> str | None:
    """Registra um .ttf/.otf local no Pango e devolve o nome da família."""
    caminho = resolver(arquivo)
    if not caminho.exists():
        print(f"[aviso] fonte_arquivo não encontrado: {caminho}")
        return None
    import manimpango
    manimpango.register_font(str(caminho))
    try:
        from matplotlib import font_manager
        return font_manager.FontProperties(fname=str(caminho)).get_name()
    except Exception:
        return caminho.stem.split("-")[0]


ENFASE = re.compile(r"\*([^*]+)\*")


def preparar_texto(s: str, chars_linha: int) -> tuple[str, list[tuple[int, int]]]:
    """Quebra linhas e converte *ênfase* em intervalos [ini, fim) no texto final."""
    marcado = ENFASE.sub(lambda m: "\x01" + m.group(1) + "\x02", s)
    linhas = textwrap.wrap(marcado, width=chars_linha, break_long_words=False) or [""]
    final = "\n".join(linhas)
    intervalos, limpo, ini = [], [], None
    for ch in final:
        if ch == "\x01":
            ini = len(limpo)
        elif ch == "\x02":
            if ini is not None:
                intervalos.append((ini, len(limpo)))
            ini = None
        else:
            limpo.append(ch)
    return "".join(limpo), intervalos


def sem_marcas(s: str) -> str:
    return ENFASE.sub(r"\1", s or "")


def palavras(s: str) -> int:
    return len(re.findall(r"\w+", sem_marcas(s)))


def tempo_leitura(s: str, cfg: dict) -> float:
    v = cfg["video"]
    if not s:
        return v["pausa_minima"]
    return max(v["pausa_minima"], 0.7 + palavras(s) / v["velocidade_leitura"])
