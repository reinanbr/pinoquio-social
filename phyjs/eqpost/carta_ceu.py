"""Desenho do céu (cartas celestes) para os vídeos de astronomia.

Só dados reais, nada decorativo:
  • estrelas até magnitude 5,5 e linhas das constelações: d3-celestial (Olaf Frohn, BSD-3;
    estrelas do Hipparcos / Yale BSC), coordenadas J2000 → assets/ceu/ceu.json
  • Sol, Lua e planetas: PyEphem (posição astrométrica J2000, mesma época do catálogo)

Projeção estereográfica (preserva a forma das constelações) com o norte para cima e o leste
à esquerda, como o céu aparece quando se olha para cima.

Uma "vista" (chave `ceu:` de um capítulo ou do roteiro) é um mapeamento:
  centro: Ori | Orion | Sirius | "61 Cyg" | [ra, dec]   constelação, estrela ou coordenadas (graus)
  campo: 60                                            largura do campo, em graus (5–140)
  quando: "DEC 17 · 05:42 UTC"                         (opcional) data/hora mostrada na carta
  marcar: [Sirius, {estrela: Rigil Kentaurus, nome: Alpha Centauri}, {nome: M31, ra: 10.68, dec: 41.27}]
  radiante: {nome: Geminids, ra: 112, dec: 33}
  corpos: [...]                                        Sol/Lua/planetas (o boletim calcula)
  janela: "10:30 PM → dawn · highest 4:15 AM"            (opcional) horário de visibilidade, abaixo da data
"""
from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from functools import lru_cache

import numpy as np
from manim import (
    BOLD, DOWN, LEFT, ORIGIN, RIGHT, UP, Animation, Arrow, Circle, Line, Mobject, RoundedRectangle, Text,
    VGroup, VMobject, linear, smooth,
)

from eqpost.config import RAIZ

ARQ_DADOS = RAIZ / "assets" / "ceu" / "ceu.json"
FONTE_DADOS = "Star chart: d3-celestial (Hipparcos / Yale Bright Star Catalogue), J2000."

CORES_PLANETAS = {
    "Mercury": "#CFC8BE", "Venus": "#FFF3CF", "Mars": "#FF7B54", "Jupiter": "#F6DDB4",
    "Saturn": "#EBCB7A", "Uranus": "#A8E6E2", "Neptune": "#8FB4FF",
}
COR_LUA = "#F2EEE4"
ROTULOS = {
    "en": {},
    "pt": {"Moon": "Lua", "Sun": "Sol", "Mercury": "Mercúrio", "Venus": "Vênus", "Mars": "Marte",
           "Jupiter": "Júpiter", "Saturn": "Saturno", "radiant": "radiante", "E": "L"},
}
# regiões do fundo dos vídeos de astronomia que não escolhem uma (céu real)
REGIOES_FUNDO = ("Ori", "Sco", "Cyg", "Cru", "UMa", "Cas", "Leo", "Tau", "Sgr", "Lyr", "Gem", "Cen")
CHAVES_VISTA = {"centro", "campo", "quando", "marcar", "corpos", "radiante", "janela"}


# ───────────────────────────── dados e geometria ─────────────────────────────

@lru_cache(maxsize=1)
def dados() -> dict:
    d = json.loads(ARQ_DADOS.read_text(encoding="utf-8"))
    est = np.array(d["estrelas"], dtype=float)
    d["_vet"] = vetores(est[:, 0], est[:, 1])
    d["_mag"] = est[:, 2]
    d["_bv"] = est[:, 3]
    d["_const_lower"] = {k.lower(): k for k in d["constelacoes"]}
    # busca por nome: latim (IAU, "Cygnus") ou popular em inglês ("Swan"); rótulo = latim
    d["_const_nome"] = {" ".join(n.split()).lower(): k for k, v in d["constelacoes"].items() for n in (*v[3:], v[0])}
    d["_centros"] = {}
    return d


def vetores(ra, dec) -> np.ndarray:
    ra, dec = np.radians(np.asarray(ra, float)), np.radians(np.asarray(dec, float))
    return np.stack([np.cos(dec) * np.cos(ra), np.cos(dec) * np.sin(ra), np.sin(dec)], axis=-1)


def vetor(ra: float, dec: float) -> np.ndarray:
    return vetores([ra], [dec])[0]


def radec(v: np.ndarray) -> tuple[float, float]:
    v = v / np.linalg.norm(v)
    return math.degrees(math.atan2(v[1], v[0])) % 360, math.degrees(math.asin(max(-1.0, min(1.0, v[2]))))


def separacao(v1: np.ndarray, v2: np.ndarray) -> float:
    return math.degrees(math.acos(max(-1.0, min(1.0, float(np.dot(v1, v2))))))


def slerp(a: np.ndarray, b: np.ndarray, t: float) -> np.ndarray:
    om = math.acos(max(-1.0, min(1.0, float(np.dot(a, b)))))
    if om < 1e-6:
        return a
    return (math.sin((1 - t) * om) * a + math.sin(t * om) * b) / math.sin(om)


def centro_constelacao(abrev: str) -> np.ndarray:
    d = dados()
    if abrev not in d["_centros"]:
        pts = [vetor(*p) for seg in d["linhas"][abrev] for p in seg]
        m = np.mean(pts, axis=0)
        d["_centros"][abrev] = m / np.linalg.norm(m)
    return d["_centros"][abrev]


