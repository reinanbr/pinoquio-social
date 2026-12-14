"""Boletim automático "Sky This Week" — tudo calculado, nada inventado.

Fontes dos dados:
  • Lua e planetas: PyEphem (teorias VSOP87/ELP), posições geocêntricas → valem no mundo todo.
    Planeta "do anoitecer" = a leste do Sol (elongação > 0); "da madrugada" = a oeste.
  • Chuvas de meteoros: IMO Meteor Shower Calendar 2026, Tabela 5 (data do máximo, radiante α/δ,
    ZHR). As datas de pico variam ±1 dia por ano, por isso o texto diz "around".
  • Desenho do céu de cada bloco: eqpost.carta_ceu (estrelas reais + posições do PyEphem).
"""
from __future__ import annotations

import math
from datetime import date, datetime, timedelta

import numpy as np

from eqpost.conteudo import de_dict

MESES = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
MESES_PT = ["jan.", "fev.", "mar.", "abr.", "maio", "jun.", "jul.", "ago.", "set.", "out.", "nov.", "dez."]

# Textos por idioma (config.yaml → idioma). Os cálculos são os mesmos; só a redação muda.
# Em pt: horas no formato 24 h ("22h30"), datas "13 de dez.", vírgula decimal.
NOMES_PT = {"Moon": "Lua", "Sun": "Sol", "Mercury": "Mercúrio", "Venus": "Vênus", "Mars": "Marte",
            "Jupiter": "Júpiter", "Saturn": "Saturno"}
FASES_PT = {"New Moon": "Lua nova", "Full Moon": "Lua cheia", "First Quarter": "Lua quarto crescente",
            "Last Quarter": "Lua quarto minguante", "waxing crescent": "Lua crescente",
            "waning crescent": "Lua minguante", "waxing gibbous": "Lua gibosa crescente",
            "waning gibbous": "Lua gibosa minguante"}
# com a preposição certa: "em Leão", "na Baleia", "no Sextante"
CONSTELACOES_PT = {
    "Aries": "em Áries", "Taurus": "em Touro", "Gemini": "em Gêmeos", "Cancer": "em Câncer",
    "Leo": "em Leão", "Virgo": "em Virgem", "Libra": "em Libra", "Scorpius": "em Escorpião",
    "Ophiuchus": "em Ofiúco", "Sagittarius": "em Sagitário", "Capricornus": "em Capricórnio",
    "Aquarius": "em Aquário", "Pisces": "em Peixes", "Cetus": "na Baleia", "Orion": "em Órion",
    "Sextans": "no Sextante", "Pegasus": "em Pégaso", "Auriga": "no Cocheiro", "Crater": "na Taça",
    "Corvus": "no Corvo", "Hydra": "na Hidra", "Scutum": "no Escudo", "Serpens": "na Serpente",
}
CHUVAS_PT = {
    "Quadrantids": ("Quadrântidas", "do asteroide 2003 EH1"),
    "Lyrids": ("Líridas", "do cometa Thatcher"),
    "Eta Aquariids": ("Eta Aquáridas", "do cometa Halley"),
    "Southern Delta Aquariids": ("Delta Aquáridas do Sul", "do cometa 96P/Machholz"),
    "Perseids": ("Perseidas", "do cometa Swift-Tuttle"),
    "Orionids": ("Orionídeas", "do cometa Halley"),
    "Leonids": ("Leônidas", "do cometa Tempel-Tuttle"),
    "Geminids": ("Geminídeas", "do asteroide 3200 Faetonte"),
    "Ursids": ("Ursídeas", "do cometa 8P/Tuttle"),
}
DICAS_PT = [
    "Para ver meteoros não precisa de telescópio: deite, dê 20 minutos para os olhos se adaptarem e não olhe o celular.",
    "Planetas brilham com luz firme; estrelas cintilam. Use isso para achá-los.",
    "Um binóculo é um ótimo primeiro telescópio. Aponte para o terminador da Lua, onde as sombras são mais longas.",
    "Use uma lanterna de luz vermelha para não perder a visão noturna ao consultar a carta do céu.",
    "A melhor vista é com a Lua abaixo do horizonte ou num crescente fino.",
]
FAIXAS_PT = {
    "DUSK": ("ANOITECER", "No oeste, depois do pôr do sol: {}."),
    "EVENING": ("NOITE", "{}."),
    "ALL NIGHT": ("NOITE TODA", "Perto da oposição, no auge do brilho: {}."),
    "LATE NIGHT": ("MADRUGADA", "{}."),
    "DAWN": ("AMANHECER", "No leste, antes do nascer do sol: {}."),
}
_IDIOMA = "en"   # definido por gerar_item (config.yaml → idioma)


def _pt() -> bool:
    return _IDIOMA == "pt"


