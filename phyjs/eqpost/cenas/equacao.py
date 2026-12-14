"""Cena "equação do dia" (~30 s):
gancho + equação → cada símbolo destacado DENTRO da equação, com nome, explicação e unidade →
exemplo numérico (opcional) → curiosidade → CTA.

A equação principal é sempre desenhada pelo mathtext: ele cria um glifo por submobjeto, na ordem
do TeX, e eqpost.formula.localizar diz quais glifos são de cada símbolo."""
from __future__ import annotations

from manim import (
    DOWN, RIGHT, UP, FadeIn, FadeOut, Line, MoveToTarget, Text, Transform, VGroup, Write,
)

from eqpost import formula, textos
from eqpost.cenas.base import PESO_NOTA, CenaBase
from eqpost.estilo import LARGURA_UTIL
from eqpost.estilo import LAYOUT as L

EQ_Y = 3.3            # centro da equação durante a explicação
EQ_ALTURA_MAX = 1.6
CARTAO_TOPO = 1.75    # topo do cartão do símbolo
EXEMPLO_SELO_Y = 1.6
EXEMPLO_TEX_Y = 0.1
EXEMPLO_NOTA_Y = -1.85
APAGADO = 0.25        # opacidade dos glifos que não são o símbolo da vez
RODIZIO = ("secundaria", "destaque", "verde", "primaria")
LIMITE_CTA = -2.9    # o cartão final não desce daqui (a chamada final entra embaixo)


