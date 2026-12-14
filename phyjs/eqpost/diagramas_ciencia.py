"""Diagramas de métodos numéricos, física e astronomia (registrados em diagramas.REGISTRO)."""
from __future__ import annotations

import numpy as np
from manim import (
    DOWN, LEFT, PI, RIGHT, UP, AnimationGroup, Arc, Arrow, Circle, Create, DashedLine, DashedVMobject, Ellipse,
    Dot, FadeIn, Flash, Indicate, LaggedStart, Line, ParametricFunction, Polygon, Rectangle, Succession,
    Transform, ValueTracker, VGroup, VMobject, always_redraw, linear,
)

from eqpost.diagramas import Diagrama


class Grafico(Diagrama):
    """Diagrama com eixos cartesianos: self.g(x, y) converte dados → tela."""
    X = (0.0, 1.0)
    Y = (0.0, 1.0)
    MARGEM = 0.35

    def g(self, x: float, y: float) -> np.ndarray:
        (x0, x1), (y0, y1), m = self.X, self.Y, self.MARGEM
        u = -self.LARGURA / 2 + m + (x - x0) / (x1 - x0) * (self.LARGURA - 2 * m)
        v = -self.ALTURA / 2 + m + (y - y0) / (y1 - y0) * (self.ALTURA - 2 * m)
        return self.p(u, v)

    def eixos(self) -> VGroup:
        (x0, x1), (y0, y1) = self.X, self.Y
        grupo = VGroup()
        if y0 <= 0 <= y1:
            grupo.add(Arrow(self.g(x0, 0), self.g(x1, 0), buff=0, stroke_width=3, tip_length=0.18,
                            color=self.tema.texto_suave))
        if x0 <= 0 <= x1:
            grupo.add(Arrow(self.g(0, y0), self.g(0, y1), buff=0, stroke_width=3, tip_length=0.18,
                            color=self.tema.texto_suave))
        return grupo

    def curva(self, f, a: float, b: float, cor, largura: float = 5) -> ParametricFunction:
        return ParametricFunction(lambda x: self.g(x, f(x)), t_range=[a, b], color=cor, stroke_width=largura)


# ───────────────────────────── Newton-Raphson ─────────────────────────────

class NewtonRaphson(Grafico):
    """f(x) = x² − 2 e as tangentes que levam x₀ = 2 até √2."""
    ETAPAS = ("curva", "iterar", "raiz")
    LARGURA, ALTURA = 7.0, 5.4
    X, Y = (1.12, 2.3), (-0.9, 2.9)

    @staticmethod
    def f(x):
        return x * x - 2

    def etapa_curva(self):
        t = self.tema
        eixos = self.eixos()
        curva = self.curva(self.f, 1.15, 2.2, t.primaria)
        rot = self.rotulo("f(x) = x^2 - 2", 46, t.primaria).move_to(self.g(1.5, 2.3))
        self._guardar(eixos, curva, rot)
        return Succession(Create(eixos, run_time=0.6), AnimationGroup(Create(curva), FadeIn(rot), run_time=1.0))

    def etapa_iterar(self):
        t = self.tema
        anims, x = [], 2.0
        for n in range(3):
            fx, dfx = self.f(x), 2 * x
            x_novo = x - fx / dfx
            vertical = DashedLine(self.g(x, 0), self.g(x, fx), color=t.texto_suave, stroke_width=3)
            ponto = Dot(self.g(x, fx), radius=0.08, color=t.destaque)
            ext = 0.06
            tangente = Line(self.g(x + 0.1, fx + 0.1 * dfx), self.g(x_novo - ext, -ext * dfx),
                            color=t.secundaria, stroke_width=4)
            marca = Dot(self.g(x_novo, 0), radius=0.07, color=t.verde)
            grupo = [vertical, ponto, tangente, marca]
            if n < 2:
                rot = self.rotulo(f"x_{n}", 40, t.texto).next_to(self.g(x, 0), DOWN if fx > 0 else UP, buff=0.12)
                grupo.append(rot)
            self._guardar(*grupo)
            anims.append(Succession(AnimationGroup(Create(vertical), FadeIn(ponto), *([FadeIn(grupo[4])] if n < 2 else [])),
                                    Create(tangente), FadeIn(marca, scale=1.5), run_time=1.5))
            x = x_novo
        return Succession(*anims)

    def etapa_raiz(self):
        raiz = np.sqrt(2)
        rot = self.rotulo(r"\sqrt{2}", 46, self.tema.verde).next_to(self.g(raiz, 0), UP + LEFT, buff=0.1)
        self._guardar(rot)
        return AnimationGroup(FadeIn(rot, scale=1.3), Flash(self.g(raiz, 0), color=self.tema.verde), run_time=1.0)