def _art(prep: str, hora: str) -> str:
    """Preposição + artigo antes de uma hora em pt: ('de', '22h30') → 'das ~22h30';
    ('de', 'meia-noite') → 'da ~meia-noite'; ('a', '1h') → 'à ~1h'; ('a', '23h') → 'às ~23h'."""
    singular = hora.startswith(("meia-noite", "1h", "0h"))
    if hora.startswith("meio-dia"):
        return f"{'do' if prep == 'de' else 'ao'} ~{hora}"
    if prep == "de":
        return f"{'da' if singular else 'das'} ~{hora}"
    return f"{'à' if singular else 'às'} ~{hora}"


def _nome(n: str) -> str:
    """Nome de astro para o texto (a carta traduz os seus sozinha)."""
    return NOMES_PT.get(n, n) if _pt() else n


def _fase_txt(f: str) -> str:
    return FASES_PT.get(f, f) if _pt() else f

# nome, (mês, noite de início), ZHR, radiante (α, δ em graus, J2000), cometa/asteroide de origem
# Fonte: IMO Meteor Shower Calendar 2026, Tabela 5 (o máximo cai na madrugada seguinte à noite indicada).
CHUVAS = [
    ("Quadrantids", (1, 2), 80, (230, 49), "asteroid 2003 EH1"),
    ("Lyrids", (4, 21), 18, (271, 34), "comet Thatcher"),
    ("Eta Aquariids", (5, 5), 50, (338, -1), "Halley's Comet"),
    ("Southern Delta Aquariids", (7, 30), 25, (340, -16), "comet 96P/Machholz"),
    ("Perseids", (8, 12), 100, (48, 58), "comet Swift-Tuttle"),
    ("Orionids", (10, 20), 20, (95, 16), "Halley's Comet"),
    ("Leonids", (11, 16), 15, (152, 22), "comet Tempel-Tuttle"),
    ("Geminids", (12, 13), 150, (112, 33), "asteroid 3200 Phaethon"),
    ("Ursids", (12, 21), 10, (217, 76), "comet 8P/Tuttle"),
]

DICAS = [
    "No telescope needed for meteors: lie back, give your eyes 20 minutes to adapt and avoid looking at your phone.",
    "Planets shine with a steady light, while stars twinkle. Use that to spot them.",
    "Binoculars are a great first telescope. Try them on the Moon's terminator, where shadows are longest.",
    "Use a red flashlight to keep your night vision while checking a star map.",
    "The best views come when the Moon is below the horizon or a thin crescent.",
]

PLANETAS = [("Mercury", 16), ("Venus", 8), ("Mars", 15), ("Jupiter", 12), ("Saturn", 15)]

# Janelas de visibilidade em HORA LOCAL (tempo solar médio; o relógio pode diferir ~±1 h pelo fuso/
# horário de verão). Calculadas nas latitudes de referência e resumidas numa faixa única que vale
# para ~30°S–40°N, onde vive a maior parte do público. A hora do ponto mais alto (culminação) é a
# mesma em qualquer latitude.
LATS_REF = (40.0, 0.0, -30.0)
FAIXA_LATS = "30°S–40°N"
ALT_MIN = 10.0        # graus acima do horizonte para contar como "visível"
SOL_ESCURO = -6.0     # fim do crepúsculo civil: Lua e planetas brilhantes já aparecem
PASSO = 5             # minutos da varredura
ARREDONDAR = 15       # minutos


def _ephem():
    try:
        import ephem
        return ephem
    except ImportError:
        return None


def disponivel() -> bool:
    return _ephem() is not None


def _dt(ephem_date) -> datetime:
    return ephem_date.datetime()  # UTC, sem tzinfo (formato que o PyEphem usa)


def _dia(d: date | datetime) -> str:
    """'Dec 13' / '13 de dez.'"""
    return f"{d.day} de {MESES_PT[d.month - 1]}" if _pt() else f"{MESES[d.month - 1]} {d.day}"


def _dia_rotulo(d: date | datetime) -> str:
    """Data em caixa alta para rótulos: 'DEC 13' / '13 DEZ'."""
    return f"{d.day} {MESES_PT[d.month - 1].rstrip('.').upper()}" if _pt() else _dia(d).upper()


def _noites(noite: date, seguinte: date, rotulo: bool = False) -> str:
    """Noite de um dia para o outro: 'Dec 13–14' / '13–14 de dez.' (rótulo: 'DEC 13–14' / '13–14 DEZ')."""
    if _pt():
        mes = MESES_PT[noite.month - 1]
        return f"{noite.day}–{seguinte.day} {mes.rstrip('.').upper()}" if rotulo else f"{noite.day}–{seguinte.day} de {mes}"
    return f"{_dia(noite).upper() if rotulo else _dia(noite)}–{seguinte.day}"


def _mag(m: float) -> str:
    s = f"{m:.1f}".replace("-", "−")
    return s.replace(".", ",") if _pt() else s


def _num(x: float, casas: int) -> str:
    s = f"{x:.{casas}f}"
    return s.replace(".", ",") if _pt() else s


def _graus(ang) -> float:
    return math.degrees(float(ang))


