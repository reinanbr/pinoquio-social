"""Diagramas animados reutilizáveis, acionados por 'etapa' nos roteiros.

Cada diagrama trabalha num sistema de coordenadas "natural" (LARGURA x ALTURA) e é
encaixado numa caixa da tela via self.p(x, y) e self.k (escala). Cada etapa devolve uma
animação; a cena a toca junto com a troca de equação/nota do mesmo passo.

Para criar um novo diagrama: subclasse Diagrama, defina ETAPAS/LARGURA/ALTURA, implemente
métodos `etapa_<nome>` e registre em REGISTRO.
"""
from __future__ import annotations

import numpy as np
from manim import (
    DOWN, LEFT, ORIGIN, PI, RIGHT, UP, Animation, AnimationGroup, Arc, Arrow, Circle, Create,
    DashedLine, Dot, DrawBorderThenFill, FadeIn, FadeOut, Flash, Indicate, LaggedStart, Line,
    ParametricFunction, Polygon, Rectangle, Rotate, Square, Succession, Text, Transform, ValueTracker,
    VGroup, VMobject, Wait, always_redraw, linear,
)

from eqpost import formula
from eqpost.estilo import Tema


# pequenos textos dentro dos diagramas, por idioma
ROTULOS = {
    "en": {},
    "pt": {"area = 1": "área = 1", "1 AU": "1 UA", "Sun": "Sol", "Jan": "jan", "Jul": "jul", "star": "estrela", "us": "nós", "normalized": "normalizado",
           "visible": "visível", "wavelength (nm)": "comprimento de onda (nm)"},
}


class Diagrama:
    ETAPAS: tuple[str, ...] = ()
    LARGURA = 6.0
    ALTURA = 6.0

    def __init__(self, tema: Tema, motor: str, centro: np.ndarray, largura: float, altura: float,
                 idioma: str = "en"):
        self.tema, self.motor, self.idioma = tema, motor, idioma
        self.centro = np.array(centro, dtype=float)
        self.k = min(largura / self.LARGURA, altura / self.ALTURA)
        self.grupo = VGroup()  # tudo o que estiver na tela (para a etapa 'sair')

    def p(self, x: float, y: float) -> np.ndarray:
        return self.centro + self.k * np.array([x, y, 0.0])

    def rotulo(self, tex: str, tamanho: float = 48, cor=None) -> VMobject:
        return formula.criar(tex, cor or self.tema.texto, tamanho * self.k, self.motor)

    def dec(self, tex: str) -> str:
        """Vírgula decimal nos rótulos em pt: 'h=0.5' → 'h=0{,}5'."""
        return tex.replace(".", "{,}") if self.idioma == "pt" else tex

    def legenda(self, s: str, tamanho: float = 30, cor=None) -> VMobject:
        s = ROTULOS.get(self.idioma, ROTULOS["en"]).get(s, s)
        return Text(s, font=self.tema.fonte, font_size=tamanho, color=cor or self.tema.texto_suave)

    def etapa(self, nome: str) -> Animation:
        if nome == "sair":
            return self.etapa_sair()
        metodo = getattr(self, f"etapa_{nome}", None)
        if metodo is None:
            raise ValueError(f"{type(self).__name__}: etapa '{nome}' não existe (use: {self.ETAPAS})")
        return metodo()

    def etapa_sair(self) -> Animation:
        mobs = list(self.grupo)
        self.grupo = VGroup()
        for m in mobs:
            m.clear_updaters()
        return AnimationGroup(*[FadeOut(m) for m in mobs]) if mobs else Wait(0.1)

    def _guardar(self, *mobs):
        self.grupo.add(*mobs)


# ───────────────────────────── Pitágoras (prova por rearranjo) ─────────────────────────────