# ───────────────────────────── Monte Carlo para π ─────────────────────────────

class MonteCarloPi(Diagrama):
    """Pontos aleatórios num quadrado: a fração dentro do círculo tende a π/4."""
    ETAPAS = ("quadrado", "sortear")
    LARGURA, ALTURA = 5.4, 6.4
    LOTES = (20, 80, 200, 400, 800)
    SEMENTE = 19  # converge de cima: 3.8 → 3.32 → 3.25 → 3.17 → 3.1413

    def etapa_quadrado(self):
        t, L = self.tema, 4.4
        self.c = self.p(0, 0.7)
        self.r = L / 2 * self.k
        quad = Rectangle(width=L * self.k, height=L * self.k, color=t.texto, stroke_width=4).move_to(self.c)
        circ = Circle(radius=self.r, color=t.primaria, stroke_width=4).move_to(self.c)
        self._guardar(quad, circ)
        return AnimationGroup(Create(quad), Create(circ), run_time=1.0)

    def _contador(self, dentro: int, total: int):
        est = 4 * dentro / total
        num = f"{est:.4f}".replace(".", "," if self.idioma == "pt" else ".")  # vírgula decimal em pt
        texto = self.legenda(f"π ≈ {num}   (N = {total})", 34, self.tema.texto)
        return texto.move_to(self.p(0, -2.55))

    def etapa_sortear(self):
        t = self.tema
        rng = np.random.default_rng(self.SEMENTE)
        dentro = total = 0
        contador = None
        anims = []
        for n in self.LOTES:
            pts = rng.uniform(-1, 1, size=(n, 2))
            dentro_lote = (pts ** 2).sum(axis=1) <= 1
            pontos = VGroup(*[
                Dot(self.c + self.r * np.array([x, y, 0]), radius=0.035 if total > 100 else 0.05,
                    color=t.verde if d else t.destaque)
                for (x, y), d in zip(pts, dentro_lote)
            ])
            dentro += int(dentro_lote.sum())
            total += n
            novo = self._contador(dentro, total)
            self._guardar(pontos)
            if contador is None:
                contador = novo
                self._guardar(contador)
                anims.append(AnimationGroup(FadeIn(pontos, lag_ratio=0.05), FadeIn(contador), run_time=0.9))
            else:
                anims.append(AnimationGroup(FadeIn(pontos, lag_ratio=0.002), Transform(contador, novo), run_time=0.9))
        return Succession(*anims)


# ───────────────────────────── Método de Euler (EDO) ─────────────────────────────

class MetodoEuler(Grafico):
    """y' = y, y(0) = 1: polígono de Euler (h = 0,5 e h = 0,1) contra a solução exata eˣ."""
    ETAPAS = ("eixos", "passos", "exata", "refinar")
    LARGURA, ALTURA = 7.0, 5.4
    X, Y = (-0.15, 2.5), (-0.4, 8.0)

    def _poligono(self, h: float, cor, raio: float):
        xs, ys = [0.0], [1.0]
        for _ in range(round(2 / h)):
            ys.append(ys[-1] + h * ys[-1])
            xs.append(xs[-1] + h)
        linha = VMobject(color=cor, stroke_width=4).set_points_as_corners([self.g(x, y) for x, y in zip(xs, ys)])
        pontos = VGroup(*[Dot(self.g(x, y), radius=raio, color=cor) for x, y in zip(xs, ys)])
        return linha, pontos, ys[-1]

    def etapa_eixos(self):
        eixos = self.eixos()
        rot = VGroup(self.rotulo("x", 40, self.tema.texto_suave).next_to(self.g(2.5, 0), DOWN, buff=0.1),
                     self.rotulo("y", 40, self.tema.texto_suave).next_to(self.g(0, 8.0), LEFT, buff=0.1),
                     self.rotulo("2", 36, self.tema.texto_suave).next_to(self.g(2, 0), DOWN, buff=0.1))
        inicio = Dot(self.g(0, 1), radius=0.08, color=self.tema.primaria)
        self._guardar(eixos, rot, inicio)
        return AnimationGroup(Create(eixos), FadeIn(rot), FadeIn(inicio, scale=1.5), run_time=1.0)

    def etapa_passos(self):
        linha, pontos, final = self._poligono(0.5, self.tema.primaria, 0.075)
        rot = self.rotulo(self.dec("h=0.5"), 38, self.tema.primaria).next_to(self.g(2, final), RIGHT, buff=0.12)
        self._guardar(linha, pontos, rot)
        return Succession(AnimationGroup(Create(linha), LaggedStart(*[FadeIn(d) for d in pontos], lag_ratio=0.3),
                                         run_time=2.2), FadeIn(rot))

    def etapa_exata(self):
        curva = self.curva(np.exp, 0, 2.0, self.tema.secundaria)
        rot = self.rotulo("e^x", 42, self.tema.secundaria).next_to(self.g(2, np.exp(2)), UP + LEFT, buff=0.06)
        self._guardar(curva, rot)
        return AnimationGroup(Create(curva, run_time=1.4), FadeIn(rot))

    def etapa_refinar(self):
        linha, pontos, final = self._poligono(0.1, self.tema.verde, 0.04)
        rot = self.rotulo(self.dec("h=0.1"), 38, self.tema.verde).next_to(self.g(2, final), RIGHT, buff=0.12)
        self._guardar(linha, pontos, rot)
        return AnimationGroup(Create(linha, run_time=1.8), FadeIn(pontos, lag_ratio=0.05, run_time=1.8), FadeIn(rot))