def _corpo(ephem, nome: str, quando: datetime, rotulo: str | None = None) -> dict:
    """Posição astrométrica J2000 (mesma época do catálogo de estrelas) para o desenho do céu."""
    if nome == "Moon":
        lua, sol = ephem.Moon(quando), ephem.Sun(quando)
        return {"tipo": "lua", "nome": "Moon", "ra": _graus(lua.a_ra), "dec": _graus(lua.a_dec),
                "fase": float(lua.moon_phase), "sol": [_graus(sol.a_ra), _graus(sol.a_dec)], "rotulo": rotulo}
    b = getattr(ephem, nome)(quando)
    tipo = "sol" if nome == "Sun" else "planeta"
    return {"tipo": tipo, "nome": nome, "ra": _graus(b.a_ra), "dec": _graus(b.a_dec), "mag": float(b.mag)}


def _vet(c: dict) -> np.ndarray:
    ra, dec = math.radians(c["ra"]), math.radians(c["dec"])
    return np.array([math.cos(dec) * math.cos(ra), math.cos(dec) * math.sin(ra), math.sin(dec)])


def _sep(a: dict, b: dict) -> float:
    return math.degrees(math.acos(max(-1.0, min(1.0, float(_vet(a) @ _vet(b))))))


def _hora(quando: datetime) -> str:
    return f"{_dia_rotulo(quando)} · {quando:%H:%M} UTC"


def _vista(ephem, quando: datetime, principais: list[dict], campo_min: float = 40,
           extra: dict | None = None, com_lua: bool = True, centro: dict | None = None) -> dict:
    """Carta centrada nos corpos principais (ou em `centro`); inclui os outros corpos que
    estiverem no campo naquele instante — tudo calculado para a mesma data/hora."""
    soma = sum(_vet(c) for c in (principais or [centro]))
    centro = soma / np.linalg.norm(soma)
    ra0 = math.degrees(math.atan2(centro[1], centro[0])) % 360
    dec0 = math.degrees(math.asin(centro[2]))
    raio = max((_sep(c, {"ra": ra0, "dec": dec0}) for c in principais), default=0)
    campo = float(min(110, max(campo_min, 2 * raio + 26)))
    nomes = {c["nome"] for c in principais}
    corpos = list(principais)
    candidatos = [n for n, _ in PLANETAS] + ["Sun"] + (["Moon"] if com_lua else [])
    for nome in candidatos:
        if nome in nomes:
            continue
        c = _corpo(ephem, nome, quando)
        if _sep(c, {"ra": ra0, "dec": dec0}) < campo * 0.42:
            corpos.append(c)
    return {"centro": [round(ra0, 3), round(dec0, 3)], "campo": round(campo, 1),
            "quando": _hora(quando), "corpos": corpos, **(extra or {})}


def _fase_lua(ephem, quando: datetime) -> tuple[str, float]:
    lua = ephem.Moon(quando)
    ilum = lua.phase
    crescente = ephem.next_full_moon(quando) < ephem.next_new_moon(quando)
    if ilum < 3:
        nome = "New Moon"
    elif ilum > 97:
        nome = "Full Moon"
    elif 45 <= ilum <= 55:
        nome = "First Quarter" if crescente else "Last Quarter"
    elif ilum < 50:
        nome = "waxing crescent" if crescente else "waning crescent"
    else:
        nome = "waxing gibbous" if crescente else "waning gibbous"
    return nome, ilum


def _objeto(ephem, alvo):
    """Nome do PyEphem ('Jupiter', 'Moon') ou (ra, dec) J2000 em graus (ex.: radiante)."""
    if isinstance(alvo, str):
        return getattr(ephem, alvo)()
    corpo = ephem.FixedBody()
    corpo._ra, corpo._dec, corpo._epoch = math.radians(alvo[0]), math.radians(alvo[1]), ephem.J2000
    return corpo


def _janela_lat(ephem, alvo, noite: date, lat: float):
    """Na noite que começa em `noite`, em minutos desde o meio-dia local (longitude 0, então UTC =
    hora local média): (início, fim, começa_no_escurecer, vai_até_o_amanhecer) ou None."""
    obs = ephem.Observer()
    obs.lat, obs.lon, obs.pressure = str(lat), "0", 0
    sol, corpo = ephem.Sun(), _objeto(ephem, alvo)
    meio_dia = datetime(noite.year, noite.month, noite.day, 12)
    escuro, visivel = [], []
    for m in range(0, 24 * 60, PASSO):
        obs.date = meio_dia + timedelta(minutes=m)
        sol.compute(obs)
        if math.degrees(sol.alt) > SOL_ESCURO:
            continue
        escuro.append(m)
        corpo.compute(obs)
        if math.degrees(corpo.alt) >= ALT_MIN:
            visivel.append(m)
    if not visivel:
        return None
    return visivel[0], visivel[-1], visivel[0] == escuro[0], visivel[-1] == escuro[-1]


