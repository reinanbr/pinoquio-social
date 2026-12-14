"""Cena vertical base: fundo, selo, marca d'água, ritmo (leitura/narração) e encerramento."""
from __future__ import annotations

import numpy as np
from manim import (
    BOLD, DOWN, LEFT, ORIGIN, RIGHT, UP, Animation, Circle, Dot, Ellipse, FadeIn, FadeOut, Line, Paragraph,
    ParametricFunction, Rectangle, ReplacementTransform, RoundedRectangle, Scene, Succession, Text, TransformMatchingShapes,
    VGroup, Write,
)

from eqpost import diagramas, formula, textos
from eqpost.config import marca_canal
from eqpost.estilo import DESVIO_X, LARGURA_UTIL, LAYOUT, Tema, preparar_texto, tempo_leitura

PESO_NOTA = "MEDIUM"


class CenaBase(Scene):
    def __init__(self, item, cfg: dict, narrador=None, **kwargs):
        self.item = item
        self.cfg = cfg
        self.tema = Tema.de_config(cfg)
        self.motor = formula.motor(cfg)
        self.narrador = narrador
        self.diagrama: diagramas.Diagrama | None = None
        self.instante_capa: float | None = None
        super().__init__(**kwargs)

    # ───────────── elementos ─────────────

    def texto(self, s: str, tamanho: float = 40, cor=None, largura_max: float = LARGURA_UTIL,
              peso=BOLD, cor_enfase=None) -> Paragraph:
        """Parágrafo centralizado, com quebra automática e *ênfase* colorida."""
        chars = max(10, int(largura_max / (tamanho * 0.0068)))
        final, intervalos = preparar_texto(s, chars)
        t2c = {f"[{a}:{b}]": cor_enfase or self.tema.primaria for a, b in intervalos}
        mob = Paragraph(*final.split("\n"), font=self.tema.fonte, font_size=tamanho,
                        color=cor or self.tema.texto, weight=peso, alignment="center",
                        t2c=t2c, disable_ligatures=True)
        if mob.width > largura_max:
            mob.scale_to_fit_width(largura_max)
        return mob

    def formula(self, tex, tamanho: float = 72, cor=None, largura_max: float = LARGURA_UTIL,
                altura_max: float | None = None):
        mob = formula.criar(tex, cor or self.tema.texto, tamanho, self.motor)
        if mob.width > largura_max:
            mob.scale_to_fit_width(largura_max)
        if altura_max and mob.height > altura_max:
            mob.scale_to_fit_height(altura_max)
        return mob

    def selo(self, rotulo: str, cor_fundo=None, tamanho: float = 26) -> VGroup:
        """Selo (rótulo curto): o formato muda com o estilo do post (tema.selo)."""
        cor = cor_fundo or self.tema.destaque
        forma = self.tema.selo
        cor_texto = self.tema.fundo if forma in ("pilula", "faixa") else cor
        t = Text(rotulo, font=self.tema.fonte, font_size=tamanho, weight=BOLD, color=cor_texto)
        if forma == "etiqueta":  # texto com traço embaixo e colchetes de planta técnica
            traco = Line(LEFT * (t.width / 2 + 0.25), RIGHT * (t.width / 2 + 0.25)).set_stroke(cor, 4)
            traco.next_to(t, DOWN, buff=0.12)
            cantos = VGroup(*[
                VGroup(Line(ORIGIN, RIGHT * 0.22 * sx), Line(ORIGIN, UP * 0.22 * sy)).move_to(
                    t.get_center() + RIGHT * sx * (t.width / 2 + 0.35) + UP * sy * (t.height / 2 + 0.2),
                    aligned_edge=(LEFT if sx < 0 else RIGHT) + (DOWN if sy < 0 else UP))
                for sx in (-1, 1) for sy in (-1, 1)
            ]).set_stroke(cor, 3, opacity=0.8)
            return VGroup(traco, cantos, t)
        raio = {"pilula": 0.2, "faixa": 0.0, "contorno": 0.28}.get(forma, 0.2)
        caixa = RoundedRectangle(corner_radius=raio, width=t.width + 0.6, height=t.height + 0.34)
        if forma == "contorno":
            caixa.set_fill(cor, opacity=0.12).set_stroke(cor, 3.5)
        else:
            caixa.set_fill(cor, opacity=1).set_stroke(width=0)
        grupo = VGroup(caixa, t.move_to(caixa))
        if forma == "faixa":  # faixa reta com um filete de cor à esquerda
            filete = Rectangle(width=0.12, height=caixa.height, fill_color=self.tema.primaria
                               if cor != self.tema.primaria else self.tema.secundaria,
                               fill_opacity=1, stroke_width=0).next_to(caixa, LEFT, buff=0.08)
            grupo.add(filete)
        return grupo

    @property
    def astronomia(self) -> bool:
        return self.item.categoria == "astronomia"

    def _brilho(self) -> VGroup:
        t = self.tema
        if t.brilho <= 0:
            return VGroup()
        return VGroup(*[
            Circle(radius=r, stroke_width=0, fill_color=t.secundaria, fill_opacity=t.brilho).move_to(UP * 1.5)
            for r in (2.5, 3.6, 4.8)
        ])

    def _fundo(self) -> VGroup:
        t = self.tema
        if self.astronomia and not t.claro:  # astronomia: o fundo é um pedaço real do céu (sem rótulos)
            from eqpost.carta_ceu import fundo_estrelado, regiao_fundo
            moldura = self._padrao(t.padrao) if t.padrao in ("giz", "milimetrado") else VGroup()
            if t.padrao == "milimetrado":
                moldura = moldura[-1]  # só a moldura: a grade brigaria com as estrelas
            elif t.padrao == "giz":
                moldura = moldura[-1]
            return VGroup(fundo_estrelado(t, regiao_fundo(self.item)), moldura, self._brilho())
        return VGroup(self._padrao(t.padrao), self._brilho())

    def _padrao(self, nome: str) -> VGroup:
        """Desenho do fundo, por estilo (quadro Manim: x de -4.5 a 4.5, y de -8 a 8).
        O conteúdo fica em x ∈ [-3.6, 3.6] e y ∈ [-4.6, 6.6]; enfeites fortes só fora disso."""
        t = self.tema
        if nome == "grade":
            return VGroup(
                *[Line([x, -8.5, 0], [x, 8.5, 0]) for x in range(-5, 6)],
                *[Line([-5, y, 0], [5, y, 0]) for y in range(-9, 10)],
            ).set_stroke(t.grade, 1.4, opacity=0.55)
        if nome == "caderno":  # pauta azul + margem vermelha dupla
            pauta = VGroup(*[Line([-5, y, 0], [5, y, 0]) for y in np.arange(-8.2, 8.4, 0.62)])
            pauta.set_stroke(t.grade, 2, opacity=0.9)
            margem = VGroup(Line([-4.05, -8.5, 0], [-4.05, 8.5, 0]), Line([-3.93, -8.5, 0], [-3.93, 8.5, 0]))
            margem.set_stroke(t.destaque, 2, opacity=0.35)
            return VGroup(pauta, margem)
        if nome == "pontos":
            return VGroup(*[
                Dot([x, y, 0], radius=0.032, color=t.grade)
                for x in np.arange(-4.5, 4.51, 0.5) for y in np.arange(-8, 8.01, 0.5)
            ])
        if nome == "milimetrado":  # papel milimetrado: linha fina a cada 0,25 e forte a cada 1
            finas = VGroup(
                *[Line([x, -8.5, 0], [x, 8.5, 0]) for x in np.arange(-4.75, 4.8, 0.25) if abs(x % 1) > 1e-6],
                *[Line([-5, y, 0], [5, y, 0]) for y in np.arange(-8.25, 8.3, 0.25) if abs(y % 1) > 1e-6],
            ).set_stroke(t.grade, 0.8, opacity=0.35)
            fortes = VGroup(
                *[Line([x, -8.5, 0], [x, 8.5, 0]) for x in range(-4, 5)],
                *[Line([-5, y, 0], [5, y, 0]) for y in range(-8, 9)],
            ).set_stroke(t.grade, 1.8, opacity=0.6)
            moldura = Rectangle(width=8.5, height=15.5).set_stroke(t.texto_suave, 2, opacity=0.5)
            return VGroup(finas, fortes, moldura)
        if nome == "giz":  # manchas de giz apagado + moldura de madeira
            rng = np.random.default_rng(7)
            manchas = VGroup()
            for _ in range(9):
                c = [rng.uniform(-4, 4), rng.uniform(-7.5, 7.5), 0]
                w, h = rng.uniform(2.5, 5.5), rng.uniform(0.8, 2.0)
                for k in range(3):
                    manchas.add(Ellipse(width=w * (1 - 0.25 * k), height=h * (1 - 0.25 * k), stroke_width=0,
                                        fill_color=t.texto, fill_opacity=0.018).move_to(c).rotate(rng.uniform(-0.4, 0.4)))
            moldura = Rectangle(width=9.0, height=16.0).set_stroke("#6B4A2B", 22, opacity=0.9)
            return VGroup(manchas, moldura)
        if nome == "colunas":  # jornal: fio duplo no alto, fios de coluna nas laterais, fio no pé
            topo = VGroup(Line([-4.2, 7.25, 0], [4.2, 7.25, 0]).set_stroke(t.texto, 4),
                          Line([-4.2, 7.08, 0], [4.2, 7.08, 0]).set_stroke(t.texto, 1.2))
            colunas = VGroup(*[Line([x, -4.9, 0], [x, 6.95, 0]) for x in (-4.05, 4.05)]).set_stroke(t.grade, 1.4)
            pe = Line([-4.2, -4.9, 0], [4.2, -4.9, 0]).set_stroke(t.texto, 2.2)
            texto_falso = VGroup(*[  # "colunas de texto" cinza no rodapé (zona coberta pela interface do app)
                Line([x0, y, 0], [x0 + w, y, 0])
                for x0 in (-4.1, -1.3, 1.5) for y, w in zip(np.arange(-5.3, -7.9, -0.28),
                                                            [2.5, 2.4, 2.5, 2.1, 2.5, 2.3, 2.5, 1.6, 2.4, 2.5])
            ]).set_stroke(t.grade, 3.2, opacity=0.55)
            return VGroup(topo, colunas, pe, texto_falso)
        if nome == "poster":  # pôster suíço: círculo e barra chapados, fora da área do conteúdo
            circulo = Circle(radius=3.4, stroke_width=0, fill_color=t.grade, fill_opacity=1).move_to([3.3, -7.4, 0])
            barra = Rectangle(width=0.32, height=16.5, stroke_width=0, fill_color=t.texto, fill_opacity=1)
            barra.move_to([-4.34, 0, 0])
            listras = VGroup(*[Line([x, 8.4, 0], [x + 1.6, 6.8, 0]) for x in np.arange(1.9, 5.2, 0.32)])
            listras.set_stroke(t.secundaria, 5, opacity=0.9)
            return VGroup(circulo, barra, listras)
        if nome == "topografia":  # curvas de nível de dois "morros" fora do quadro
            rng = np.random.default_rng(11)
            curvas = VGroup()
            for cx, cy, n in ((-3.8, -7.6, 11), (4.4, 7.4, 9)):
                fases = rng.uniform(0, 2 * np.pi, 3)
                for k in range(1, n + 1):
                    r0 = 0.55 * k
                    def ponto(a, r0=r0, f=fases, cx=cx, cy=cy):
                        r = r0 * (1 + 0.13 * np.sin(3 * a + f[0]) + 0.07 * np.sin(5 * a + f[1])
                                  + 0.05 * np.sin(2 * a + f[2]))
                        return np.array([cx + r * np.cos(a), cy + r * np.sin(a), 0])
                    curvas.add(ParametricFunction(ponto, t_range=[0, 2 * np.pi, 0.05]))
            return curvas.set_stroke(t.grade, 2.2, opacity=0.95)
        if nome == "aneis":
            return VGroup(*[Circle(radius=r).move_to(UP * 1.5) for r in np.arange(1.0, 12, 0.9)]).set_stroke(
                t.grade, 1.6, opacity=0.8)
        return VGroup()

    def setup(self):
        self.camera.background_color = self.tema.fundo
        # a câmera anda DESVIO_X para a direita: o conteúdo (centrado em x=0) fica longe dos botões
        # da direita; o fundo anda junto e continua preso às bordas do quadro (estilo.py)
        self.camera.frame_center = np.array([DESVIO_X, 0.0, 0.0])
        self.add(self._fundo().shift(RIGHT * DESVIO_X))
        rotulo = textos.selo(self.item, self.cfg)
        self.selo_topo = self.selo(rotulo).move_to(UP * LAYOUT.selo_y) if rotulo else VGroup()
        self.marca = Text(marca_canal(self.cfg), font=self.tema.fonte, font_size=LAYOUT.marca_fonte, weight=BOLD,
                          color=self.tema.texto_suave).set_opacity(0.6)
        m = LAYOUT.marca_margem   # canto inferior esquerdo (quadro: x de -4.5 a 4.5, y de -8 a 8)
        self.marca.move_to([-4.5 + DESVIO_X + m + self.marca.width / 2, -8 + m + self.marca.height / 2, 0])
        self.add(self.selo_topo, self.marca)

    # ───────────── ritmo ─────────────

    def batida(self, *anims: Animation | None, fala: str | None = None, minimo: float = 0.0):
        """Toca as animações juntas e segura a tela o tempo da narração (ou de leitura)."""
        inicio = self.time
        alvo = 0.0
        audio = self.narrador.obter(fala) if (self.narrador and fala) else None
        if audio:
            self.add_sound(str(audio.caminho))
            alvo = audio.duracao + 0.35
        elif fala:
            alvo = tempo_leitura(fala, self.cfg)
        anims = [a for a in anims if a is not None]
        if anims:
            self.play(*anims)
        alvo = max(alvo, minimo)
        restante = alvo - (self.time - inicio)
        if restante > 0.02:
            self.wait(restante)

    def limpar(self, *mobs, tempo: float = 0.35) -> None:
        """Tira da tela o bloco de informação que sai ANTES de o próximo entrar (pedido do usuário em
        14/12/2026: na troca, o texto velho e o novo ficavam um por cima do outro)."""
        mobs = [m for m in mobs if m is not None]
        if mobs:
            self.play(*[FadeOut(m, shift=UP * 0.2) for m in mobs], run_time=tempo)

    def curiosidades(self, rotulo: str, topo: float, piso: float, tamanho: float = 36):
        """Mostra as curiosidades do roteiro uma de cada vez sob o mesmo selo (pedido de 14/12/2026:
        "quanto mais curiosidades melhor"). `topo`/`piso`: faixa vertical livre. Devolve o que ficou
        na tela (selo + última curiosidade)."""
        lista = self.item.lista_curiosidades()
        if not lista:
            return []
        total = len(lista)
        selo = None
        texto_mob = None
        for k, cur in enumerate(lista):
            nome = rotulo if total == 1 else f"{rotulo} {k + 1}/{total}"
            novo_selo = self.selo(nome, self.tema.verde, 24)
            novo_texto = self.texto(cur, tamanho, peso=PESO_NOTA)
            bloco = VGroup(novo_selo, novo_texto).arrange(DOWN, buff=0.35)
            if bloco.height > topo - piso:
                bloco.scale_to_fit_height(topo - piso)
            bloco.move_to(UP * (topo - bloco.height / 2))
            self.limpar(selo, texto_mob)     # a anterior sai antes (sem sobreposição)
            self.batida(FadeIn(bloco, shift=UP * 0.3), fala=cur, minimo=2.2)
            if k == 0 and self.instante_capa is None:
                self.instante_capa = max(0.0, self.time - 0.1)   # capa: resultado + 1ª curiosidade
            selo, texto_mob = novo_selo, novo_texto
        return [selo, texto_mob]

    def transicao(self, atual, nova, modo: str) -> Animation:
        if atual is None:
            return Write(nova, run_time=1.2)
        if modo == "reescrever":
            return Succession(FadeOut(atual, shift=UP * 0.3, run_time=0.4), Write(nova, run_time=1.0))
        if modo == "substituir":
            return ReplacementTransform(atual, nova, run_time=1.0)
        return TransformMatchingShapes(atual, nova, run_time=1.2)

    # ───────────── diagrama ─────────────

    @property
    def diagrama_visivel(self) -> bool:
        return self.diagrama is not None and len(self.diagrama.grupo) > 0

    def etapa_diagrama(self, nome: str, centro, largura: float, altura: float) -> Animation:
        if self.diagrama is None:
            if not self.item.diagrama:
                raise ValueError(f"{self.item.id}: etapa '{nome}' usada, mas o item não define 'diagrama'")
            self.diagrama = diagramas.criar(self.item.diagrama, self.tema, self.motor, centro, largura, altura,
                                            self.cfg.get("idioma", "en"))
        return self.diagrama.etapa(nome)

    # ───────────── encerramento ─────────────

    def encerramento(self, *anims: Animation):
        if self.instante_capa is None:
            self.instante_capa = max(0.0, self.time - 0.1)  # último quadro com o resultado completo
        c = self.cfg["canal"]
        site = Text(marca_canal(self.cfg), font=self.tema.fonte, font_size=50, weight=BOLD, color=self.tema.primaria)
        if site.width > LARGURA_UTIL:
            site.scale_to_fit_width(LARGURA_UTIL)
        # a estimativa de caracteres por linha do texto() é folgada: com a coluna de 6,4 o convite
        # quebrava em "…uma equação por / dia". Quebra com folga e depois encaixa na coluna.
        cta = self.texto(c["cta"], 34, cor=self.tema.texto, peso=PESO_NOTA, largura_max=LARGURA_UTIL + 1.4)
        if cta.width > LARGURA_UTIL:
            cta.scale_to_fit_width(LARGURA_UTIL)
        grupo = VGroup(cta, site).arrange(DOWN, buff=0.22).move_to(UP * LAYOUT.cta_y)
        self.batida(*anims, FadeOut(self.marca), FadeIn(grupo, shift=UP * 0.4), fala=c["cta"], minimo=3.5)