class Pitagoras(Diagrama):
    """Quadrado (a+b)² com 4 triângulos: primeiro sobra c², depois sobram a² e b²."""
    ETAPAS = ("montar", "rearranjar", "destacar")
    LARGURA = 5.4
    ALTURA = 5.4

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.a, self.b = 1.5, 2.5
        self.s = self.a + self.b

    def q(self, x, y):  # coordenadas com origem no canto inferior esquerdo do quadrado
        return self.p(x - self.s / 2, y - self.s / 2)

    def tri(self, *vs, cor=None):
        t = self.tema
        return Polygon(*[self.q(*v) for v in vs], color=t.fundo, stroke_width=3,
                       fill_color=cor or t.primaria, fill_opacity=0.9)

    def etapa_montar(self):
        a, b, s, t = self.a, self.b, self.s, self.tema
        self.quadrado = Polygon(self.q(0, 0), self.q(s, 0), self.q(s, s), self.q(0, s),
                                color=t.texto, stroke_width=4)
        self.c2 = Polygon(self.q(a, 0), self.q(s, a), self.q(b, s), self.q(0, b), stroke_width=0,
                          fill_color=t.destaque, fill_opacity=0.55)
        self.tris = [
            self.tri((0, 0), (a, 0), (0, b)),
            self.tri((s, 0), (s, a), (a, 0)),
            self.tri((s, s), (b, s), (s, a)),
            self.tri((0, s), (0, b), (b, s)),
        ]
        self.rot_c2 = self.rotulo("c^2", 60).move_to(self.q(s / 2, s / 2))
        off = 0.32
        rot_lados = VGroup(
            self.rotulo("a", 44).move_to(self.q(a / 2, -off)),
            self.rotulo("b", 44).move_to(self.q(a + b / 2, -off)),
            self.rotulo("b", 44).move_to(self.q(-off, b / 2)),
            self.rotulo("a", 44).move_to(self.q(-off, b + a / 2)),
        )
        self._guardar(self.c2, *self.tris, self.quadrado, self.rot_c2, rot_lados)
        return Succession(
            Create(self.quadrado, run_time=0.7),
            LaggedStart(*[DrawBorderThenFill(tr) for tr in self.tris], lag_ratio=0.25, run_time=1.4),
            AnimationGroup(FadeIn(self.c2), FadeIn(self.rot_c2, scale=1.4), FadeIn(rot_lados), run_time=0.7),
        )

    def etapa_rearranjar(self):
        a, b, s, t = self.a, self.b, self.s, self.tema
        alvos = {
            1: self.tri((a, b), (0, b), (a, 0)),   # T2 → B
            2: self.tri((s, b), (s, s), (a, b)),   # T3 → D
            3: self.tri((a, s), (a, b), (s, s)),   # T4 → C
        }
        self.a2 = Polygon(self.q(0, b), self.q(a, b), self.q(a, s), self.q(0, s), stroke_width=0,
                          fill_color=t.secundaria, fill_opacity=0.55)
        self.b2 = Polygon(self.q(a, 0), self.q(s, 0), self.q(s, b), self.q(a, b), stroke_width=0,
                          fill_color=t.verde, fill_opacity=0.55)
        rot_a2 = self.rotulo("a^2", 52).move_to(self.q(a / 2, b + a / 2))
        rot_b2 = self.rotulo("b^2", 60).move_to(self.q(a + b / 2, b / 2))
        self._guardar(self.a2, self.b2, rot_a2, rot_b2)
        self.grupo.remove(self.c2, self.rot_c2)
        return Succession(
            AnimationGroup(FadeOut(self.c2), FadeOut(self.rot_c2), run_time=0.5),
            LaggedStart(*[Transform(self.tris[i], alvo, path_arc=-PI / 2) for i, alvo in alvos.items()],
                        lag_ratio=0.35, run_time=2.0),
            AnimationGroup(FadeIn(self.a2), FadeIn(self.b2), FadeIn(rot_a2, scale=1.4),
                           FadeIn(rot_b2, scale=1.4), run_time=0.7),
        )

    def etapa_destacar(self):
        return AnimationGroup(Indicate(self.a2, color=self.tema.secundaria),
                              Indicate(self.b2, color=self.tema.verde), run_time=1.2)


# ───────────────────────────── Soma de Gauss (escada + cópia) ─────────────────────────────