def _noite_de(instante: datetime) -> date:
    """Noite (data em que começa) cuja meia-noite fica mais perto do instante UTC dado."""
    return (instante - timedelta(hours=12)).date()


def _arred(m: float) -> int:
    return int(round(m / ARREDONDAR) * ARREDONDAR)


def _relogio(m: int, palavras: bool = True) -> str:
    """Minutos desde o meio-dia → '10:30 PM', '4 AM', 'midnight' ('12 AM' dentro de intervalos).
    Em pt: '22h30', '4h', 'meia-noite' ('0h' dentro de intervalos)."""
    h, mi = divmod((12 * 60 + m) % (24 * 60), 60)
    if _pt():
        if palavras and (h, mi) in ((0, 0), (12, 0)):
            return "meia-noite" if h == 0 else "meio-dia"
        return f"{h}h" if mi == 0 else f"{h}h{mi:02d}"
    if palavras and (h, mi) == (0, 0):
        return "midnight"
    if palavras and (h, mi) == (12, 0):
        return "noon"
    sufixo = "AM" if h < 12 else "PM"
    h12 = h % 12 or 12
    return f"{h12} {sufixo}" if mi == 0 else f"{h12}:{mi:02d} {sufixo}"


def _faixa(a: int, b: int) -> str:
    """'10:30–11:45 PM', '11:15 PM–12:15 AM' ou um horário só quando coincidem."""
    if a == b:
        return _relogio(a)
    ra, rb = _relogio(a, palavras=False), _relogio(b, palavras=False)
    if ra.endswith(("AM", "PM")) and rb.endswith(("AM", "PM")) and ra[-2:] == rb[-2:]:
        return f"{ra[:-3]}–{rb}"
    return f"{ra}–{rb}"


def _ponta(por_lat: list, i: int) -> tuple[str, str | None]:
    """Início (i=0) ou fim (i=1) da janela resumido para todas as latitudes → (horário, ressalva).
    Faixa estreita → ('10:30–11:45 PM', None); faixa larga demais (> 1h30) → horário da latitude em
    que o alvo fica mais tempo visível + sentido da variação: ('7:30 PM', 'later farther south')."""
    vals = [(lat, _arred(j[i])) for lat, j in por_lat]
    lo, hi = min(v for _, v in vals), max(v for _, v in vals)
    if hi - lo <= 90:
        return _faixa(lo, hi), None
    lat_b, j_b = max(por_lat, key=lambda x: x[1][1] - x[1][0])
    v_b = _arred(j_b[i])
    lat_o, v_o = max(((lat, v) for lat, v in vals if lat != lat_b), key=lambda x: abs(x[0] - lat_b))
    if _pt():
        quando = "mais tarde" if v_o > v_b else "mais cedo"
        onde = "ao sul" if lat_o < lat_b else "ao norte"
    else:
        quando = "later" if v_o > v_b else "earlier"
        onde = "farther south" if lat_o < lat_b else "farther north"
    return _relogio(v_b), f"{quando} {onde}"


def _visibilidade(ephem, alvo, noite: date) -> dict | None:
    """Janela resumida para ~30°S–40°N: {'inicio', 'fim', 'pico'} já em texto (inglês), ou None se
    o alvo não aparece com o céu escuro em nenhuma das latitudes de referência."""
    por_lat = [(lat, j) for lat in LATS_REF if (j := _janela_lat(ephem, alvo, noite, lat))]
    if not por_lat:
        return None
    janelas = [j for _, j in por_lat]
    inicio, n_ini = ("dusk", None) if all(j[2] for j in janelas) else _ponta(por_lat, 0)
    fim, n_fim = ("dawn", None) if all(j[3] for j in janelas) else _ponta(por_lat, 1)
    if n_ini and n_fim:
        nota = "varia com a latitude" if _pt() else "varies with latitude"
    elif n_ini or n_fim:
        dois_horarios = inicio != "dusk" and fim != "dawn"   # deixa claro qual ponta varia
        ponta = (("começa " if n_ini else "termina ") if _pt() else ("starts " if n_ini else "ends "))
        nota = (ponta if dois_horarios else "") + (n_ini or n_fim)
    else:
        nota = None
    # culminação (igual em toda latitude): só faz sentido citar se cair dentro de alguma janela
    obs = ephem.Observer()
    obs.lon, obs.date = "0", datetime(noite.year, noite.month, noite.day, 12)
    m_pico = (_dt(obs.next_transit(_objeto(ephem, alvo))) - datetime(noite.year, noite.month, noite.day, 12))
    m_pico = m_pico.total_seconds() / 60
    pico = _relogio(_arred(m_pico)) if any(j[0] <= m_pico <= j[1] for j in janelas) else None
    return {"inicio": inicio, "fim": fim, "pico": pico, "nota": nota}