def resolver(ref) -> tuple[np.ndarray, str | None]:
    """Constelação (abreviação ou nome), estrela (nome ou designação: 'Sirius', '61 Cyg',
    'α Leo'), [ra, dec] ou {ra, dec} / {estrela} → (vetor unitário, nome sugerido)."""
    d = dados()
    if isinstance(ref, dict):
        if "ra" in ref and "dec" in ref:
            return vetor(float(ref["ra"]), float(ref["dec"])), ref.get("nome")
        if "estrela" in ref:
            v, nome = resolver(str(ref["estrela"]))
            return v, ref.get("nome") or nome
        raise ValueError(f"ponto do céu sem 'ra/dec' nem 'estrela': {ref}")
    if isinstance(ref, (list, tuple)) and len(ref) == 2:
        return vetor(float(ref[0]), float(ref[1])), None
    s = str(ref).strip()
    abrev = d["_const_lower"].get(s.lower()) or d["_const_nome"].get(" ".join(s.split()).lower())
    if abrev:
        return centro_constelacao(abrev), d["constelacoes"][abrev][0]
    i = d["busca"].get(s.lower())
    if i is not None:
        return d["_vet"][i], d["nomes"].get(str(i), s)
    raise ValueError(f"'{s}' não é constelação nem estrela do catálogo (ex.: Ori, Orion, Sirius, 61 Cyg)")


class Projecao:
    """Estereográfica centrada em `c`; coordenadas de tela relativas ao centro da janela."""

    def __init__(self, c: np.ndarray, campo: float, largura: float):
        self.c = c / np.linalg.norm(c)
        e = np.cross([0.0, 0.0, 1.0], self.c)          # direção do leste (RA crescente)
        if np.linalg.norm(e) < 1e-6:                     # centro num polo
            e = np.array([0.0, 1.0, 0.0])
        self.e = e / np.linalg.norm(e)
        self.n = np.cross(self.c, self.e)                # direção do norte
        self.campo = campo
        self.escala = (largura / 2) / (2 * math.tan(math.radians(campo) / 4))

    def __call__(self, v: np.ndarray):
        v = np.atleast_2d(v)
        cosc = v @ self.c
        k = 2 / (1 + np.maximum(cosc, -0.9)) * self.escala
        return np.stack([-(v @ self.e) * k, (v @ self.n) * k], axis=-1), cosc  # leste à esquerda

    def raio_angular(self, r_tela: float) -> float:
        return math.degrees(2 * math.atan(r_tela / self.escala / 2))

    def comprimento(self, graus: float) -> float:
        return 2 * math.tan(math.radians(graus) / 2) * self.escala


def cor_estrela(bv: float) -> str:
    for limite, cor in ((-0.05, "#AFC6FF"), (0.3, "#DCE6FF"), (0.6, "#FFF7EA"), (1.0, "#FFE4B8"),
                        (1.4, "#FFCB8E")):
        if bv < limite:
            return cor
    return "#FFB47E"


def raio_estrela(mag: float) -> float:
    return float(np.clip(0.013 + 0.0165 * (5.5 - mag), 0.013, 0.11))


def _clip(p, q, xmin, xmax, ymin, ymax):
    """Recorte de segmento no retângulo (Liang–Barsky). Devolve (p', q') ou None."""
    dx, dy = q[0] - p[0], q[1] - p[1]
    t0, t1 = 0.0, 1.0
    for pk, qk in ((-dx, p[0] - xmin), (dx, xmax - p[0]), (-dy, p[1] - ymin), (dy, ymax - p[1])):
        if abs(pk) < 1e-12:
            if qk < 0:
                return None
            continue
        r = qk / pk
        if pk < 0:
            t0 = max(t0, r)
        else:
            t1 = min(t1, r)
        if t0 > t1:
            return None
    return (p[0] + t0 * dx, p[1] + t0 * dy), (p[0] + t1 * dx, p[1] + t1 * dy)


# ───────────────────────────── vista ─────────────────────────────

@dataclass
class Vista:
    centro: np.ndarray
    campo: float = 60.0
    quando: str | None = None
    marcas: list[dict] = field(default_factory=list)     # {vet, nome}
    corpos: list[dict] = field(default_factory=list)     # {tipo, nome, ra, dec, mag, fase, sol, rotulo}
    radiante: dict | None = None                         # {vet, nome}
    janela: str | None = None                            # horário de visibilidade (texto pronto)

    @classmethod
    def de_dict(cls, d: dict) -> "Vista":
        if not isinstance(d, dict):
            raise ValueError("'ceu' deve ser um mapeamento (centro, campo, marcar…)")
        extras = set(d) - CHAVES_VISTA
        if extras:
            raise ValueError(f"'ceu': chave(s) desconhecida(s) {sorted(extras)} (válidas: {sorted(CHAVES_VISTA)})")
        marcas = []
        for m in d.get("marcar") or []:
            v, nome = resolver(m)
            marcas.append({"vet": v, "nome": nome or str(m)})
        rad = None
        if d.get("radiante"):
            v, nome = resolver(d["radiante"])
            rad = {"vet": v, "nome": nome or ""}
        if "centro" in d:
            centro, _ = resolver(d["centro"])
        elif marcas:
            centro = marcas[0]["vet"]
        elif rad:
            centro = rad["vet"]
        else:
            raise ValueError("'ceu' precisa de 'centro' (ou de 'marcar'/'radiante')")
        campo = float(d.get("campo", 60))
        if not 5 <= campo <= 140:
            raise ValueError(f"'ceu.campo' deve ficar entre 5 e 140 graus (recebido: {campo})")
        for c in d.get("corpos") or []:
            if c.get("tipo") not in ("sol", "lua", "planeta") or "ra" not in c or "dec" not in c:
                raise ValueError(f"'ceu.corpos': cada corpo precisa de tipo (sol|lua|planeta), ra e dec: {c}")
        return cls(centro=centro, campo=campo, quando=d.get("quando"), marcas=marcas,
                   corpos=list(d.get("corpos") or []), radiante=rad, janela=d.get("janela"))