class Gauss(Diagrama):
    """Escada 1+2+…+n; uma cópia girada 180° completa um retângulo n × (n+1)."""
    ETAPAS = ("escada", "copia", "retangulo")
    N = 5
    LARGURA = N + 2.6
    ALTURA = N + 1 + 1.6

    def c(self, x, y):  # origem no canto inferior esquerdo do retângulo
        return self.p(x - self.N / 2, y - (self.N + 1) / 2 + 0.2)

    def _escada(self, cor):
        quadrados = VGroup()
        for col in range(1, self.N + 1):
            for lin in range(col):
                sq = Square(side_length=self.k * 0.94, stroke_width=0, fill_color=cor, fill_opacity=0.9)
                sq.move_to(self.c(col - 0.5, lin + 0.5))
                quadrados.add(sq)
        return quadrados

    def etapa_escada(self):
        self.escada = self._escada(self.tema.primaria)
        self._guardar(self.escada)
        return LaggedStart(*[FadeIn(sq, scale=0.5) for sq in self.escada], lag_ratio=0.08, run_time=1.8)

    def etapa_copia(self):
        self.copia = self._escada(self.tema.secundaria)
        centro = self.c(self.N / 2, (self.N + 1) / 2)
        self._guardar(self.copia)
        return Succession(FadeIn(self.copia, run_time=0.5),
                          Rotate(self.copia, PI, about_point=centro, run_time=1.8))

    def etapa_retangulo(self):
        n, t = self.N, self.tema
        borda = Polygon(self.c(0, 0), self.c(n, 0), self.c(n, n + 1), self.c(0, n + 1),
                        color=t.texto, stroke_width=5)
        rot_n = self.rotulo("n", 54, t.texto).move_to(self.c(n / 2, -0.55))
        rot_n1 = self.rotulo("n+1", 54, t.texto).next_to(borda, RIGHT, buff=0.2 * self.k)
        self._guardar(borda, rot_n, rot_n1)
        return Succession(Create(borda, run_time=0.8),
                          AnimationGroup(FadeIn(rot_n, shift=UP * 0.2), FadeIn(rot_n1, shift=LEFT * 0.2)))


# ───────────────────────────── Série geométrica (quadrado dividido) ─────────────────────────────

class SerieGeometrica(Diagrama):
    """Quadrado de área 1 preenchido por 1/2, 1/4, 1/8, …"""
    ETAPAS = ("quadrado", "preencher", "total")
    LARGURA = 5.0
    ALTURA = 5.0
    PEDACOS = 8

    def etapa_quadrado(self):
        L = 4.0
        self.borda = Square(side_length=L * self.k, color=self.tema.texto, stroke_width=4).move_to(self.p(0, 0))
        self.rot_1 = self.legenda("area = 1", 30).next_to(self.borda, UP, buff=0.15)
        self._guardar(self.borda, self.rot_1)
        return AnimationGroup(Create(self.borda), FadeIn(self.rot_1), run_time=1.0)

    def etapa_preencher(self):
        t = self.tema
        cores = [t.secundaria, t.verde, t.destaque, t.primaria]
        x0, y0, w, h = -2.0, -2.0, 4.0, 4.0
        anims = []
        for i in range(self.PEDACOS):
            if i % 2 == 0:  # corta na vertical: pega a metade esquerda
                px, py, pw, ph = x0, y0, w / 2, h
                x0, w = x0 + w / 2, w / 2
            else:           # corta na horizontal: pega a metade de cima
                px, py, pw, ph = x0, y0 + h / 2, w, h / 2
                h = h / 2
            ret = Rectangle(width=pw * self.k, height=ph * self.k, stroke_color=t.fundo, stroke_width=2,
                            fill_color=cores[i % 4], fill_opacity=0.8).move_to(self.p(px + pw / 2, py + ph / 2))
            grupo = VGroup(ret)
            if i < 4:
                rot = self.rotulo(rf"\frac{{1}}{{{2 ** (i + 1)}}}", 60 - 9 * i, t.fundo).move_to(ret)
                grupo.add(rot)
            self._guardar(grupo)
            anims.append(FadeIn(grupo, scale=0.8))
        return LaggedStart(*anims, lag_ratio=0.45, run_time=3.2)

    def etapa_total(self):
        return AnimationGroup(Indicate(self.borda, color=self.tema.primaria, scale_factor=1.05),
                              Flash(self.borda.get_corner(UP + RIGHT), color=self.tema.primaria), run_time=1.2)