def _frase_vis(v: dict | None, nome: str | None = None, verbo: str = "Visible", pico: str = "highest") -> str:
    """'Jupiter visible from ~10:30–11:45 PM until dawn, highest ~4:15 AM (local time).'
    Em pt: 'Júpiter visível das ~22h30–23h45 até o amanhecer, culmina ~4h15 (hora local).'"""
    if not v:
        return ""
    if _pt():
        if v["inicio"] == "dusk" and v["fim"] == "dawn":
            janela = "a noite toda"
        elif v["inicio"] == "dusk":
            janela = f"do anoitecer até ~{v['fim']}"
        elif v["fim"] == "dawn":
            janela = f"{_art('de', v['inicio'])} até o amanhecer"
        else:
            janela = f"{_art('de', v['inicio'])} {_art('a', v['fim'])}"
        verbo = {"Visible": "Visível", "Watch": "Observe"}.get(verbo, verbo)
        pico = {"highest": "culmina", "peak rates": "pico"}.get(pico, pico)
        sujeito = f"{nome} {verbo.lower()}" if nome else verbo
        extra = f", {pico} ~{v['pico']}" if v.get("pico") else ""
        nota = f"; {v['nota']}" if v.get("nota") else ""
        return f" {sujeito} {janela}{extra} (hora local{nota})."
    if v["inicio"] == "dusk" and v["fim"] == "dawn":
        janela = "all night"
    elif v["inicio"] == "dusk":
        janela = f"from dusk until ~{v['fim']}"
    elif v["fim"] == "dawn":
        janela = f"from ~{v['inicio']} until dawn"
    else:
        janela = f"from ~{v['inicio']} to ~{v['fim']}"
    sujeito = f"{nome} {verbo.lower()}" if nome else verbo
    extra = f", {pico} ~{v['pico']}" if v.get("pico") else ""
    nota = f"; {v['nota']}" if v.get("nota") else ""
    return f" {sujeito} {janela}{extra} (local time{nota})."


def _linha_carta(v: dict | None, pico: str = "peak") -> str | None:
    """Versão curta para a carta: '10:30–11:45 PM → dawn · peak 4:15 AM'."""
    if not v:
        return None
    if _pt():
        ponta = {"dusk": "anoitecer", "dawn": "amanhecer"}
        partes = ["a noite toda" if (v["inicio"], v["fim"]) == ("dusk", "dawn")
                  else f"{ponta.get(v['inicio'], v['inicio'])} → {ponta.get(v['fim'], v['fim'])}"]
        pico = {"highest": "culmina", "peak rates": "pico"}.get(pico, pico)
    else:
        partes = ["all night" if (v["inicio"], v["fim"]) == ("dusk", "dawn") else f"{v['inicio']} → {v['fim']}"]
    if v.get("pico"):
        partes.append(f"{pico} {v['pico']}")
    if v.get("nota"):
        partes.append(v["nota"])
    return " · ".join(partes)


def _fases_na_semana(ephem, inicio: datetime, fim: datetime):
    eventos = []
    for nome, func in [("New Moon", ephem.next_new_moon), ("First Quarter", ephem.next_first_quarter_moon),
                       ("Full Moon", ephem.next_full_moon), ("Last Quarter", ephem.next_last_quarter_moon)]:
        quando = _dt(func(inicio))
        if quando < fim:
            eventos.append((quando, nome))
    return sorted(eventos)


# faixas de elongação (graus a leste + / a oeste − do Sol) → quando o planeta aparece
FAIXAS = [
    # o rótulo (DUSK, LATE NIGHT…) e a janela de horário já dizem quando; a frase só diz onde/como
    ("DUSK", "Low in the west after sunset: {}.", lambda e: 0 < e < 90),
    ("EVENING", "{}.", lambda e: 90 <= e < 160),
    ("ALL NIGHT", "Near opposition, at its brightest: {}.", lambda e: abs(e) >= 160),
    ("LATE NIGHT", "{}.", lambda e: -160 < e <= -90),
    ("DAWN", "Low in the east before sunrise: {}.", lambda e: -90 < e < 0),
]


def _planetas(ephem, quando: datetime):
    """Devolve [(rótulo, frase, [planetas])] só das faixas com algum planeta visível."""
    grupos = {rot: [] for rot, _, _ in FAIXAS}
    for nome, minimo in PLANETAS:
        p = getattr(ephem, nome)(quando)
        elong = math.degrees(float(p.elong))
        if abs(elong) < minimo:
            continue  # perdido no brilho do Sol
        info = {"nome": nome, "mag": p.mag, "const": ephem.constellation(p)[1], "elong": elong}
        for rot, _, cond in FAIXAS:
            if cond(elong):
                grupos[rot].append(info)
                break
    return [(rot, frase, sorted(grupos[rot], key=lambda i: i["mag"]))
            for rot, frase, _ in FAIXAS if grupos[rot]]


def _e(itens: list[str]) -> str:
    return itens[0] if len(itens) == 1 else ", ".join(itens[:-1]) + (" e " if _pt() else " and ") + itens[-1]