# ───────────────────────────── Regra dos trapézios ─────────────────────────────

class Trapezios(Grafico):
    """Área sob y = x² em [0, 1] aproximada por 4 e depois 8 trapézios."""
    ETAPAS = ("curva", "trapezios", "refinar")
    LARGURA, ALTURA = 6.6, 5.4
    X, Y = (-0.1, 1.15), (-0.12, 1.12)

    @staticmethod
    def f(x):
        return x * x

    def _trapezios(self, n: int, cor):
        h = 1 / n
        return VGroup(*[
            Polygon(self.g(i * h, 0), self.g((i + 1) * h, 0), self.g((i + 1) * h, self.f((i + 1) * h)),
                    self.g(i * h, self.f(i * h)), stroke_color=self.tema.fundo, stroke_width=2,
                    fill_color=cor, fill_opacity=0.6)
            for i in range(n)
        ])

    def etapa_curva(self):
        t = self.tema
        eixos = self.eixos()
        curva = self.curva(self.f, 0, 1.06, t.primaria)
        rot = self.rotulo("y = x^2", 44, t.primaria).move_to(self.g(0.42, 0.85))
        marca = VGroup(DashedLine(self.g(1, 0), self.g(1, 1), color=t.texto_suave, stroke_width=2),
                       self.rotulo("1", 36, t.texto_suave).next_to(self.g(1, 0), DOWN, buff=0.1))
        self._guardar(eixos, marca, curva, rot)
        return Succession(Create(eixos, run_time=0.5), AnimationGroup(Create(curva), FadeIn(rot), FadeIn(marca), run_time=1.0))

    def etapa_trapezios(self):
        self.trap = self._trapezios(4, self.tema.secundaria)
        self._guardar(self.trap)
        return LaggedStart(*[FadeIn(tr, shift=UP * 0.2) for tr in self.trap], lag_ratio=0.3, run_time=1.6)

    def etapa_refinar(self):
        novos = self._trapezios(8, self.tema.verde)
        antigos = self.trap
        self.grupo.remove(antigos)
        self.trap = novos
        self._guardar(novos)
        from manim import FadeOut
        return Succession(FadeOut(antigos, run_time=0.4),
                          LaggedStart(*[FadeIn(tr, shift=UP * 0.2) for tr in novos], lag_ratio=0.2, run_time=1.4))


# ───────────────────────────── Órbita (Kepler/Newton) ─────────────────────────────