def regiao_fundo(item) -> dict:
    """Região do céu usada como fundo de um vídeo de astronomia (real, sem rótulos)."""
    if getattr(item, "ceu", None):
        return {"centro": item.ceu.get("centro", "Ori"), "campo": 80}
    for cap in getattr(item, "capitulos", []):
        if cap.ceu:
            v = Vista.de_dict(cap.ceu)
            return {"centro": list(radec(v.centro)), "campo": 80}
    return {"centro": REGIOES_FUNDO[sum(map(ord, item.id)) % len(REGIOES_FUNDO)], "campo": 80}


def fundo_estrelado(tema, vista_d: dict, largura: float = 9.6, altura: float = 17.0,
                    brilho: float = 0.5) -> VGroup:
    """Céu real em tela cheia, discreto, para servir de fundo."""
    d = dados()
    v = Vista.de_dict(vista_d)
    proj = Projecao(v.centro, v.campo, largura)
    xy, cosc = proj(d["_vet"])
    dentro = (cosc > 0.05) & (np.abs(xy[:, 0]) < largura / 2) & (np.abs(xy[:, 1]) < altura / 2) & (d["_mag"] < 5.2)
    estrelas = VGroup()
    for i in np.nonzero(dentro)[0]:
        mag = d["_mag"][i]
        op = brilho * float(np.clip(1.05 - mag / 6.5, 0.25, 1.0))
        estrelas.add(Circle(radius=raio_estrela(mag) * 0.8, stroke_width=0, fill_color=cor_estrela(d["_bv"][i]),
                            fill_opacity=op).move_to([*xy[i], 0]))
    linhas = VGroup()
    for segs in d["linhas"].values():
        for seg in segs:
            pts, cs = proj(vetores(*np.array(seg).T))
            if np.all(cs > 0.05):
                for a, b in zip(pts[:-1], pts[1:]):
                    if math.dist(a, b) > 1e-3:
                        linhas.add(Line([*a, 0], [*b, 0]))
    linhas.set_stroke(tema.secundaria, 1.6, opacity=0.24 * brilho)
    return VGroup(linhas, estrelas)


# ───────────────────────────── janela com a carta ─────────────────────────────
#
# Desempenho: uma carta tem centenas de peças. Para a renderização não arrastar,
#   • as animações não copiam o grupo (o Manim copiaria tudo a cada animação): _Quadro;
#   • posição muda por shift (barato) e opacidade é escrita direto nos arrays RGBA;
#   • peças invisíveis saem do grupo (o Cairo nem as processa) e voltam quando entram na janela.

_CACHE_TEXTO: dict[tuple, Text] = {}


class _Quadro(Animation):
    """Animação que só chama `func(alfa)` a cada quadro, sem copiar o mobject."""

    def __init__(self, mob, func, **kwargs):
        self.func = func
        super().__init__(mob, **kwargs)

    def create_starting_mobject(self):
        return Mobject()

    def interpolate_mobject(self, alpha: float) -> None:
        self.func(self.rate_func(alpha))


class _Peca:
    """Algo desenhado na carta: preso a um ponto do céu (vet) ou fixo na janela (vet=None)."""

    def __init__(self, mob: VMobject, vet, grupo: VGroup, offset=None, margem: float = 0.0,
                 tipo: str = "estrela", ordem: float = 0.0, base: float | None = None):
        self.mob, self.vet, self.grupo = mob, vet, grupo
        self.offset = np.zeros(3) if offset is None else np.asarray(offset, float)
        self.margem, self.tipo, self.ordem = margem, tipo, ordem
        self.fator = 0.0       # aparecimento: 0 invisível … 1 normal
        self.vis = 0.0         # visibilidade na janela no último quadro
        self.f = -1.0          # última opacidade aplicada
        self.pos = mob.get_center()
        self.ativo = False
        self.alfas = []
        for m in mob.family_members_with_points():
            fa = m.fill_rgbas[:, 3].copy() if base is None else np.full(len(m.fill_rgbas), base)
            self.alfas.append((m, fa, m.stroke_rgbas[:, 3].copy()))

    def ir(self, alvo: np.ndarray):
        d = alvo - self.pos
        if abs(d[0]) + abs(d[1]) > 1e-5:
            self.mob.shift(d)
            self.pos = alvo

    def aplicar(self, f: float):
        if f <= 0.004:
            if self.ativo:
                self.grupo.remove(self.mob)
                self.ativo = False
            self.f = 0.0
            return
        if not self.ativo:
            self.grupo.add(self.mob)
            self.ativo = True
        if abs(f - self.f) > 0.004:
            for m, fa, sa in self.alfas:
                m.fill_rgbas[:, 3] = fa * f
                m.stroke_rgbas[:, 3] = sa * f
            self.f = f

    def sumir(self):
        if self.ativo:
            self.grupo.remove(self.mob)
            self.ativo = False