class CenaEquacao(CenaBase):
    def cor(self, nome: str):
        return getattr(self.tema, nome)

    def tex(self, tex, tamanho: float, cor, largura_max: float = LARGURA_UTIL, altura_max: float | None = None):
        mob = formula.criar(tex, cor, tamanho, "mathtext")
        if mob.width > largura_max:
            mob.scale_to_fit_width(largura_max)
        if altura_max and mob.height > altura_max:
            mob.scale_to_fit_height(altura_max)
        return mob

    def cartao(self, sb, cor, tx: dict) -> VGroup:
        simbolo = self.tex(sb.tex, 120, cor, largura_max=3.0, altura_max=1.25)
        nome = self.texto(sb.nome, 50, cor=cor, largura_max=LARGURA_UTIL - simbolo.width - 0.5)
        topo = VGroup(simbolo, nome).arrange(RIGHT, buff=0.45)
        if topo.width > LARGURA_UTIL:
            topo.scale_to_fit_width(LARGURA_UTIL)
        partes = [topo, self.texto(sb.texto, 38, peso=PESO_NOTA)]
        if sb.unidade:
            rotulo = Text(tx["unidade"], font=self.tema.fonte, font_size=30, weight=PESO_NOTA,
                          color=self.tema.texto_suave)
            un = self.tex(sb.unidade, 60, self.tema.texto_suave, largura_max=5.0, altura_max=0.9)
            linha = VGroup(rotulo, un).arrange(RIGHT, buff=0.3)
            if linha.width > LARGURA_UTIL:
                linha.scale_to_fit_width(LARGURA_UTIL)
            partes.append(linha)
        grupo = VGroup(*partes).arrange(DOWN, buff=0.5)
        return grupo.move_to(UP * (CARTAO_TOPO - grupo.height / 2))

    def construct(self):
        it, t = self.item, self.tema
        tx = textos.t(self.cfg)

        # 1) Gancho: pergunta + equação
        gancho = self.texto(it.gancho, 50)
        eq = self.tex(it.equacao, 140, t.primaria, altura_max=2.2)
        VGroup(gancho, eq).arrange(DOWN, buff=0.9).move_to(UP * 1.6)
        self.batida(FadeIn(gancho, shift=UP * 0.3, run_time=0.5), Write(eq, run_time=1.4),
                    fala=it.fala_gancho or it.gancho, minimo=2.4)

        # 2) Título no topo; a equação sobe e fica branca (cada símbolo ganha a sua cor)
        titulo = self.texto(it.titulo, 44, cor=t.texto)
        if titulo.height > 0.85:
            titulo.scale_to_fit_height(0.85)
        titulo.move_to(UP * L.titulo_y)
        eq.generate_target()
        eq.target.set_fill(t.texto, opacity=1)
        eq.target.scale_to_fit_height(min(EQ_ALTURA_MAX, eq.height))
        if eq.target.width > LARGURA_UTIL:
            eq.target.scale_to_fit_width(LARGURA_UTIL)
        eq.target.move_to(UP * EQ_Y)
        self.play(FadeOut(gancho, shift=UP * 0.3), MoveToTarget(eq), FadeIn(titulo, shift=DOWN * 0.2),
                  run_time=0.8)

        # 3) Símbolos, um por vez
        glifos = list(eq.submobjects)
        cor_glifo = {}            # índice → cor já atribuída (os símbolos explicados ficam coloridos)
        cartao, traco = None, None
        for k, sb in enumerate(it.simbolos):
            cor = self.cor(sb.cor or RODIZIO[k % len(RODIZIO)])
            try:
                idx = set(formula.localizar(it.equacao, sb.tex, sb.ocorrencia))
            except ValueError:
                idx = set()       # (o ./eq validar avisa) — mostra só o cartão
            for i in idx:
                cor_glifo[i] = cor
            anims = []
            for i, g in enumerate(glifos):
                if i in idx:
                    anims.append(g.animate.set_fill(cor, opacity=1))
                else:
                    anims.append(g.animate.set_fill(cor_glifo.get(i, t.texto), opacity=APAGADO))
            if idx:
                alvo = VGroup(*[glifos[i] for i in sorted(idx)])
                y = eq.get_bottom()[1] - 0.22
                novo_traco = Line([alvo.get_left()[0], y, 0], [alvo.get_right()[0], y, 0],
                                  color=cor, stroke_width=9)
                if traco is None:
                    anims.append(FadeIn(novo_traco, shift=UP * 0.1))
                    traco = novo_traco
                else:
                    anims.append(Transform(traco, novo_traco))
            elif traco is not None:
                anims.append(FadeOut(traco))
                traco = None
            novo_cartao = self.cartao(sb, cor, tx)
            self.limpar(cartao)     # o cartão anterior sai antes do novo entrar (14/12/2026)
            anims.append(FadeIn(novo_cartao, shift=UP * 0.25))
            cartao = novo_cartao
            self.batida(*anims, fala=sb.fala or f"{sb.nome}. {sb.texto}", minimo=2.2)

        # a equação volta inteira, com as cores dos símbolos (o cartão sai antes do que vem depois,
        # para não se sobreporem)
        self.play(*[g.animate.set_fill(cor_glifo.get(i, t.texto), opacity=1) for i, g in enumerate(glifos)],
                  *[FadeOut(m, shift=UP * 0.25) for m in (cartao, traco) if m is not None], run_time=0.5)
        saida = []

        # 4) Exemplo numérico
        if it.exemplo:
            selo = self.selo(tx["exemplo"], t.verde, 26).move_to(UP * EXEMPLO_SELO_Y)
            atual, tex_atual, nota = None, None, None
            for n, passo in enumerate(it.exemplo):
                anims = [FadeIn(selo, shift=DOWN * 0.2)] if n == 0 else []
                if passo.tex and passo.tex != tex_atual:
                    nova = self.formula(passo.tex, 72, altura_max=2.6).move_to(UP * EXEMPLO_TEX_Y)
                    anims.append(self.transicao(atual, nova, passo.transicao))
                    atual, tex_atual = nova, passo.tex
                self.limpar(nota)   # a nota anterior sai antes da próxima entrar
                nota = None
                if passo.nota:
                    nota = self.texto(passo.nota, 36, cor=t.secundaria, peso=PESO_NOTA)
                    nota.move_to(UP * EXEMPLO_NOTA_Y)
                    anims.append(FadeIn(nota, shift=UP * 0.2))
                self.batida(*anims, fala=passo.fala or passo.nota, minimo=1.6)
            self.play(*[FadeOut(m, shift=UP * 0.25) for m in (selo, atual, nota) if m is not None], run_time=0.5)

        # 5) Curiosidades, uma de cada vez (14/12/2026: "quanto mais curiosidades melhor")
        rotulo = it.rotulo_final or tx["rotulo_final"].get(it.tipo, "")
        self.curiosidades(rotulo, eq.get_bottom()[1] - 0.7, LIMITE_CTA, 36)

        # 6) CTA
        self.encerramento()