def _lista_planetas(infos: list[dict]) -> str:
    """'*Jupiter* (mag −2.2) and Mars in Leo' — planetas na mesma constelação ficam juntos."""
    grupos: list[tuple[str, list[str]]] = []
    for i, p in enumerate(infos[:3]):
        nome = f"*{_nome(p['nome'])}* (mag {_mag(p['mag'])})" if i == 0 and p["mag"] < 0 else _nome(p["nome"])
        for const, nomes in grupos:
            if const == p["const"]:
                nomes.append(nome)
                break
        else:
            grupos.append((p["const"], [nome]))
    if _pt():
        return _e([f"{_e(nomes)} {CONSTELACOES_PT.get(const, f'em {const}')}" for const, nomes in grupos])
    return _e([f"{_e(nomes)} in {const}" for const, nomes in grupos])


def _encontros(ephem, inicio: datetime, dias: int):
    """Aproximações Lua–planeta (< 4°) e planeta–planeta (< 2°) na semana."""
    eventos = []
    corpos = [n for n, _ in PLANETAS]
    pares = [("Moon", n, 4.0) for n in corpos] + [
        (a, b, 2.0) for i, a in enumerate(corpos) for b in corpos[i + 1:]]
    for a, b, limite in pares:
        melhor = None
        for h in range(0, dias * 24, 2):
            t = inicio + timedelta(hours=h)
            ca, cb = getattr(ephem, a)(t), getattr(ephem, b)(t)
            sep = math.degrees(float(ephem.separation(ca, cb)))
            if melhor is None or sep < melhor[0]:
                melhor = (sep, t)
        if melhor and melhor[0] < limite:
            sol_b = abs(math.degrees(float(getattr(ephem, b)(melhor[1]).elong)))
            if sol_b > 15:  # visível (longe do brilho do Sol)
                eventos.append((melhor[1], a, b, melhor[0]))
    return sorted(eventos)[:2]


def _chuvas(ephem, inicio: date, dias: int):
    achadas = []
    for nome, (mes, dia), zhr, radiante, origem in CHUVAS:
        for ano in (inicio.year, inicio.year + 1):
            noite = date(ano, mes, dia)
            if inicio - timedelta(days=1) <= noite < inicio + timedelta(days=dias):
                lua_nome, ilum = _fase_lua(ephem, datetime(ano, mes, dia, 23))
                achadas.append((noite, nome, zhr, radiante, origem, ilum))
    return achadas


def gerar_item(inicio: date, cfg: dict, dias: int = 7):
    """Monta um Item do tipo 'noticia' com o céu dos próximos `dias`, no idioma do config."""
    global _IDIOMA
    anterior, _IDIOMA = _IDIOMA, ("pt" if cfg.get("idioma") == "pt" else "en")
    try:
        item = _gerar_item(inicio, dias)
    finally:
        _IDIOMA = anterior
    item.idioma = "pt" if cfg.get("idioma") == "pt" else "en"
    return item


