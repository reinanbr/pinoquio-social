"""Rolagens de verdade para o "aquecimento" nos apps (pedido do usuário em 14/12/2026: "quero que
capture a rolagem que vou dar no feed para você usar").

A gravação vem dos eventos crus da tela de toque (adb shell getevent -lt /dev/input/eventN), com o
app que estava na frente a cada poucos segundos. Daqui sai uma biblioteca (assets/celular/rolagens.json):
  gestos  o trajeto de cada deslize do usuário (instante relativo, x e y em fração da tela)
  pausas  quanto tempo ele ficou olhando um post antes de rolar de novo, por app
e o Celular.aquecer() repete esses deslizes (com uma pequena variação) e essas pausas.

  python -m eqpost.gestos eventos.txt apps.log      # resume e grava a biblioteca
"""
from __future__ import annotations

import json
import random
import re
import sys
from pathlib import Path

BIBLIOTECA = Path(__file__).resolve().parent.parent / "assets" / "celular" / "rolagens.json"
LINHA = re.compile(r"\[\s*([\d.]+)\]\s+(EV_\w+)\s+(\w+)\s+(\w+)")
MIN_DESLIZE = 0.08      # fração da altura: abaixo disso é toque, não rolagem
MAX_PONTOS = 16         # pontos guardados por deslize (o replay faz uma chamada por ponto)


def ler_eventos(texto: str, tela: tuple[int, int] = (1080, 2340)) -> list[dict]:
    """Toques de um dedo: [{"t0", "pontos": [(t, x, y)]}] com x, y em pixels da tela."""
    toques, atual, x, y, t = [], None, None, None, 0.0
    for m in LINHA.finditer(texto):
        t, tipo, cod, val = float(m.group(1)), m.group(2), m.group(3), m.group(4)
        if cod == "ABS_MT_TRACKING_ID":
            if val == "ffffffff":
                if atual and atual["pontos"]:
                    toques.append(atual)
                atual = None
            elif atual is None:
                atual = {"t0": t, "pontos": []}
        elif cod == "ABS_MT_POSITION_X":
            x = int(val, 16)
        elif cod == "ABS_MT_POSITION_Y":
            y = int(val, 16)
        elif cod == "SYN_REPORT" and atual is not None and x is not None and y is not None:
            atual["pontos"].append((t, x, y))
    if atual and atual["pontos"]:
        toques.append(atual)
    return toques


def ler_apps(texto: str) -> list[tuple[float, str]]:
    """[(epoch, pacote)] do log 'epoch pacote/atividade'."""
    saida = []
    for linha in texto.splitlines():
        partes = linha.split()
        if len(partes) >= 2 and "/" in partes[1]:
            saida.append((float(partes[0]), partes[1].split("/")[0]))
    return saida


def classificar(toques: list[dict], tela: tuple[int, int]) -> list[dict]:
    w, h = tela
    saida = []
    for tq in toques:
        p = tq["pontos"]
        (t0, x0, y0), (t1, x1, y1) = p[0], p[-1]
        dy, dx, dur = (y1 - y0) / h, (x1 - x0) / w, t1 - t0
        tipo = "toque"
        if abs(dy) >= MIN_DESLIZE and abs(dy) >= abs(dx):
            tipo = "rolar_cima" if dy < 0 else "rolar_baixo"
        elif abs(dx) >= MIN_DESLIZE:
            tipo = "lateral"
        saida.append({**tq, "tipo": tipo, "dur": dur, "dy": dy, "dx": dx})
    return saida


def _reduzir(pontos: list[tuple[float, int, int]], n: int = MAX_PONTOS) -> list[tuple[float, int, int]]:
    if len(pontos) <= n:
        return pontos
    idx = sorted({round(i * (len(pontos) - 1) / (n - 1)) for i in range(n)})
    return [pontos[i] for i in idx]