class Orbita(Diagrama):
    """Planeta em órbita circular: raio r, velocidade v, força F apontando para o Sol."""
    ETAPAS = ("orbita", "forca", "periodo")
    LARGURA, ALTURA = 6.4, 6.0
    R = 2.3

    def pos(self):
        a = self.ang.get_value()
        return self.p(self.R * np.cos(a), self.R * np.sin(a))

    def etapa_orbita(self):
        t = self.tema
        self.ang = ValueTracker(PI / 5)
        sol = VGroup(*[Circle(radius=r * self.k, stroke_width=0, fill_color=t.primaria, fill_opacity=o)
                       .move_to(self.p(0, 0)) for r, o in ((0.62, 0.12), (0.45, 0.25), (0.3, 1.0))])
        trilha = DashedVMobject(Circle(radius=self.R * self.k, color=t.texto_suave, stroke_width=2)
                                .move_to(self.p(0, 0)), num_dashes=60)
        planeta = always_redraw(lambda: Dot(self.pos(), radius=0.13, color=t.secundaria))
        raio = always_redraw(lambda: Line(self.p(0, 0), self.pos(), color=t.texto_suave, stroke_width=2.5))
        rot_r = always_redraw(lambda: self.legenda("r", 34, t.texto).move_to(
            (self.p(0, 0) + self.pos()) / 2 + 0.25 * np.array([-np.sin(self.ang.get_value()), np.cos(self.ang.get_value()), 0])))
        self._guardar(trilha, sol, raio, rot_r, planeta)
        return Succession(AnimationGroup(FadeIn(sol, scale=0.5), Create(trilha), run_time=0.8),
                          AnimationGroup(FadeIn(planeta), FadeIn(raio), FadeIn(rot_r), run_time=0.4),
                          self.ang.animate(rate_func=linear, run_time=2.0).set_value(PI / 5 + 2 * PI / 3))

    def etapa_forca(self):
        t = self.tema

        def seta_v():
            a = self.ang.get_value()
            d = np.array([-np.sin(a), np.cos(a), 0]) * 1.2 * self.k
            return Arrow(self.pos(), self.pos() + d, buff=0, color=t.verde, stroke_width=5)

        def seta_f():
            return Arrow(self.pos(), self.pos() + (self.p(0, 0) - self.pos()) * 0.5, buff=0,
                         color=t.destaque, stroke_width=5)

        def perp(sinal):
            a = self.ang.get_value()
            return sinal * np.array([-np.sin(a), np.cos(a), 0])

        v, f = always_redraw(seta_v), always_redraw(seta_f)
        rot_v = always_redraw(lambda: self.rotulo("v", 40, t.verde).move_to(seta_v().get_end() + 0.3 * perp(1)))
        rot_f = always_redraw(lambda: self.rotulo("F", 40, t.destaque).move_to(
            self.pos() + (self.p(0, 0) - self.pos()) * 0.25 + 0.32 * perp(-1)))
        self._guardar(v, f, rot_v, rot_f)
        return Succession(AnimationGroup(FadeIn(v), FadeIn(f), FadeIn(rot_v), FadeIn(rot_f), run_time=0.6),
                          self.ang.animate(rate_func=linear, run_time=1.6).set_value(self.ang.get_value() + PI / 2))

    def etapa_periodo(self):
        inicio = self.ang.get_value()
        arco = always_redraw(lambda: Arc(radius=(self.R + 0.35) * self.k, start_angle=inicio,
                                         angle=self.ang.get_value() - inicio, arc_center=self.p(0, 0),
                                         color=self.tema.primaria, stroke_width=5))
        rot = self.rotulo("T", 48, self.tema.primaria).move_to(self.p(0, -self.R - 0.75))
        self._guardar(arco, rot)
        return Succession(FadeIn(arco, run_time=0.1),
                          self.ang.animate(rate_func=linear, run_time=2.4).set_value(inicio + 2 * PI),
                          FadeIn(rot, scale=1.4))


# ───────────────────────────── Paralaxe ─────────────────────────────