def _gerar_item(inicio: date, dias: int):
    ephem = _ephem()
    if ephem is None:
        raise RuntimeError("PyEphem não instalado (pip install ephem)")
    pt = _pt()
    t0 = datetime(inicio.year, inicio.month, inicio.day)
    fim = t0 + timedelta(days=dias)
    meio = t0 + timedelta(days=dias / 2)
    ultimo = (fim - timedelta(days=1)).date()
    if pt:
        periodo = (f"{inicio.day} a {_dia(ultimo)}" if ultimo.month == inicio.month
                   else f"{_dia(inicio)} a {_dia(ultimo)}")
        periodo_curto = (f"{inicio.day}–{ultimo.day} {MESES_PT[ultimo.month - 1]}" if ultimo.month == inicio.month
                         else f"{inicio.day} {MESES_PT[inicio.month - 1]}–{ultimo.day} {MESES_PT[ultimo.month - 1]}")
    else:
        periodo = (f"{_dia(inicio)}–{ultimo.day}" if ultimo.month == inicio.month
                   else f"{_dia(inicio)} – {_dia(ultimo)}")

    capitulos, resumo = [], []

    # Lua
    fases = _fases_na_semana(ephem, t0, fim)
    nome_fase, ilum = _fase_lua(ephem, t0)
    if fases:
        quando, fase = fases[0]
        if pt:
            extra = {"New Moon": "Céu escuro: perfeito para galáxias e nebulosas fracas.",
                     "Full Moon": "O brilho dela apaga estrelas e galáxias fracas.",
                     "First Quarter": "Olhe ao longo do terminador: as sombras nas crateras ficam longas.",
                     "Last Quarter": "O começo da noite fica escuro para galáxias e nebulosas fracas."}[fase]
            texto = f"*{_fase_txt(fase)}* em {_dia(quando)}, às {quando:%H:%M} UTC."
            rotulo_lua = _fase_txt(fase).removeprefix("Lua ")
        else:
            extra = {"New Moon": "Dark skies: perfect for faint galaxies and nebulae.",
                     "Full Moon": "Its glare washes out faint stars and galaxies.",
                     "First Quarter": "Look along the terminator for long shadows on craters.",
                     "Last Quarter": "Evenings stay dark for faint galaxies and nebulae."}[fase]
            texto = f"*{fase}* on {_dia(quando)} at {quando:%H:%M} UTC."
            rotulo_lua = fase
        vis = _visibilidade(ephem, "Moon", _noite_de(quando))
        capitulos.append({"ano_texto": _dia_rotulo(quando),
                          "texto": texto + (_frase_vis(vis) or f" {extra}"),
                          "ceu": _vista(ephem, quando, [_corpo(ephem, "Moon", quando, rotulo_lua)], campo_min=60,
                                        extra={"janela": _linha_carta(vis, "highest")})})
        resumo.append(f"{_fase_txt(fase)} em {_dia(quando)}" if pt else f"{fase} on {_dia(quando)}")
    else:
        vis = _visibilidade(ephem, "Moon", inicio)
        texto = (f"A semana começa com {_fase_txt(nome_fase).lower()}, {ilum:.0f}% iluminada." if pt
                 else f"The Moon starts the week as a {nome_fase}, {ilum:.0f}% lit.")
        capitulos.append({"ano_texto": "LUA" if pt else "MOON",
                          "texto": texto + _frase_vis(vis),
                          "ceu": _vista(ephem, t0, [_corpo(ephem, "Moon", t0)], campo_min=60,
                                        extra={"janela": _linha_carta(vis, "highest")})})

    # Planetas (janela do mais brilhante do grupo, calculada para o meio da semana)
    for rot, frase, infos in _planetas(ephem, meio):
        principais = [_corpo(ephem, p["nome"], meio) for p in infos[:3]]
        vis, nome_vis = None, None
        for p in infos[:3]:
            if (vis := _visibilidade(ephem, p["nome"], meio.date())):
                nome_vis = _nome(p["nome"]) if len(infos) > 1 else None
                break
        apos = infos[0]["elong"] > 0
        if vis:
            horario = _frase_vis(vis, nome_vis)
        elif pt:  # nunca passa de ALT_MIN com o céu escuro: aparece só no crepúsculo claro
            horario = " Só no crepúsculo, " + ("depois do pôr do sol." if apos else "antes do nascer do sol.")
        else:
            horario = " Low in the twilight glow " + ("after sunset." if apos else "before sunrise.")
        rot_txt, frase_txt = FAIXAS_PT[rot] if pt else (rot, frase)
        capitulos.append({"ano_texto": rot_txt, "texto": frase_txt.format(_lista_planetas(infos)) + horario,
                          "ceu": _vista(ephem, meio, principais, campo_min=50,
                                        extra={"janela": _linha_carta(vis, "highest")})})
        resumo.append(f"{rot_txt.lower()}: " + ", ".join(_nome(p["nome"]) for p in infos))

    # Encontros
    for quando, a, b, sep in _encontros(ephem, t0, dias):
        if a == "Moon":
            fase_nome, _ = _fase_lua(ephem, quando)
            if pt:
                texto = f"A {_fase_txt(fase_nome).lower()} passa a cerca de {sep:.0f}° de *{_nome(b)}*."
            else:
                fase_txt = fase_nome if "Moon" in fase_nome or "Quarter" in fase_nome else f"{fase_nome} Moon"
                texto = f"The {fase_txt} passes about {sep:.0f}° from *{b}*."
        elif pt:
            texto = f"*{_nome(a)}* e *{_nome(b)}* aparecem a só {_num(sep, 1)}° um do outro no céu."
        else:
            texto = f"*{a}* and *{b}* appear just {sep:.1f}° apart in the sky."
        vis = _visibilidade(ephem, b, _noite_de(quando))   # os dois estão juntos: vale a janela do planeta
        principais = [_corpo(ephem, a, quando), _corpo(ephem, b, quando)]
        capitulos.append({"ano_texto": _dia_rotulo(quando), "texto": texto + _frase_vis(vis),
                          "ceu": _vista(ephem, quando, principais, campo_min=22,
                                        extra={"janela": _linha_carta(vis, "highest")})})
        resumo.append(f"aproximação {_nome(a)}–{_nome(b)} em {_dia(quando)}" if pt
                      else f"{a}–{b} close approach on {_dia(quando)}")

    # Chuvas de meteoros
    dicas = DICAS_PT if pt else DICAS
    dica = dicas[inicio.isocalendar()[1] % len(dicas)]
    for noite, nome, zhr, (ra_rad, dec), origem, ilum_pico in _chuvas(ephem, inicio, dias):
        seguinte = noite + timedelta(days=1)
        pico = datetime(seguinte.year, seguinte.month, seguinte.day, 0)
        vis = _visibilidade(ephem, (ra_rad, dec), noite)   # radiante acima do horizonte com céu escuro
        nome_txt, origem_txt = CHUVAS_PT.get(nome, (nome, origem)) if pt else (nome, origem)
        vista = _vista(ephem, pico, [], campo_min=80, centro={"ra": ra_rad, "dec": dec},
                       extra={"radiante": {"nome": nome_txt, "ra": ra_rad, "dec": dec},
                              "janela": _linha_carta(vis, "peak rates")})
        vista["quando"] = (f"NOITE DE {_noites(noite, seguinte, rotulo=True)}" if pt
                           else f"NIGHT OF {_noites(noite, seguinte, rotulo=True)}")
        rotulo = _noites(noite, seguinte, rotulo=True)
        if pt:
            hemis = ("melhor no Hemisfério Norte" if dec > 30 else
                     "melhor no Hemisfério Sul" if dec < -20 else "visível nos dois hemisférios")
            lua = ("A Lua quase não atrapalha: condições excelentes" if ilum_pico < 30 else
                   "A Lua clara vai esconder os meteoros mais fracos" if ilum_pico > 60 else "O luar é moderado")
            texto = (f"Pico das *{nome_txt}* na noite de {_noites(noite, seguinte)}: "
                     f"até ~{zhr} meteoros/hora com céu ideal, {hemis}.")
        else:
            hemis = ("best from the Northern Hemisphere" if dec > 30 else
                     "best from the Southern Hemisphere" if dec < -20 else "visible from both hemispheres")
            lua = ("The Moon is dark, so conditions are excellent" if ilum_pico < 30 else
                   "A bright Moon will hide the fainter ones" if ilum_pico > 60 else "Moonlight is moderate")
            texto = (f"The *{nome}* peak the night of {_noites(noite, seguinte)}: "
                     f"up to ~{zhr} meteors/hour under ideal skies, {hemis}.")
        capitulos.append({"ano_texto": rotulo, "texto": texto, "ceu": vista})
        horario = _frase_vis(vis, verbo="Watch", pico="peak rates").strip()
        restos = (f"Esses meteoros são restos {origem_txt}." if pt else f"These meteors are debris from {origem}.")
        capitulos.append({"texto": f"{horario} {lua}." if horario else f"{lua}. {restos}"})
        resumo.append(f"pico das {nome_txt} (~{zhr}/h, restos {origem_txt})" if pt
                      else f"{nome} meteor shower peak (~{zhr}/h, debris from {origem})")
        dica = dicas[0]

    faixa_lats = FAIXA_LATS
    if pt:
        dados = {
            "titulo": f"Céu da Semana · {periodo_curto}",
            "gancho": f"O que ver no céu de {periodo}, esteja onde estiver.",
            "tags": ["ceunoturno", "observacaodoceu", "astronomia"],
            "legenda": f"Seu guia do céu de {periodo} de {inicio.year}: " + "; ".join(resumo)
                       + f". Horários das fases da Lua em UTC; janelas de observação em hora local aproximada, "
                         f"válidas para latitudes de {faixa_lats}.",
            "assinatura": f"Calculado com PyEphem · hora local para {faixa_lats}",
            "fontes": ["Posições da Lua e dos planetas calculadas com PyEphem (teorias VSOP87/ELP).",
                       f"Janelas de observação: astro a pelo menos {ALT_MIN:.0f}° de altura com o Sol {abs(SOL_ESCURO):.0f}° "
                       f"abaixo do horizonte, calculadas para latitudes de {faixa_lats} em tempo solar médio local "
                       "(o relógio pode diferir em cerca de uma hora por causa do fuso e do horário de verão).",
                       "Chuvas de meteoros: IMO Meteor Shower Calendar 2026 (International Meteor Organization).",
                       "Cartas celestes: dados de estrelas e constelações do d3-celestial (Hipparcos / Yale BSC)."],
        }
    else:
        dados = {
            "titulo": f"Sky This Week · {periodo}",
            "gancho": f"What to see in the night sky this week, {periodo}. Wherever you are.",
            "tags": ["skywatching", "nightsky", "astronomy"],
            "legenda": f"Your sky guide for {periodo}, {inicio.year}: " + "; ".join(resumo)
                       + f". Moon phase times in UTC; viewing windows in approximate local time for latitudes {faixa_lats}.",
            "assinatura": f"Computed with PyEphem · local times for {faixa_lats}",
            "fontes": ["Moon and planet positions computed with PyEphem (VSOP87/ELP theories).",
                       f"Viewing windows: object at least {ALT_MIN:.0f}° high with the Sun {abs(SOL_ESCURO):.0f}° below "
                       f"the horizon, computed for latitudes {faixa_lats} in local mean solar time "
                       "(your clock may differ by about an hour because of time zones and daylight saving).",
                       "Meteor shower data: IMO Meteor Shower Calendar 2026 (International Meteor Organization).",
                       "Star charts: d3-celestial star and constellation data (Hipparcos / Yale BSC)."],
        }
    dados.update({"id": f"sky_{inicio.isoformat()}", "tipo": "noticia", "categoria": "astronomia",
                  "capitulos": capitulos[:7], "curiosidade": dica})
    return de_dict(dados, f"sky_{inicio.isoformat()}")