# ───────────────────────────── Círculo unitário (Euler) ─────────────────────────────

class CirculoUnitario(Diagrama):
    """Vetor e^{ix} no círculo unitário; 'girar' leva x até π (meia-volta → −1)."""
    ETAPAS = ("mostrar", "girar")
    LARGURA = 6.6
    ALTURA = 6.0
    R = 2.3

    def ponta(self):
        th = self.theta.get_value()
        return self.p(self.R * np.cos(th), self.R * np.sin(th))

    def etapa_mostrar(self):
        t, R = self.tema, self.R
        self.theta = ValueTracker(0.9)
        eixos = VGroup(Line(self.p(-R - 0.6, 0), self.p(R + 0.6, 0)), Line(self.p(0, -R - 0.4), self.p(0, R + 0.4)))
        eixos.set_stroke(t.texto_suave, 2.5)
        circ = Circle(radius=R * self.k, color=t.texto, stroke_width=3).move_to(self.p(0, 0))
        rotulos = VGroup(
            self.rotulo("1", 44, t.texto_suave).move_to(self.p(R + 0.35, -0.3)),
            self.rotulo("-1", 44, t.texto_suave).move_to(self.p(-R - 0.45, -0.3)),
            self.rotulo("i", 44, t.texto_suave).move_to(self.p(0.25, R + 0.3)),
        )
        vetor = always_redraw(lambda: Arrow(self.p(0, 0), self.ponta(), buff=0, color=t.primaria,
                                            stroke_width=6, max_tip_length_to_length_ratio=0.12))
        cosseno = always_redraw(lambda: Line(self.p(0, 0), [self.ponta()[0], self.p(0, 0)[1], 0],
                                             color=t.secundaria, stroke_width=6))
        seno = always_redraw(lambda: DashedLine(self.ponta(), [self.ponta()[0], self.p(0, 0)[1], 0],
                                                color=t.verde, stroke_width=4))
        arco = always_redraw(lambda: Arc(radius=0.55 * self.k, start_angle=0, angle=self.theta.get_value(),
                                         arc_center=self.p(0, 0), color=t.destaque, stroke_width=4))
        ponto = always_redraw(lambda: Dot(self.ponta(), radius=0.09, color=t.primaria))
        self.rot_vetor = self.rotulo("e^{ix}", 46, t.primaria)
        self.rot_vetor.add_updater(lambda m: m.move_to(self.ponta() + (self.ponta() - self.p(0, 0)) * 0.3))
        self._guardar(eixos, circ, rotulos, cosseno, seno, arco, vetor, ponto, self.rot_vetor)
        return Succession(
            AnimationGroup(Create(eixos), Create(circ), FadeIn(rotulos), run_time=1.0),
            AnimationGroup(FadeIn(vetor), FadeIn(cosseno), FadeIn(seno), FadeIn(arco), FadeIn(ponto),
                           FadeIn(self.rot_vetor), run_time=0.6),
        )

    def etapa_girar(self):
        alvo = self.rotulo(r"e^{i\pi}", 46, self.tema.primaria)
        alvo.move_to(self.p(-self.R - 0.55, 0.55))
        self.rot_vetor.clear_updaters()
        self.grupo.remove(self.rot_vetor)
        self._guardar(alvo)
        return Succession(
            AnimationGroup(self.theta.animate(rate_func=linear).set_value(PI), FadeOut(self.rot_vetor), run_time=2.2),
            AnimationGroup(FadeIn(alvo, scale=1.3), Flash(self.p(-self.R, 0), color=self.tema.primaria), run_time=0.8),
        )


# ───────────────────────────── Quadrado e diagonal (√2) ─────────────────────────────