def biblioteca(gestos: list[dict], apps: list[tuple[float, str]], tela: tuple[int, int], relogio: float | None) -> dict:
    """Monta a biblioteca. `relogio`: epoch − tempo do getevent (para casar com o log de apps)."""
    w, h = tela

    def app_em(t: float) -> str:
        if relogio is None or not apps:
            return "?"
        ep = t + relogio
        antes = [a for e, a in apps if e <= ep]
        return antes[-1] if antes else apps[0][1]

    rolagens = [g for g in gestos if g["tipo"] == "rolar_cima"]
    lib = {"tela": list(tela), "gestos": [], "voltas": [], "pausas": {}}
    for g in gestos:
        if g["tipo"] not in ("rolar_cima", "rolar_baixo"):
            continue
        t0 = g["pontos"][0][0]
        lib["gestos" if g["tipo"] == "rolar_cima" else "voltas"].append({
            "app": app_em(t0), "dur": round(g["dur"], 3),
            "pontos": [[round(t - t0, 3), round(x / w, 4), round(y / h, 4)] for t, x, y in _reduzir(g["pontos"])],
        })
    # pausa = do fim de um deslize ao começo do próximo, no mesmo app (só entre rolagens seguidas)
    for a, b in zip(rolagens, rolagens[1:]):
        pausa = b["pontos"][0][0] - a["pontos"][-1][0]
        app = app_em(b["pontos"][0][0])
        if 0.2 <= pausa <= 120 and app == app_em(a["pontos"][-1][0]):
            lib["pausas"].setdefault(app, []).append(round(pausa, 2))
    return lib


def carregar() -> dict | None:
    try:
        lib = json.loads(BIBLIOTECA.read_text(encoding="utf-8"))
        return lib if lib.get("gestos") else None
    except (OSError, ValueError):
        return None


def sortear(lib: dict, app: str | None, chave: str = "gestos") -> tuple[list[list[float]], float]:
    """(trajeto de um deslize gravado, pausa antes dele), preferindo os gravados no mesmo app.
    chave "voltas": um dos deslizes para baixo (voltar um post), que o usuário dá de vez em quando."""
    lista = lib.get(chave) or lib["gestos"]
    do_app = [g for g in lista if g["app"] == app] or lista
    g = random.choice(do_app)
    pausas = lib["pausas"].get(app) or [p for ps in lib["pausas"].values() for p in ps] or [4.0]
    return g["pontos"], random.choice(pausas)


def amostrar(pontos: list[list[float]], n: int) -> list[tuple[float, float]]:
    """n posições (fx, fy) em instantes igualmente espaçados do trajeto: o replay dá o mesmo tempo
    a cada trecho, então amostrar no tempo (e não por índice) mantém a aceleração do dedo."""
    t_fim = pontos[-1][0] or 1e-3
    saida, j = [], 0
    for i in range(n):
        t = t_fim * i / (n - 1)
        while j < len(pontos) - 2 and pontos[j + 1][0] < t:
            j += 1
        (ta, xa, ya), (tb, xb, yb) = pontos[j], pontos[min(j + 1, len(pontos) - 1)]
        a = 0.0 if tb <= ta else min(1.0, max(0.0, (t - ta) / (tb - ta)))
        saida.append((xa + (xb - xa) * a, ya + (yb - ya) * a))
    return saida


def main(argv: list[str]) -> int:
    eventos = Path(argv[0]).read_text(errors="replace")
    apps = ler_apps(Path(argv[1]).read_text()) if len(argv) > 1 else []
    tela = (1080, 2340)
    relogio = float(argv[2]) if len(argv) > 2 else None
    gestos = classificar(ler_eventos(eventos, tela), tela)
    tipos: dict[str, int] = {}
    for g in gestos:
        tipos[g["tipo"]] = tipos.get(g["tipo"], 0) + 1
    print("gestos:", tipos)
    rol = [g for g in gestos if g["tipo"] == "rolar_cima"]
    if rol:
        durs = sorted(g["dur"] for g in rol)
        dys = sorted(-g["dy"] for g in rol)
        print(f"rolagens: {len(rol)} · duração {durs[0]:.2f}–{durs[-1]:.2f} s (mediana {durs[len(durs)//2]:.2f}) · "
              f"distância {dys[0]:.2f}–{dys[-1]:.2f} da tela (mediana {dys[len(dys)//2]:.2f})")
    lib = biblioteca(gestos, apps, tela, relogio)
    for app, ps in lib["pausas"].items():
        ps = sorted(ps)
        print(f"pausas em {app}: {len(ps)} · {ps[0]:.1f}–{ps[-1]:.1f} s (mediana {ps[len(ps)//2]:.1f})")
    if "--gravar" in argv:
        BIBLIOTECA.parent.mkdir(parents=True, exist_ok=True)
        BIBLIOTECA.write_text(json.dumps(lib, ensure_ascii=False, indent=1), encoding="utf-8")
        print("biblioteca:", BIBLIOTECA, len(lib["gestos"]), "deslizes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main([a for a in sys.argv[1:]]))
