"""Construção de fórmulas: LaTeX (MathTex) quando disponível, senão matplotlib mathtext.

O motor mathtext não precisa de LaTeX instalado. Ele aceita um grande subconjunto de
TeX (frações, raízes, índices, letras gregas, \\mathbb, \\hat, \\partial, \\nabla...).
Para manter os roteiros compatíveis com os dois motores, prefira \\mathrm{...} a \\text{...}
e evite ambientes como aligned/cases (use listas de 'tex' para empilhar linhas).
"""
from __future__ import annotations

import hashlib
import re
import shutil
from functools import lru_cache

from eqpost.config import CACHE

ESCALA_MATHTEXT = 0.00029  # unidades Manim por (pt do SVG × tamanho) — calibrado p/ igualar o MathTex
TAMANHO_SVG = 40


@lru_cache(maxsize=1)
def latex_disponivel() -> bool:
    return bool(shutil.which("latex") and shutil.which("dvisvgm"))


def motor(cfg: dict) -> str:
    escolha = (cfg.get("formulas") or {}).get("motor", "auto")
    if escolha == "latex":
        if not latex_disponivel():
            raise RuntimeError("formulas.motor = latex, mas 'latex'/'dvisvgm' não estão no PATH")
        return "latex"
    if escolha == "mathtext":
        return "mathtext"
    return "latex" if latex_disponivel() else "mathtext"


def _para_mathtext(tex: str) -> str:
    """Adapta comandos LaTeX comuns que o mathtext não conhece."""
    def texto(m):
        return r"\mathrm{" + m.group(1).replace(" ", r"\ ") + "}"
    tex = re.sub(r"\\text(?:rm)?\{([^{}]*)\}", texto, tex)
    tex = tex.replace(r"\dots", r"\ldots").replace(r"\displaystyle", "")
    tex = tex.replace(r"\tfrac", r"\frac").replace(r"\qquad", r"\quad\quad")
    return tex


def svg_mathtext(tex: str) -> str:
    """Renderiza `tex` em SVG (glifos como caminhos) e devolve o caminho do arquivo em cache."""
    pasta = CACHE / "mathtext"
    pasta.mkdir(parents=True, exist_ok=True)
    fonte = _para_mathtext(tex)
    arq = pasta / (hashlib.sha1(fonte.encode()).hexdigest()[:16] + ".svg")
    if arq.exists():
        return str(arq)

    import matplotlib
    matplotlib.use("Agg")
    from matplotlib.figure import Figure

    with matplotlib.rc_context({"mathtext.fontset": "cm", "svg.fonttype": "path", "svg.hashsalt": "eqpost"}):
        fig = Figure(figsize=(1, 1))
        fig.text(0, 0, f"${fonte}$", fontsize=TAMANHO_SVG, color="white")
        try:
            fig.savefig(arq, format="svg", transparent=True, bbox_inches="tight", pad_inches=0.02)
        except ValueError as e:
            arq.unlink(missing_ok=True)
            raise ValueError(f"fórmula inválida para mathtext: {tex!r}\n{e}") from None
    # remove o retângulo de fundo da figura (viraria um bloco sólido ao colorir)
    svg = arq.read_text(encoding="utf-8")
    svg = re.sub(r'<g id="patch_1">.*?</g>', "", svg, count=1, flags=re.S)
    svg = re.sub(r"<metadata>.*?</metadata>", "", svg, count=1, flags=re.S)
    arq.write_text(svg, encoding="utf-8")
    return str(arq)


def criar(tex: str | list[str], cor, tamanho: float = 64, motor_: str = "mathtext"):
    """Cria um VMobject da fórmula. `tex` pode ser lista → linhas empilhadas."""
    from manim import DOWN, MathTex, SVGMobject, VGroup

    if isinstance(tex, list):
        linhas = [criar(t, cor, tamanho, motor_) for t in tex]
        return VGroup(*linhas).arrange(DOWN, buff=tamanho * 0.006)

    if motor_ == "latex":
        return MathTex(tex, font_size=tamanho, color=cor)

    mob = SVGMobject(svg_mathtext(tex), height=None, stroke_width=0, fill_color=cor, fill_opacity=1)
    mob.scale(ESCALA_MATHTEXT * tamanho)
    return mob


def verificar(tex: str | list[str], motor_: str) -> None:
    """Levanta exceção se a fórmula não compila no motor escolhido."""
    for t in (tex if isinstance(tex, list) else [tex]):
        if motor_ == "latex":
            from manim import MathTex
            MathTex(t)
        else:
            svg_mathtext(t)


# ───────────── símbolos dentro de uma equação (equação do dia) ─────────────
# O mathtext desenha os glifos na ordem do TeX (<use> no SVG; depois vêm os traços de fração), e
# o SVGMobject cria um submobjeto por glifo na mesma ordem. Para achar os glifos de um trecho,
# compara a lista de glifos da equação com a da equação sem o trecho.

def glifos(tex: str) -> list[str]:
    """Glifos (ids no SVG do mathtext) na ordem em que são desenhados."""
    from pathlib import Path
    return re.findall(r'<use xlink:href="#([^"]+)"', Path(svg_mathtext(tex)).read_text(encoding="utf-8"))


def _ocorrencias(tex: str, trecho: str) -> list[int]:
    """Posições de `trecho` em `tex` que não caem no meio de um comando (\\frac, \\lambda…)."""
    comandos = [m.span() for m in re.finditer(r"\\[A-Za-z]+", tex)]
    achadas = []
    for m in re.finditer(re.escape(trecho), tex):
        a, b = m.span()
        dentro = any(ca < a < cb or (ca <= a < cb and not trecho.startswith("\\")) or (ca < b < cb)
                     for ca, cb in comandos)
        if not dentro:
            achadas.append(a)
    return achadas


def localizar(tex: str, trecho: str, ocorrencia: int = 1) -> list[int]:
    """Índices dos glifos de `trecho` (a n-ésima ocorrência) dentro da equação `tex`.
    Levanta ValueError se não achar."""
    pos = _ocorrencias(tex, trecho)
    if len(pos) < ocorrencia:
        raise ValueError(f"'{trecho}' aparece {len(pos)} vez(es) em '{tex}' (pedida a ocorrência {ocorrencia})")
    a = pos[ocorrencia - 1]
    cheio = glifos(tex)
    try:
        menos = glifos(tex[:a] + "{}" + tex[a + len(trecho):])
    except ValueError as e:
        raise ValueError(f"sem '{trecho}' a equação não compila (isole o trecho entre chaves): {e}") from None
    n = len(cheio) - len(menos)
    if n <= 0:
        raise ValueError(f"'{trecho}' não desenha nenhum glifo em '{tex}'")
    for i in range(len(menos) + 1):
        if cheio[:i] == menos[:i] and cheio[i + n:] == menos[i:]:
            return list(range(i, i + n))
    raise ValueError(f"não consegui separar os glifos de '{trecho}' em '{tex}'")