class QuadradoDiagonal(Diagrama):
    ETAPAS = ("mostrar", "destacar")
    LARGURA = 5.0
    ALTURA = 4.6

    def etapa_mostrar(self):
        t, L = self.tema, 3.2
        sq = Square(side_length=L * self.k, color=t.texto, stroke_width=4).move_to(self.p(0, 0))
        self.diag = Line(sq.get_corner(DOWN + LEFT), sq.get_corner(UP + RIGHT), color=t.primaria, stroke_width=7)
        rot = VGroup(self.rotulo("1", 48).next_to(sq, DOWN, buff=0.15),
                     self.rotulo("1", 48).next_to(sq, LEFT, buff=0.15))
        self.rot_d = self.rotulo(r"\sqrt{2}", 56, t.primaria).move_to(self.p(-0.62, 0.62))
        self._guardar(sq, self.diag, rot, self.rot_d)
        return Succession(AnimationGroup(Create(sq), FadeIn(rot), run_time=0.9),
                          AnimationGroup(Create(self.diag), FadeIn(self.rot_d), run_time=0.8))

    def etapa_destacar(self):
        return AnimationGroup(Indicate(self.diag, color=self.tema.destaque),
                              Indicate(self.rot_d, color=self.tema.destaque), run_time=1.2)


# ───────────────────────────── Onda eletromagnética (Maxwell) ─────────────────────────────

class OndaEletromagnetica(Diagrama):
    ETAPAS = ("propagar",)
    LARGURA = 7.4
    ALTURA = 3.6

    def etapa_propagar(self):
        t = self.tema
        fase = ValueTracker(0)
        x0, x1 = -3.4, 3.2

        def onda_e():
            return ParametricFunction(lambda x: self.p(x, 1.2 * np.sin(2.2 * x - fase.get_value())),
                                      t_range=[x0, x1], color=t.primaria, stroke_width=5)

        def onda_b():  # campo B "em perspectiva": oscila numa direção oblíqua
            return ParametricFunction(
                lambda x: self.p(x + 0.45 * np.sin(2.2 * x - fase.get_value()), -0.55 * np.sin(2.2 * x - fase.get_value())),
                t_range=[x0, x1 - 0.3], color=t.secundaria, stroke_width=4)

        eixo = Arrow(self.p(x0 - 0.1, 0), self.p(x1 + 0.3, 0), buff=0, color=t.texto_suave, stroke_width=3)
        e, b = always_redraw(onda_e), always_redraw(onda_b)
        rot = VGroup(self.rotulo(r"\mathbf{E}", 48, t.primaria).move_to(self.p(x0 - 0.1, 1.45)),
                     self.rotulo(r"\mathbf{B}", 48, t.secundaria).move_to(self.p(x0 + 0.55, -0.95)),
                     self.rotulo("c", 48, t.texto_suave).move_to(self.p(x1 + 0.2, 0.35)))
        self._guardar(eixo, e, b, rot)
        return Succession(AnimationGroup(Create(eixo), FadeIn(e), FadeIn(b), FadeIn(rot), run_time=0.7),
                          fase.animate(rate_func=linear, run_time=3.0).set_value(4 * PI))


REGISTRO: dict[str, type[Diagrama]] = {
    "pitagoras": Pitagoras,
    "gauss": Gauss,
    "serie_geometrica": SerieGeometrica,
    "circulo_unitario": CirculoUnitario,
    "quadrado_diagonal": QuadradoDiagonal,
    "onda": OndaEletromagnetica,
}


def criar(nome: str, tema: Tema, motor: str, centro, largura: float, altura: float,
          idioma: str = "en") -> Diagrama:
    if nome not in REGISTRO:
        raise ValueError(f"diagrama '{nome}' não existe. Disponíveis: {', '.join(REGISTRO)}")
    return REGISTRO[nome](tema, motor, centro, largura, altura, idioma)


def etapas_validas(nome: str) -> tuple[str, ...]:
    return REGISTRO[nome].ETAPAS + ("sair",)


# diagramas de métodos numéricos, física e astronomia
from eqpost.diagramas_ciencia import EXTRAS  # noqa: E402

REGISTRO.update(EXTRAS)