class Paralaxe(Diagrama):
    """A Terra em lados opostos da órbita vê uma estrela próxima mudar de posição: ângulo p."""
    ETAPAS = ("mostrar", "angulo")
    LARGURA, ALTURA = 6.6, 6.0

    def etapa_mostrar(self):
        t = self.tema
        self.sol_pos = self.p(0, -1.7)
        self.estrela_pos = self.p(0, 2.2)
        self.raio = 2.3
        sol = Dot(self.sol_pos, radius=0.16, color=t.primaria)
        orbita = DashedVMobject(Ellipse(width=2 * self.raio * self.k, height=0.8 * self.raio * self.k,
                                        color=t.texto_suave, stroke_width=2).move_to(self.sol_pos), num_dashes=44)
        self.t_jan = self.sol_pos + self.k * np.array([-self.raio, 0, 0])
        self.t_jul = self.sol_pos + self.k * np.array([self.raio, 0, 0])
        terras = VGroup(Dot(self.t_jan, radius=0.1, color=t.secundaria), Dot(self.t_jul, radius=0.1, color=t.secundaria))
        rot = VGroup(self.legenda("Sun", 26, t.primaria).next_to(sol, DOWN, buff=0.12),
                     self.legenda("Jan", 24, t.secundaria).next_to(terras[0], DOWN, buff=0.12),
                     self.legenda("Jul", 24, t.secundaria).next_to(terras[1], DOWN, buff=0.12))
        estrela = Dot(self.estrela_pos, radius=0.12, color=t.texto)
        rng = np.random.default_rng(3)
        fundo = VGroup(*[Dot(self.p(x, 2.75 + y), radius=0.03, color=t.texto_suave)
                         for x, y in zip(rng.uniform(-3, 3, 18), rng.uniform(-0.25, 0.25, 18))])
        self._guardar(fundo, orbita, sol, terras, rot, estrela)
        return Succession(AnimationGroup(FadeIn(fundo), Create(orbita), FadeIn(sol), run_time=0.8),
                          AnimationGroup(FadeIn(terras), FadeIn(rot), FadeIn(estrela, scale=2), run_time=0.7))

    def etapa_angulo(self):
        t = self.tema
        l_sol = Line(self.estrela_pos, self.sol_pos, color=t.texto_suave, stroke_width=2.5)
        l_jan = DashedLine(self.estrela_pos, self.t_jan, color=t.secundaria, stroke_width=3)
        l_jul = DashedLine(self.estrela_pos, self.t_jul, color=t.secundaria, stroke_width=3)
        base = Line(self.sol_pos, self.t_jul, color=t.verde, stroke_width=5)
        a1 = np.arctan2(*(self.sol_pos - self.estrela_pos)[[1, 0]])
        a2 = np.arctan2(*(self.t_jul - self.estrela_pos)[[1, 0]])
        arco = Arc(radius=1.3 * self.k, start_angle=a1, angle=a2 - a1, arc_center=self.estrela_pos,
                   color=t.destaque, stroke_width=5)
        meio = (a1 + a2) / 2
        rot_p = self.rotulo("p", 44, t.destaque).move_to(
            self.estrela_pos + 1.75 * self.k * np.array([np.cos(meio), np.sin(meio), 0]))
        rot_d = self.rotulo("d", 44, t.texto).move_to((self.estrela_pos + self.sol_pos) / 2 + self.k * np.array([-0.35, 0, 0]))
        rot_ua = self.legenda("1 AU", 26, t.verde).next_to(base, UP, buff=0.08)
        self._guardar(l_sol, l_jan, l_jul, base, arco, rot_p, rot_d, rot_ua)
        return Succession(AnimationGroup(Create(l_jan), Create(l_jul), run_time=0.8),
                          AnimationGroup(Create(l_sol), Create(base), FadeIn(rot_d), FadeIn(rot_ua), run_time=0.7),
                          AnimationGroup(Create(arco), FadeIn(rot_p, scale=1.5), run_time=0.6))


# ───────────────────────────── Expansão do Universo (Hubble) ─────────────────────────────

