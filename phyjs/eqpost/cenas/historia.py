"""Cena narrativa (historia / conceito / noticia):
gancho → blocos com rótulo grande (ano ou data) → cartão final com curiosidade/dica → CTA.

Se algum capítulo tiver `ceu:`, o vídeo usa o layout "céu": texto no alto e uma carta celeste
grande embaixo, que faz panorâmica de um alvo para o outro (eqpost/carta_ceu.py)."""
from __future__ import annotations

from manim import (
    BOLD, DOWN, UP, FadeIn, FadeOut, MoveToTarget, ReplacementTransform, Text,
    UpdateFromAlphaFunc, VGroup, Write, smooth,
)

from eqpost import textos
from eqpost.cenas.base import PESO_NOTA, CenaBase
from eqpost.estilo import LARGURA_UTIL
from eqpost.estilo import LAYOUT as L

LIMITE_CTA = -2.9    # as curiosidades não descem daqui (a chamada final entra embaixo)


class CenaHistoria(CenaBase):
    @property
    def layout_ceu(self) -> bool:
        return any(c.ceu for c in self.item.capitulos)

    def rotulo_ano(self, rotulo: str) -> Text:
        tamanho = 104 if len(rotulo) <= 5 else (80 if len(rotulo) <= 9 else 60)
        if self.layout_ceu:
            tamanho *= 0.74
        mob = Text(rotulo, font=self.tema.fonte, font_size=tamanho, weight=BOLD, color=self.tema.primaria)
        if mob.width > LARGURA_UTIL:
            mob.scale_to_fit_width(LARGURA_UTIL)
        return mob.move_to(UP * (L.ceu_ano_y if self.layout_ceu else L.ano_y))

    def texto_capitulo(self, s: str):
        if not self.layout_ceu:
            return self.texto(s, 40, peso=PESO_NOTA).move_to(UP * L.texto_hist_y)
        mob = self.texto(s, 36, peso=PESO_NOTA)
        if mob.height > L.ceu_texto_altura_max:
            mob.scale_to_fit_height(L.ceu_texto_altura_max)
        return mob.move_to(UP * (L.ceu_texto_topo - mob.height / 2))

    def capitulo_capa(self) -> int | None:
        """Capítulo cuja carta vira a capa: o que mostra mais planetas (ou o 1º com carta)."""
        def peso(c):
            corpos = c.ceu.get("corpos") or []
            return sum(1 for x in corpos if x.get("tipo") == "planeta") * 10 + len(c.ceu.get("marcar") or []) + 1
        com_ceu = [(peso(c), -i, i) for i, c in enumerate(self.item.capitulos) if c.ceu]
        return max(com_ceu)[2] if com_ceu else None

    def contar(self, mob: Text, de: int, para: int):
        def atualizar(m, alfa):
            m.become(self.rotulo_ano(str(round(de + (para - de) * alfa))))
        return UpdateFromAlphaFunc(mob, atualizar, run_time=min(1.6, 0.6 + abs(para - de) / 80),
                                   rate_func=smooth)

    def heroi(self):
        """A 'estrela' do vídeo: a equação, ou o título quando não há equação."""
        if self.item.equacao:
            return self.formula(self.item.equacao, 116, self.tema.primaria, altura_max=2.4), True
        return self.texto(self.item.titulo, 64, cor=self.tema.primaria), False

    def construct(self):
        it, t = self.item, self.tema
        tx = textos.t(self.cfg)

        # 1) Gancho
        heroi, eh_formula = self.heroi()
        heroi.move_to(UP * 2.9)
        gancho = self.texto(it.gancho, 48).next_to(heroi, DOWN, buff=1.0)
        entrada = Write(heroi, run_time=1.4) if eh_formula else FadeIn(heroi, shift=DOWN * 0.3, run_time=0.6)
        self.batida(FadeIn(gancho, shift=UP * 0.3, run_time=0.5), entrada,
                    fala=it.fala_gancho or it.gancho, minimo=2.6)

        # 2) O herói vira âncora no topo
        heroi.generate_target()
        heroi.target.scale_to_fit_height(min(heroi.height, 0.9 if eh_formula else 1.0))
        if heroi.target.width > 6.6:
            heroi.target.scale_to_fit_width(6.6)
        heroi.target.move_to(UP * L.titulo_y)
        self.play(FadeOut(gancho, shift=UP * 0.3), MoveToTarget(heroi), run_time=0.8)

        # 3) Blocos
        ano_mob, ano_val, ano_rot = None, None, None
        texto_mob, tex_mob = None, None
        if self.layout_ceu:
            slot_y, slot_h = L.ceu_janela_y, L.ceu_janela_altura
        else:
            slot_y, slot_h = L.tex_hist_y, L.slot_inferior_altura
        janela = None
        i_capa = self.capitulo_capa()
        for i_cap, cap in enumerate(it.capitulos):
            anims = []
            rot = cap.ano_texto or textos.formatar_ano(cap.ano, self.cfg)
            if rot and rot != ano_rot:
                contavel = (ano_mob is not None and not cap.ano_texto and ano_val and ano_val > 0
                            and cap.ano and cap.ano > 0)
                if ano_mob is None:
                    ano_mob = self.rotulo_ano(rot)
                    anims.append(FadeIn(ano_mob, shift=DOWN * 0.3))
                elif contavel:
                    anims.append(self.contar(ano_mob, ano_val, cap.ano))
                else:
                    novo = self.rotulo_ano(rot)
                    anims.append(ReplacementTransform(ano_mob, novo))
                    ano_mob = novo
                ano_val, ano_rot = cap.ano, rot

            # o bloco anterior (texto, fórmula, diagrama que vai embora) sai ANTES do novo entrar:
            # pedido de 14/12/2026, os dois ficavam um por cima do outro na troca
            saindo = [FadeOut(m, shift=UP * 0.2) for m in (texto_mob, tex_mob) if m is not None]
            tex_mob = None
            if cap.etapa:
                anims.append(self.etapa_diagrama(cap.etapa, UP * slot_y, LARGURA_UTIL, slot_h))
            elif (cap.tex or cap.ceu) and self.diagrama_visivel:
                saindo.append(self.diagrama.etapa("sair"))
            if saindo:
                self.play(*saindo, run_time=0.4)

            # desenho do céu: entra, ou desliza até o novo alvo
            if cap.ceu:
                if janela is None:
                    from eqpost.carta_ceu import JanelaCeu
                    janela = JanelaCeu(self, t, UP * slot_y, L.ceu_janela_largura, slot_h,
                                       self.cfg.get("idioma", "en"))
                anims.append(janela.ir_para(cap.ceu) if janela.visivel else janela.entrar(cap.ceu))
            elif (cap.tex or cap.etapa) and janela is not None and janela.visivel:
                anims.append(janela.sair())

            texto_mob = self.texto_capitulo(cap.texto)
            anims.append(FadeIn(texto_mob, shift=UP * 0.25))
            if cap.tex:
                tex_mob = self.formula(cap.tex, 70, t.texto, altura_max=min(slot_h, 3.3))
                tex_mob.move_to(UP * slot_y)
                anims.append(Write(tex_mob, run_time=1.2))
            self.batida(*anims, fala=cap.fala or cap.texto, minimo=2.8 if cap.ceu else 0.0)
            if i_cap == i_capa:
                self.instante_capa = max(0.0, self.time - 0.1)

        # 4) Cartão final: o último bloco sai, o herói volta grande e as curiosidades entram uma a uma
        saida = [FadeOut(m) for m in (texto_mob, tex_mob, ano_mob) if m is not None]
        if self.diagrama_visivel:
            saida.append(self.diagrama.etapa("sair"))
        if janela is not None and janela.visivel:
            saida.append(janela.sair())
        if saida:
            self.play(*saida, run_time=0.45)
        heroi.generate_target()
        heroi.target.scale_to_fit_height(min(1.7, heroi.height * 2.2) if eh_formula else min(1.6, heroi.height * 1.6))
        if heroi.target.width > LARGURA_UTIL:
            heroi.target.scale_to_fit_width(LARGURA_UTIL)
        heroi.target.move_to(UP * 3.0)
        cred = None
        credito = it.credito(self.cfg)
        if credito:
            cred = Text(credito, font=t.fonte, font_size=34, weight=PESO_NOTA, color=t.texto_suave)
            if cred.width > LARGURA_UTIL:   # linhas longas (ex.: assinatura do boletim) não encostam na borda
                cred.scale_to_fit_width(LARGURA_UTIL)
            cred.next_to(heroi.target, DOWN, buff=0.45)
        self.play(MoveToTarget(heroi), *([FadeIn(cred, shift=UP * 0.2)] if cred is not None else []), run_time=0.8)
        topo = (cred if cred is not None else heroi).get_bottom()[1] - 0.4
        rotulo = it.rotulo_final or tx["rotulo_final"].get(it.tipo, "")
        if not self.curiosidades(rotulo, topo, LIMITE_CTA, 34):
            self.wait(1.2)

        # 5) CTA
        self.encerramento()
