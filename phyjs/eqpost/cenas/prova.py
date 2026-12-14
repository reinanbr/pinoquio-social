"""Cena de prova: gancho → passos (equação que se transforma + nota + diagrama) → C.Q.D. → CTA."""
from __future__ import annotations

from manim import BOLD, DOWN, UP, Create, FadeIn, FadeOut, SurroundingRectangle, Text, VGroup, Write

from eqpost import textos
from eqpost.cenas.base import PESO_NOTA, CenaBase
from eqpost.estilo import LARGURA_UTIL
from eqpost.estilo import LAYOUT as L


class CenaProva(CenaBase):
    def construct(self):
        it, t = self.item, self.tema

        # 1) Gancho: pergunta + equação-alvo
        gancho = self.texto(it.gancho, 50)
        alvo = self.formula(it.equacao, 88, t.primaria)
        VGroup(gancho, alvo).arrange(DOWN, buff=0.9).move_to(UP * 1.6)
        self.batida(FadeIn(gancho, shift=UP * 0.3, run_time=0.5), Write(alvo, run_time=1.4),
                    fala=it.fala_gancho or it.gancho, minimo=2.4)

        # 2) Título fixo no topo
        titulo = self.texto(it.titulo, 46, cor=t.primaria)
        if titulo.height > 0.85:  # título em 2 linhas: encolhe para não encostar no diagrama
            titulo.scale_to_fit_height(0.85)
        titulo.move_to(UP * L.titulo_y)
        self.play(FadeOut(gancho, shift=UP * 0.3), FadeOut(alvo, scale=0.8),
                  FadeIn(titulo, shift=DOWN * 0.2), run_time=0.7)

        # 3) Passos
        atual, tex_atual, nota = None, None, None
        for passo in it.passos:
            anims = []
            if passo.etapa:
                anims.append(self.etapa_diagrama(passo.etapa, UP * L.diagrama_centro_y,
                                                 LARGURA_UTIL, L.diagrama_altura))
            com_diag = self.diagrama_visivel
            y_eq = L.eq_com_diagrama_y if com_diag else L.eq_sem_diagrama_y
            y_nota = L.nota_com_diagrama_y if com_diag else L.nota_sem_diagrama_y

            if passo.tex and passo.tex != tex_atual:
                nova = self.formula(passo.tex, 66 if com_diag else 76).move_to(UP * y_eq)
                anims.append(self.transicao(atual, nova, passo.transicao))
                atual, tex_atual = nova, passo.tex
            elif atual is not None and abs(atual.get_y() - y_eq) > 0.01:
                anims.append(atual.animate.move_to(UP * y_eq))

            self.limpar(nota)   # a nota anterior sai antes da próxima entrar (14/12/2026)
            nota = None
            if passo.nota:
                nota = self.texto(passo.nota, 36, cor=t.secundaria, peso=PESO_NOTA).move_to(UP * y_nota)
                if atual is not None:  # nota longa (várias linhas) não pode subir por cima da fórmula
                    topo_max = y_eq - atual.height / 2 - 0.3
                    if nota.get_top()[1] > topo_max:
                        nota.shift(DOWN * (nota.get_top()[1] - topo_max))
                anims.append(FadeIn(nota, shift=UP * 0.2))
            self.batida(*anims, fala=passo.fala or passo.nota)

        # 4) Conclusão: destaca o resultado
        anims = [FadeOut(nota)] if nota is not None else []
        if atual is None:  # prova só com diagrama
            atual = self.formula(it.equacao, 76, t.primaria).move_to(UP * L.eq_sem_diagrama_y)
            anims.append(Write(atual))
        # a moldura soma 2×buff à largura: encolhe a fórmula para a caixa inteira caber na zona útil
        buff = 0.3
        destino = atual.copy().set_color(t.primaria)
        if destino.width + 2 * buff > LARGURA_UTIL:
            destino.scale_to_fit_width(LARGURA_UTIL - 2 * buff)
        caixa = SurroundingRectangle(destino, buff=buff, corner_radius=0.18, color=t.primaria, stroke_width=6)
        tx = textos.t(self.cfg)
        cqd = Text(it.conclusao or tx["qed"], font=t.fonte, font_size=40, weight=BOLD, color=t.verde)
        if cqd.width > LARGURA_UTIL:
            cqd.scale_to_fit_width(LARGURA_UTIL)
        cqd.next_to(caixa, DOWN, buff=0.3)
        self.batida(*anims, atual.animate.become(destino), Create(caixa), FadeIn(cqd, scale=1.5),
                    fala=it.conclusao or tx["qed_fala"], minimo=1.8)

        # 4b) Curiosidades (se o roteiro tiver): no lugar da nota, abaixo da caixa do resultado
        if it.lista_curiosidades():
            self.instante_capa = max(0.0, self.time - 0.1)   # capa: o resultado na caixa
            # o diagrama sai e o resultado sobe, para as curiosidades terem espaço embaixo
            subir = [FadeOut(cqd, shift=UP * 0.2)]
            if self.diagrama_visivel:
                subir += [self.diagrama.etapa("sair"), VGroup(atual, caixa).animate.move_to(UP * L.eq_sem_diagrama_y)]
            self.play(*subir, run_time=0.6)
            topo = caixa.get_bottom()[1] - 0.45
            rotulo = it.rotulo_final or tx["rotulo_final"].get("conceito", "")
            self.curiosidades(rotulo, topo, -2.9, 34)

        # 5) CTA
        self.encerramento()