class Expansao(Diagrama):
    """Galáxias se afastam de nós; quanto mais longe, mais rápido (v = H₀ d)."""
    ETAPAS = ("galaxias", "expandir")
    LARGURA, ALTURA = 7.0, 5.2
    FATOR = 1.6

    def etapa_galaxias(self):
        t = self.tema
        rng = np.random.default_rng(11)
        pts = []
        while len(pts) < 26:
            x, y = rng.uniform(-2.1, 2.1), rng.uniform(-1.5, 1.5)
            if 0.5 < np.hypot(x, y) and all(np.hypot(x - a, y - b) > 0.55 for a, b in pts):
                pts.append((x, y))
        self.pts = pts
        self.galaxias = VGroup(*[Dot(self.p(x, y), radius=0.07, color=t.secundaria) for x, y in pts])
        self.nos = Dot(self.p(0, 0), radius=0.11, color=t.primaria)
        rot = self.legenda("us", 26, t.primaria).next_to(self.nos, DOWN, buff=0.1)
        self._guardar(self.galaxias, self.nos, rot)
        return AnimationGroup(FadeIn(self.galaxias, lag_ratio=0.05), FadeIn(self.nos, scale=2), FadeIn(rot), run_time=1.2)

    def etapa_expandir(self):
        t = self.tema
        fantasmas = self.galaxias.copy().set_opacity(0.25)
        movimentos = [g.animate.move_to(self.p(x * self.FATOR, y * self.FATOR))
                      for g, (x, y) in zip(self.galaxias, self.pts)]
        dist = sorted(range(len(self.pts)), key=lambda i: np.hypot(*self.pts[i]))
        escolhidas = [dist[1], dist[len(dist) // 2], dist[-1]]
        setas = VGroup(*[Arrow(self.p(*self.pts[i]), self.p(self.pts[i][0] * self.FATOR, self.pts[i][1] * self.FATOR),
                               buff=0.05, color=t.verde, stroke_width=5, max_tip_length_to_length_ratio=0.3)
                         for i in escolhidas])
        self._guardar(fantasmas, setas)
        return Succession(FadeIn(fantasmas, run_time=0.2), AnimationGroup(*movimentos, run_time=2.0),
                          LaggedStart(*[Create(s) for s in setas], lag_ratio=0.3, run_time=1.0))


# ───────────────────────────── Corpo negro (lei de Wien) ─────────────────────────────

class CorpoNegro(Grafico):
    """Curvas de Planck normalizadas para 3 temperaturas; o pico anda para o azul quando T sobe."""
    ETAPAS = ("curvas", "picos")
    LARGURA, ALTURA = 7.0, 5.4
    X, Y = (0, 2000), (-0.12, 1.18)
    TEMPERATURAS = ((3500, "#FF7B54"), (5800, "#FFE29A"), (12000, "#8EC5FF"))
    B_WIEN = 2.898e6  # nm·K

    @staticmethod
    def planck(lam_nm: float, T: float) -> float:
        lam = lam_nm * 1e-9
        return 1 / (lam ** 5 * (np.exp(1.4388e-2 / (lam * T)) - 1))

    def etapa_curvas(self):
        t = self.tema
        eixos = self.eixos()
        faixa = Rectangle(width=abs(self.g(750, 0)[0] - self.g(380, 0)[0]), height=0.14, stroke_width=0)
        faixa.set_fill(color=["#8B5CF6", "#3B82F6", "#22C55E", "#FACC15", "#F97316", "#EF4444"], opacity=0.9)
        faixa.set_sheen_direction(RIGHT).move_to((self.g(380, -0.06) + self.g(750, -0.06)) / 2)
        fim_x = self.g(2000, 0)
        rot_x = self.legenda("wavelength (nm)", 24).next_to(fim_x, DOWN, buff=0.18).align_to(fim_x, RIGHT)
        rot_vis = self.legenda("visible", 22).next_to(faixa, DOWN, buff=0.06)
        # em pt o rótulo do eixo é longo e encostava no "visível" (Wien, 13/12/2026): desce uma linha
        if rot_x.get_left()[0] < rot_vis.get_right()[0] + 0.25:
            rot_x.next_to(rot_vis, DOWN, buff=0.12).align_to(fim_x, RIGHT)
        curvas = VGroup()
        for T, cor in self.TEMPERATURAS:
            pico = self.planck(self.B_WIEN / T, T)
            curvas.add(self.curva(lambda x, T=T, pico=pico: self.planck(max(x, 60), T) / pico, 60, 2000, cor, 4))
        rot_n = self.legenda("normalized", 22).move_to(self.g(1600, 1.05))
        self._guardar(eixos, faixa, rot_x, rot_vis, curvas, rot_n)
        return Succession(AnimationGroup(Create(eixos), FadeIn(faixa), FadeIn(rot_x), FadeIn(rot_vis), run_time=0.7),
                          LaggedStart(*[Create(c) for c in curvas], lag_ratio=0.4, run_time=2.0), FadeIn(rot_n))

    def etapa_picos(self):
        anims = []
        for n, (T, cor) in enumerate(reversed(self.TEMPERATURAS)):
            lam = self.B_WIEN / T
            linha = DashedLine(self.g(lam, 0), self.g(lam, 1), color=cor, stroke_width=3)
            marca = Line(self.g(1350, 0.88 - 0.15 * n), self.g(1450, 0.88 - 0.15 * n), color=cor, stroke_width=5)
            rot = self.legenda(f"{T:,} K".replace(",", " "), 24, cor).next_to(marca, RIGHT, buff=0.12)
            self._guardar(linha, marca, rot)
            anims.append(AnimationGroup(Create(linha), FadeIn(marca), FadeIn(rot)))
        return LaggedStart(*anims, lag_ratio=0.4, run_time=1.6)


EXTRAS = {
    "newton_raphson": NewtonRaphson,
    "monte_carlo_pi": MonteCarloPi,
    "metodo_euler": MetodoEuler,
    "trapezios": Trapezios,
    "orbita": Orbita,
    "paralaxe": Paralaxe,
    "expansao": Expansao,
    "corpo_negro": CorpoNegro,
}