class _Seg:
    """Trecho de linha de constelação entre duas estrelas (recortado na borda da janela)."""

    def __init__(self, v1, v2, grupo: VGroup, cor):
        self.v1, self.v2, self.grupo = v1, v2, grupo
        self.mob = Line(ORIGIN, RIGHT, stroke_width=2.2, color=cor)
        self.opacidade = 0.3
        self.fator = 0.0
        self.f = -1.0
        self.visivel = False
        self.ativo = False

    def colocar(self, a: np.ndarray | None, b: np.ndarray | None):
        f = self.opacidade * self.fator
        self.visivel = a is not None
        if a is None or f <= 0.004:
            if self.ativo:
                self.grupo.remove(self.mob)
                self.ativo = False
            return
        self.mob.points = np.array([a, a + (b - a) / 3, a + 2 * (b - a) / 3, b])
        if not self.ativo:
            self.grupo.add(self.mob)
            self.ativo = True
        if abs(f - self.f) > 0.004:
            self.mob.stroke_rgbas[:, 3] = f
            self.f = f


class JanelaCeu:
    """Carta celeste numa janela da tela: entra, faz panorâmica entre vistas e sai.

    Tudo fica num único VGroup (self.raiz, ordem: moldura < linhas < estrelas < nomes < corpos)
    e a opacidade de cada peça é controlada aqui, quadro a quadro."""

    def __init__(self, cena, tema, centro, largura: float, altura: float, idioma: str = "en"):
        self.cena, self.tema, self.idioma = cena, tema, idioma
        self.centro = np.array(centro, dtype=float)
        self.l, self.a = largura, altura
        self.visivel = False
        self._reiniciar()

    def _reiniciar(self):
        self.vista: Vista | None = None
        self.estrelas: dict[int, _Peca] = {}
        self.rotulos: dict[str, _Peca] = {}
        self.segs: dict[tuple, _Seg] = {}
        self.corpos: list[_Peca] = []
        self.pendente: list = []           # limpeza adiada para a próxima chamada
        self.g_moldura, self.g_linhas, self.g_estrelas, self.g_rotulos, self.g_corpos = (
            VGroup(), VGroup(), VGroup(), VGroup(), VGroup())
        # Cada camada tem seu subgrupo fixo: as peças entram e saem do próprio subgrupo, então a
        # ordem de desenho não depende de quando apareceram (a moldura opaca não cobre o céu nos
        # quadros parados, que o Manim desenha na ordem real do grupo).
        self.raiz = VGroup(self.g_moldura, self.g_linhas, self.g_estrelas, self.g_rotulos, self.g_corpos)
        self.moldura = _Peca(self._moldura(), None, self.g_moldura, tipo="fixo")

    # ── peças ──
    def _t(self, s: str) -> str:
        return ROTULOS.get(self.idioma, {}).get(s, s)

    def _texto(self, s: str, tamanho: float, cor, peso=BOLD) -> Text:
        chave = (s, tamanho, str(cor), str(peso), self.tema.fonte)
        if chave not in _CACHE_TEXTO:
            _CACHE_TEXTO[chave] = Text(s, font=self.tema.fonte, font_size=tamanho, weight=peso, color=cor)
        return _CACHE_TEXTO[chave].copy()

    def _moldura(self) -> VGroup:
        t = self.tema
        caixa = RoundedRectangle(corner_radius=0.32, width=self.l, height=self.a, stroke_color=t.grade,
                                 stroke_width=3, fill_color="#04070F", fill_opacity=0.94).move_to(self.centro)
        origem = self.centro + np.array([-self.l / 2 + 0.95, -self.a / 2 + 0.38, 0])
        n = Arrow(origem, origem + UP * 0.5, buff=0, stroke_width=3, tip_length=0.12, color=t.texto_suave)
        e = Arrow(origem, origem + LEFT * 0.5, buff=0, stroke_width=3, tip_length=0.12, color=t.texto_suave)
        rot_n = self._texto("N", 17, t.texto_suave).next_to(n.get_end(), UP, buff=0.05)
        rot_e = self._texto(self._t("E"), 17, t.texto_suave).next_to(e.get_end(), LEFT, buff=0.06)
        return VGroup(caixa, VGroup(n, e, rot_n, rot_e).set_opacity(0.75))

    def _raio_janela(self, proj: Projecao) -> float:
        return proj.raio_angular(math.hypot(self.l, self.a) / 2)

    def _garantir_ceu(self, centros: list[np.ndarray], proj: Projecao, evitar: list[np.ndarray]):
        """Cria (uma vez) estrelas, linhas e nomes perto dos centros dados."""
        d = dados()
        C = np.array(centros).T
        raio = self._raio_janela(proj)
        cos_r = math.cos(math.radians(min(170.0, raio + 6)))    # estrelas/linhas: um pouco além da borda
        cos_j = math.cos(math.radians(min(170.0, raio)))        # nomes: só os que podem aparecer
        perto = np.nonzero(np.max(d["_vet"] @ C, axis=1) > cos_r)[0]
        dentro = set(np.nonzero(np.max(d["_vet"] @ C, axis=1) > cos_j)[0].tolist())
        nomeadas = [e.vet for k, e in self.rotulos.items() if k.startswith("*")]
        for rank, i in enumerate(perto):
            i = int(i)
            mag, cor = d["_mag"][i], cor_estrela(d["_bv"][i])
            r = raio_estrela(mag)
            if i not in self.estrelas:
                mob = VGroup()
                if mag < 1.6:
                    mob.add(Circle(radius=r * 2.4, stroke_width=0, fill_color=cor, fill_opacity=0.16))
                mob.add(Circle(radius=r, stroke_width=0, fill_color=cor,
                               fill_opacity=float(np.clip(1.08 - mag / 7, 0.35, 1))))
                self.estrelas[i] = _Peca(mob, d["_vet"][i], self.g_estrelas, ordem=rank / max(1, len(perto)))
            # nomes só das estrelas mais brilhantes, sem repetir pares muito próximos (ex.: α Cen A/B)
            nome, v = d["nomes"].get(str(i)), d["_vet"][i]
            if (nome and mag < 1.6 and i in dentro and f"*{i}" not in self.rotulos
                    and all(separacao(v, w) > 1.5 for w in nomeadas + evitar)):
                rot = self._texto(nome, 17, self.tema.texto_suave, peso="MEDIUM").set_opacity(0.85)
                self.rotulos[f"*{i}"] = _Peca(rot, v, self.g_rotulos, offset=[r + 0.08 + rot.width / 2, -0.15, 0],
                                              margem=rot.width + 0.1, tipo="rotulo", ordem=0.75)
                nomeadas.append(v)

        for abrev, segs in d["linhas"].items():
            for s_i, seg in enumerate(segs):
                vs = vetores(*np.array(seg).T)
                if not np.any(np.max(vs @ C, axis=1) > cos_r):
                    continue
                for k in range(len(seg) - 1):
                    if (abrev, s_i, k) not in self.segs:
                        self.segs[(abrev, s_i, k)] = _Seg(vs[k], vs[k + 1], self.g_linhas, self.tema.secundaria)

        for abrev, (nome, *_) in d["constelacoes"].items():
            if abrev in self.rotulos or abrev not in d["linhas"]:
                continue
            v = centro_constelacao(abrev)
            if np.max(v @ C) <= cos_j:
                continue
            rot = self._texto(nome.upper(), 17, self.tema.texto_suave, peso="MEDIUM")
            self.rotulos[abrev] = _Peca(rot, v, self.g_rotulos, margem=rot.width / 2, tipo="rotulo",
                                        ordem=0.7, base=0.55)

    def _corpos(self, vista: Vista, proj: Projecao) -> list[_Peca]:
        """Sol, Lua, planetas, marcas, radiante e anotações (data, escala) de uma vista."""
        t = self.tema
        pecas: list[_Peca] = []
        caixas: list[tuple] = []

        def tela(v):
            xy, _ = proj(v)
            return self.centro + np.array([*xy[0], 0])

        def colocar_rotulo(rot: VMobject, p: np.ndarray, r: float):
            # o rótulo nunca sai da moldura (13/12/2026: "Lua · quarto crescente" não cabia nem à
            # direita nem à esquerda da Lua e vazou para a faixa que o celular corta)
            x_min = self.centro[0] - self.l / 2 + 0.25
            x_max = self.centro[0] + self.l / 2 - 0.25
            y_min = self.centro[1] - self.a / 2 + 0.2
            y_max = self.centro[1] + self.a / 2 - 0.2
            if rot.width > x_max - x_min:
                rot.scale_to_fit_width(x_max - x_min)
            w, h = rot.width, rot.height
            opcoes = []
            if p[0] + r + 0.13 + w < x_max:
                opcoes += [(r + 0.13 + w / 2, dy) for dy in (0.0, -0.42, 0.42, -0.84, 0.84)]
            if p[0] - r - 0.13 - w > x_min:
                opcoes += [(-(r + 0.13 + w / 2), dy) for dy in (0.0, -0.42, 0.42, -0.84, 0.84)]
            # sem espaço dos lados: embaixo ou em cima do corpo, centrado nele
            opcoes += [(0.0, -(r + 0.1 + h / 2)), (0.0, r + 0.1 + h / 2),
                       (0.0, -(r + 0.52 + h / 2)), (0.0, r + 0.52 + h / 2)]

            def caixa_em(dx, dy):
                cx = float(np.clip(p[0] + dx, x_min + w / 2, x_max - w / 2))
                cy = float(np.clip(p[1] + dy, y_min + h / 2, y_max - h / 2))
                return np.array([cx, cy, 0.0]), (cx - w / 2, cx + w / 2, cy - h / 2, cy + h / 2)

            c, caixa = caixa_em(*opcoes[0])
            for dx, dy in opcoes:
                c2, cx2 = caixa_em(dx, dy)
                livre = not any(cx2[0] < b[1] and b[0] < cx2[1] and cx2[2] < b[3] and b[2] < cx2[3] for b in caixas)
                # não cobrir o próprio corpo (o clip pode empurrar o rótulo para cima dele)
                sobre = cx2[0] < p[0] + r and p[0] - r < cx2[1] and cx2[2] < p[1] + r and p[1] - r < cx2[3]
                if livre and not sobre:
                    c, caixa = c2, cx2
                    break
            caixas.append(caixa)
            rot.move_to(c)

        def add(mob: VMobject, v, p, ordem: float, tipo="corpo"):
            pecas.append(_Peca(mob, v, self.g_corpos, offset=mob.get_center() - p, tipo=tipo, ordem=ordem))

        # canto superior esquerdo, fixo na janela: data da carta e horário de visibilidade
        topo = self.a / 2 - 0.3
        for txt, cor, op in ((vista.quando, t.texto_suave, 0.85), (vista.janela, t.primaria, 1.0)):
            if not txt:
                continue
            q = self._texto(txt, 19, cor).set_opacity(op)
            if q.width > self.l - 0.6:
                q.scale_to_fit_width(self.l - 0.6)
            q.move_to(self.centro + np.array([-self.l / 2 + 0.3 + q.width / 2, topo - q.height / 2 + 0.1, 0]))
            caixas.append((q.get_left()[0], q.get_right()[0], q.get_bottom()[1], q.get_top()[1]))
            add(q, None, q.get_center(), 0.8, tipo="fixo")
            topo -= q.height + 0.14

        if vista.radiante:  # chuva de meteoros: rastros que "saem" do radiante
            v = vista.radiante["vet"]
            p = tela(v)
            rng = np.random.default_rng(sum(map(ord, vista.radiante["nome"] or "r")))
            rastros = VGroup()
            for ang in np.linspace(0, 2 * np.pi, 11, endpoint=False) + rng.uniform(0, 0.5, 11):
                d0, d1 = rng.uniform(0.45, 0.9), rng.uniform(1.4, 2.4)
                u = np.array([np.cos(ang), np.sin(ang), 0])
                rastro = Line(p + u * d0, p + u * d1, stroke_width=3.2)
                rastro.set_color([t.fundo, "#FFFFFF"])
                rastros.add(rastro)
            alvo = VGroup(Circle(radius=0.2, stroke_color=t.primaria, stroke_width=3),
                          Circle(radius=0.05, stroke_width=0, fill_color=t.primaria, fill_opacity=1)).move_to(p)
            add(VGroup(rastros, alvo), v, p, 0.8)
            nome_rad = vista.radiante["nome"] or ""
            texto_rad = (f"radiante das {nome_rad}" if self.idioma == "pt" and nome_rad
                         else f"{nome_rad} {self._t('radiant')}")
            rot = self._texto(texto_rad.strip(), 22, t.primaria)
            rot.move_to(p + DOWN * 0.5)
            caixas.append((rot.get_left()[0], rot.get_right()[0], rot.get_bottom()[1], rot.get_top()[1]))
            add(rot, v, p, 0.85)

        # primeiro todos os corpos e marcas, cada um ocupando seu lugar; depois os rótulos, que
        # desviam deles (13/12/2026: "Saturno" ao lado de Saturno caía em cima do disco da Lua)
        a_rotular = []
        for c in vista.corpos:
            v = vetor(c["ra"], c["dec"])
            p = tela(v)
            if c["tipo"] == "lua":
                mob, r, cor = self._lua(c, v, p, proj), 0.3, COR_LUA
            elif c["tipo"] == "sol":
                r, cor = 0.26, t.primaria
                mob = VGroup(*[Circle(radius=r * s, stroke_width=0, fill_color=cor, fill_opacity=o)
                               for s, o in ((2.0, 0.12), (1.45, 0.25), (1.0, 1.0))]).move_to(p)
            else:
                r = float(np.clip(0.075 + 0.028 * (1.5 - c.get("mag", 1.0)), 0.075, 0.16))
                cor = CORES_PLANETAS.get(c.get("nome"), "#FFFFFF")
                mob = VGroup(Circle(radius=r * 2.3, stroke_width=0, fill_color=cor, fill_opacity=0.22),
                             Circle(radius=r, stroke_width=0, fill_color=cor, fill_opacity=1)).move_to(p)
            add(mob, v, p, 0.82)
            nome = self._t(c.get("nome", ""))
            a_rotular.append((self._texto(f"{nome} · {c['rotulo']}" if c.get("rotulo") else nome, 24, cor), v, p, r))

        for m in vista.marcas:
            v = m["vet"]
            p = tela(v)
            add(Circle(radius=0.2, stroke_color=t.destaque, stroke_width=4).move_to(p), v, p, 0.82)
            a_rotular.append((self._texto(m["nome"], 24, t.destaque), v, p, 0.2))

        for _rot, _v, p, r in a_rotular:
            ocupa = r * 1.15
            caixas.append((p[0] - ocupa, p[0] + ocupa, p[1] - ocupa, p[1] + ocupa))
        for rot, v, p, r in a_rotular:
            colocar_rotulo(rot, p, r)
            add(rot, v, p, 0.88)

        # anotações fixas na janela: escala angular e data
        canto = self.centro + np.array([self.l / 2 - 0.35, -self.a / 2 + 0.36, 0])
        for graus in (20, 10, 5, 2, 1):
            comp = proj.comprimento(graus)
            if comp <= 0.3 * self.l:
                break
        barra = Line(canto + LEFT * comp, canto, stroke_width=3, color=t.texto_suave)
        tiques = VGroup(*[Line(x + UP * 0.07, x + DOWN * 0.07, stroke_width=3, color=t.texto_suave)
                          for x in (barra.get_start(), barra.get_end())])
        escala = VGroup(barra, tiques, self._texto(f"{graus}°", 17, t.texto_suave).next_to(barra, UP, buff=0.08))
        add(escala.set_opacity(0.8), None, escala.get_center(), 0.8, tipo="fixo")
        return pecas

    def _lua(self, c: dict, v: np.ndarray, p: np.ndarray, proj: Projecao) -> VGroup:
        """Disco da Lua com a fração iluminada certa; o lado claro aponta para o Sol na carta."""
        r = 0.27
        k = float(np.clip(c.get("fase", 0.5), 0, 1))
        ang = 0.0
        if c.get("sol"):
            s = vetor(*c["sol"])
            tang = s - np.dot(s, v) * v
            if np.linalg.norm(tang) > 1e-9:
                tang /= np.linalg.norm(tang)
                q = v * math.cos(math.radians(1)) + tang * math.sin(math.radians(1))
                (a, b), _ = proj(np.array([v, q]))
                ang = math.atan2(b[1] - a[1], b[0] - a[0])
        ts = np.linspace(-math.pi / 2, math.pi / 2, 40)
        contorno = [(r * math.cos(u), r * math.sin(u)) for u in ts] + \
                   [((1 - 2 * k) * r * math.cos(u), r * math.sin(u)) for u in ts[::-1]]  # borda + terminador
        rot = np.array([[math.cos(ang), -math.sin(ang)], [math.sin(ang), math.cos(ang)]])
        pts = [p + np.array([*(rot @ np.array(q)), 0]) for q in contorno]
        clara = VMobject(stroke_width=0, fill_color=COR_LUA, fill_opacity=1).set_points_as_corners([*pts, pts[0]])
        escura = Circle(radius=r, stroke_color=COR_LUA, stroke_width=1.5, stroke_opacity=0.35,
                        fill_color="#2B3346", fill_opacity=1).move_to(p)
        halo = Circle(radius=r * 1.9, stroke_width=0, fill_color=COR_LUA, fill_opacity=0.08 + 0.12 * k).move_to(p)
        return VGroup(halo, escura, clara)

    def _destacar(self, vista: Vista):
        """Constelações onde estão os corpos/marcas ficam com linhas e nomes mais fortes."""
        import ephem

        def const(v):
            ra, dec = radec(v)
            return ephem.constellation((math.radians(ra), math.radians(dec)))[0]  # época J2000
        alvo = {const(vetor(c["ra"], c["dec"])) for c in vista.corpos if c["tipo"] != "sol"}
        alvo |= {const(m["vet"]) for m in vista.marcas}
        if vista.radiante:
            alvo.add(const(vista.radiante["vet"]))
        for (abrev, *_), s in self.segs.items():
            s.opacidade = 0.62 if abrev in alvo else 0.28
        for chave, e in self.rotulos.items():
            if not chave.startswith("*"):
                base = 0.95 if chave in alvo else 0.55
                e.alfas = [(m, np.full_like(fa, base), sa) for m, fa, sa in e.alfas]
                e.f = -1.0

    # ── quadro a quadro ──
    def _posicionar(self, proj: Projecao, extras=()):
        pecas = [e for e in (*self.estrelas.values(), *self.rotulos.values(), *self.corpos, *extras)
                 if e.vet is not None]
        if pecas:
            xy, cosc = proj(np.array([e.vet for e in pecas]))
            margens = np.array([e.margem for e in pecas])
            folga = np.minimum(self.l / 2 - 0.1 - margens - np.abs(xy[:, 0]),
                               self.a / 2 - 0.1 - margens - np.abs(xy[:, 1]))
            vis = np.clip(folga / 0.22, 0, 1) * (cosc > 0)
            for e, (x, y), vv in zip(pecas, xy, vis):
                e.vis = float(vv)
                # corpos ficam inteiros até sair da janela; estrelas e nomes esmaecem na borda
                f = e.fator * ((1.0 if vv > 0 else 0.0) if e.tipo == "corpo" else vv)
                if f > 0.004:
                    e.ir(self.centro + np.array([x, y, 0]) + e.offset)
                e.aplicar(f)
        for e in (self.moldura, *self.corpos, *extras):
            if e.vet is None:
                e.aplicar(e.fator)
        mx, my = self.l / 2 - 0.1, self.a / 2 - 0.1
        if self.segs:
            segs = list(self.segs.values())
            pts, cs = proj(np.array([v for s in segs for v in (s.v1, s.v2)]))
            for n, s in enumerate(segs):
                a, b = pts[2 * n], pts[2 * n + 1]
                corte = _clip(a, b, -mx, mx, -my, my) if cs[2 * n] > 0 and cs[2 * n + 1] > 0 else None
                if corte is None or math.dist(*corte) < 1e-3:
                    s.colocar(None, None)
                else:
                    s.colocar(self.centro + np.array([*corte[0], 0]), self.centro + np.array([*corte[1], 0]))

    def _podar(self):
        """Esquece o que ficou fora da janela (deixa a renderização leve)."""
        for d in (self.estrelas, self.rotulos):
            for chave, e in list(d.items()):
                if e.vis <= 0:
                    e.sumir()
                    del d[chave]
        for chave, s in list(self.segs.items()):
            if not s.visivel:
                s.colocar(None, None)
                del self.segs[chave]

    def _limpar_pendente(self):
        for f in self.pendente:
            f()
        self.pendente = []

    # ── animações ──
    def entrar(self, vista_d: dict, run_time: float = 2.4) -> Animation:
        self._limpar_pendente()
        vista = Vista.de_dict(vista_d)
        proj = Projecao(vista.centro, vista.campo, self.l)
        evitar = [m["vet"] for m in vista.marcas] + [vetor(c["ra"], c["dec"]) for c in vista.corpos]
        self._garantir_ceu([vista.centro], proj, evitar)
        self.corpos = self._corpos(vista, proj)
        self.vista = vista
        self._destacar(vista)
        self.moldura.fator = 0.0
        self._posicionar(proj)
        for e in self.estrelas.values():   # descobre quem fica dentro da janela antes de podar
            e.vis = float(e.vis > 0 or e.fator == 0 and self._dentro(proj, e))
        self._podar()
        self.cena.add(self.raiz)
        self.visivel = True

        def revelar(alfa):
            self.moldura.fator = min(1.0, alfa / 0.15)
            for e in self.estrelas.values():
                e.fator = float(np.clip((alfa - 0.1 - 0.5 * e.ordem) / 0.2, 0, 1))
            for s in self.segs.values():
                s.fator = float(np.clip((alfa - 0.35) / 0.35, 0, 1))
            for e in (*self.rotulos.values(), *self.corpos):
                e.fator = float(np.clip((alfa - e.ordem) / 0.1, 0, 1))
            self._posicionar(proj)

        return _Quadro(self.raiz, revelar, run_time=run_time, rate_func=linear)

    def _dentro(self, proj: Projecao, e: _Peca) -> bool:
        (x, y), = proj(e.vet)[0]
        return abs(x) < self.l / 2 and abs(y) < self.a / 2 and float(proj(e.vet)[1][0]) > 0

    def ir_para(self, vista_d: dict, run_time: float = 2.6) -> Animation:
        """Panorâmica da vista atual até a nova: o céu desliza, os corpos trocam."""
        if not self.visivel:
            return self.entrar(vista_d)
        self._limpar_pendente()
        nova = Vista.de_dict(vista_d)
        c0, c1, z0, z1 = self.vista.centro, nova.centro, self.vista.campo, nova.campo
        p1 = Projecao(c1, z1, self.l)
        evitar = [m["vet"] for m in nova.marcas] + [vetor(c["ra"], c["dec"]) for c in nova.corpos]
        self._garantir_ceu([slerp(c0, c1, s) for s in np.linspace(0, 1, 9)],
                           Projecao(c0, max(z0, z1), self.l), evitar)
        for e in (*self.estrelas.values(), *self.rotulos.values()):
            e.fator = 1.0
        for s in self.segs.values():
            s.fator = 1.0
        velhos, novos = self.corpos, self._corpos(nova, p1)
        self.corpos = novos
        self.vista = nova
        self._destacar(nova)

        def mover(alfa):
            s = smooth(float(np.clip((alfa - 0.12) / 0.66, 0, 1)))
            proj = Projecao(slerp(c0, c1, s), z0 * (z1 / z0) ** s, self.l)
            for e in velhos:
                e.fator = float(np.clip(1 - alfa / 0.12, 0, 1))
            for e in novos:
                e.fator = float(np.clip((alfa - 0.78 - 0.5 * (e.ordem - 0.8)) / 0.12, 0, 1))
            self._posicionar(proj, extras=velhos)

        def limpar():
            for e in velhos:
                e.sumir()
            self._podar()
        self.pendente.append(limpar)
        return _Quadro(self.raiz, mover, run_time=run_time, rate_func=linear)

    def sair(self) -> Animation:
        """Esmaece a carta inteira e a tira da cena."""
        pecas = [e for e in (self.moldura, *self.estrelas.values(), *self.rotulos.values(), *self.corpos) if e.ativo]
        inicio = [(e, e.f) for e in pecas]
        segs = [(s, s.f) for s in self.segs.values() if s.ativo]
        raiz = self.raiz
        self.visivel = False
        self._reiniciar()

        def esmaecer(alfa):
            for e, f0 in inicio:
                e.f = -1.0
                e.aplicar(max(0.005, f0 * (1 - alfa)))
            for s, f0 in segs:
                s.mob.stroke_rgbas[:, 3] = f0 * (1 - alfa)

        return _Quadro(raiz, esmaecer, run_time=0.6, remover=True)
