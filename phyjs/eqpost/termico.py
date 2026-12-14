"""Temperatura do PC e do celular, com pausas para os dois (pedido do usuário em 13/12/2026: o PC
fica ligado como servidor).

Celular (o mesmo aparelho para todas as marcas; tudo passa por ./eq publicar):
- antes de cada rede, mede a bateria (dumpsys battery) e a "pele" do aparelho (dumpsys
  thermalservice). Quente → apaga a tela e espera esfriar; se não esfriar em ESPERA_MAX, desiste
  sem contar tentativa (o piloto tenta de novo depois);
- descanso: entre uma publicação e a próxima (de qualquer marca), pelo menos DESCANSO com a tela
  apagada; e a tela é apagada no fim de cada publicação.
PC (notebook de 2 núcleos):
- os pilotos só começam um render com a CPU abaixo de pc_iniciar, depois de pc_descanso_min do
  render anterior e, fora da tomada, com bateria ≥ pc_bateria_min_render;
- o vigia (./eq termico vigiar, serviço eqpost-termico) congela os serviços dos pilotos (cgroup
  freezer do systemd) com a CPU em pc_congelar e solta quando ela volta a pc_soltar. Não congela no
  meio de uma publicação (celular ocupado), a não ser que passe de pc_congelar + 4.

Medido em 13/12/2026: bateria do celular a 50,7 °C às 21:12 (quatro republicações seguidas; o
Android marcou superaquecimento e parou de carregar); em repouso ~40 °C, pele 43 °C (verão).
Limites do aparelho (thermalservice): pele 42 = moderado, 45 = severo; bateria 55 = severo.
CPU: TjMax 105 °C.

Configurável em config.yaml → termico: (chaves de PADRAO). Registro em saida/.termico/.
"""
from __future__ import annotations

import csv
import fcntl
import json
import re
import subprocess
import time
from datetime import datetime, timedelta
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
ARQ_ESTADO = RAIZ / ".termico.json"      # um celular e um PC para todas as marcas
PASTA_LOG = RAIZ / "saida" / ".termico"
PAUSA = 75                               # código de saída: pausa térmica/descanso (EX_TEMPFAIL)

PADRAO = {
    "pc_iniciar": 85,              # °C da CPU: acima disso não começa render
    "pc_congelar": 95,             # °C: o vigia congela os pilotos
    "pc_soltar": 80,               # °C: o vigia solta
    "pc_descanso_min": 4,          # min entre o fim de um render e o começo do próximo
    "pc_bateria_min_render": 30,   # % da bateria do notebook fora da tomada para começar render
    "cel_bateria_pausa": 44.0,     # °C da bateria do celular: pausa
    "cel_pele_pausa": 46.0,        # °C da pele (SKIN): pausa
    "cel_bateria_ok": 40.0,        # °C: volta depois de uma pausa
    "cel_pele_ok": 42.5,
    "cel_status_pausa": 3,         # status térmico do Android (3 = severo)
    "descanso_min": 8,             # min de tela apagada entre uma publicação e a próxima
    "espera_max_min": 30,          # min esperando o celular esfriar antes de desistir
}
UNIDADES = ("eqpost-piloto.service", "datapost-piloto.service", "eqpost-marca@*.service", "eqpost.service")
SAUDE = {2: "boa", 3: "superaquecida", 4: "morta", 5: "sobretensão", 6: "falha", 7: "fria"}


def limites(cfg: dict | None) -> dict:
    return {**PADRAO, **((cfg or {}).get("termico") or {})}


def agora() -> datetime:
    return datetime.now().astimezone()


# ------------------------------------------------------------------ estado compartilhado

def ler_estado() -> dict:
    try:
        return json.loads(ARQ_ESTADO.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def gravar(**mudancas) -> None:
    with open(ARQ_ESTADO.with_suffix(".lock"), "w") as t:
        fcntl.flock(t, fcntl.LOCK_EX)
        e = ler_estado()
        e.update(mudancas)
        tmp = ARQ_ESTADO.with_suffix(".tmp")
        tmp.write_text(json.dumps(e, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(ARQ_ESTADO)


def _desde(chave: str) -> datetime | None:
    v = ler_estado().get(chave)
    try:
        return datetime.fromisoformat(v) if v else None
    except ValueError:
        return None


def marcar(o_que: str) -> None:
    """'celular' (fim de uma publicação) ou 'render' (fim de um render)."""
    gravar(**{f"{o_que}_livre_em": agora().isoformat(timespec="seconds")})


def descanso_restante(cfg: dict | None, o_que: str = "celular") -> float:
    """Minutos que ainda faltam do descanso do celular (ou do PC entre renders)."""
    lim = limites(cfg)
    fim = _desde(f"{o_que}_livre_em")
    if not fim:
        return 0.0
    minimo = float(lim["descanso_min" if o_que == "celular" else "pc_descanso_min"])
    return max(0.0, minimo - (agora() - fim).total_seconds() / 60)


# ------------------------------------------------------------------ PC

def _ler(p: Path) -> str | None:
    try:
        return p.read_text().strip()
    except OSError:
        return None


def ler_pc() -> dict:
    cpu = []
    for h in Path("/sys/class/hwmon").glob("hwmon*"):
        if _ler(h / "name") in ("coretemp", "k10temp", "zenpower"):
            cpu += [int(v) / 1000 for t in h.glob("temp*_input") if (v := _ler(t)) and v.lstrip("-").isdigit()]
    if not cpu:
        for z in Path("/sys/class/thermal").glob("thermal_zone*"):
            if _ler(z / "type") in ("x86_pkg_temp", "TCPU", "acpitz") and (v := _ler(z / "temp")):
                cpu.append(int(v) / 1000)
    bat = next(iter(sorted(Path("/sys/class/power_supply").glob("BAT*"))), None)
    ac = [_ler(p / "online") for p in Path("/sys/class/power_supply").glob("*")
          if _ler(p / "type") == "Mains"]
    carga = _ler(bat / "capacity") if bat else None
    return {
        "cpu": max(cpu) if cpu else None,
        "bateria": int(carga) if carga and carga.isdigit() else None,
        "tomada": ("1" in ac) if ac else None,
        "carga_estado": _ler(bat / "status") if bat else None,
        "carga_media": float((_ler(Path("/proc/loadavg")) or "0").split()[0]),
    }


def pode_renderizar(cfg: dict | None) -> tuple[bool, str]:
    lim, pc = limites(cfg), ler_pc()
    if ler_estado().get("congelados"):
        return False, f"os pilotos estão congelados pelo vigia (CPU {pc['cpu']:.0f} °C)"
    if pc["cpu"] is not None and pc["cpu"] >= lim["pc_iniciar"]:
        return False, f"CPU a {pc['cpu']:.0f} °C (limite para começar render: {lim['pc_iniciar']} °C)"
    if pc["tomada"] is False and pc["bateria"] is not None and pc["bateria"] < lim["pc_bateria_min_render"]:
        return False, f"notebook fora da tomada com {pc['bateria']} % de bateria"
    falta = descanso_restante(cfg, "render")
    if falta > 0:
        return False, f"descanso do PC entre renders: faltam {falta:.0f} min"
    return True, ""


# ------------------------------------------------------------------ celular

def ler_celular(shell) -> dict:
    """shell(lista_de_args) -> str (Celular.shell ou adbutils)."""
    b = shell(["dumpsys", "battery"])
    t = shell(["dumpsys", "thermalservice"])

    def num(rx, s, div=1.0):
        m = re.search(rx, s)
        return float(m.group(1)) / div if m else None

    atuais = t.split("Current temperatures from HAL:", 1)[-1].split("Current cooling devices", 1)[0]
    sensores = {m.group(2): float(m.group(1)) for m in
                re.finditer(r"mValue=([\d.]+), mType=\d+, mName=(\w+)", atuais)}
    saude = num(r"\n\s*health: (\d+)", b)
    return {
        "bateria": num(r"\n\s*temperature: (\d+)", b, 10.0),
        "pele": sensores.get("SKIN"),
        "processador": sensores.get("AP"),
        "status": int(s) if (s := num(r"Thermal Status: (\d+)", t)) is not None else None,
        "saude": int(saude) if saude is not None else None,
        "nivel": int(n) if (n := num(r"\n\s*level: (\d+)", b)) is not None else None,
        "carregando": bool(re.search(r"\n\s*(AC|USB|Wireless) powered: true", b)),
    }


def _fmt_cel(m: dict) -> str:
    partes = [f"bateria {m['bateria']:.1f} °C" if m.get("bateria") is not None else "bateria ?"]
    if m.get("pele") is not None:
        partes.append(f"pele {m['pele']:.1f} °C")
    if m.get("status"):
        partes.append(f"status térmico {m['status']}")
    if m.get("saude") not in (None, 2):
        partes.append(f"saúde {SAUDE.get(m['saude'], m['saude'])}")
    return ", ".join(partes)


def celular_quente(m: dict, lim: dict, esfriando: bool = False) -> str:
    """Motivo da pausa ('' = pode usar). esfriando: exige os limites de volta (histerese)."""
    bat = lim["cel_bateria_ok" if esfriando else "cel_bateria_pausa"]
    pele = lim["cel_pele_ok" if esfriando else "cel_pele_pausa"]
    if m.get("saude") == 3:
        return "o Android marcou a bateria como superaquecida"
    if (m.get("status") or 0) >= lim["cel_status_pausa"]:
        return f"status térmico {m['status']} (severo)"
    if m.get("bateria") is not None and m["bateria"] > bat:
        return f"bateria a {m['bateria']:.1f} °C (limite {bat:g})"
    if m.get("pele") is not None and m["pele"] > pele:
        return f"pele a {m['pele']:.1f} °C (limite {pele:g})"
    return ""


def apagar_tela(shell) -> None:
    try:
        shell(["input", "keyevent", "KEYCODE_SLEEP"])
    except Exception:
        pass


def esperar_celular(shell, cfg: dict | None, log, descanso: bool = True) -> bool:
    """Antes de usar o celular: cumpre o descanso e espera esfriar, com a tela apagada.
    False = continuou quente depois de espera_max_min (não publicar agora)."""
    lim = limites(cfg)
    falta = descanso_restante(cfg) if descanso else 0.0
    if falta > 0:
        log(f"(celular descansando: {falta:.0f} min com a tela apagada)")
        apagar_tela(shell)
        time.sleep(falta * 60)
    m = ler_celular(shell)
    motivo = celular_quente(m, lim)
    if not motivo:
        return True
    log(f"(celular quente: {motivo}; tela apagada até esfriar, no máximo {lim['espera_max_min']} min)")
    apagar_tela(shell)
    fim = time.monotonic() + 60 * float(lim["espera_max_min"])
    while time.monotonic() < fim:
        time.sleep(60)
        m = ler_celular(shell)
        if not celular_quente(m, lim, esfriando=True):
            log(f"(celular esfriou: {_fmt_cel(m)})")
            return True
    if not celular_quente(m, lim):
        log(f"(celular abaixo do limite de pausa depois da espera: {_fmt_cel(m)})")
        return True
    log(f"✖ celular continua quente ({_fmt_cel(m)}); fica para a próxima rodada do piloto")
    return False


# ------------------------------------------------------------------ vigia (serviço)

def _systemctl(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["systemctl", "--user", *args], capture_output=True, text=True)


def unidades_ativas() -> list[str]:
    r = _systemctl("list-units", "--state=active,activating", "--plain", "--no-legend", *UNIDADES)
    return [ln.split()[0] for ln in r.stdout.splitlines() if ln.strip()]


def celular_ocupado() -> bool:
    from eqpost.publicar import ARQ_TRAVA
    with open(ARQ_TRAVA, "a") as f:
        try:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return True
        fcntl.flock(f, fcntl.LOCK_UN)
    return False


def _registrar(linha: dict) -> None:
    PASTA_LOG.mkdir(parents=True, exist_ok=True)
    arq = PASTA_LOG / f"{datetime.now():%Y-%m-%d}.csv"
    novo = not arq.exists()
    with open(arq, "a", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(linha))
        if novo:
            w.writeheader()
        w.writerow(linha)


def _log(msg: str) -> None:
    print(f"{datetime.now():%Y-%m-%d %H:%M:%S} {msg}", flush=True)


def _soltar(motivo: str) -> None:
    for u in ler_estado().get("congelados") or []:
        _systemctl("thaw", u)
    _log(f"▶ pilotos soltos ({motivo})")
    gravar(congelados=[], congelado_em=None)


def vigiar(cfg: dict | None) -> int:
    """Laço do serviço eqpost-termico: mede a cada 20 s (celular a cada minuto), registra em
    saida/.termico/AAAA-MM-DD.csv e congela/solta os pilotos conforme a CPU."""
    lim = limites(cfg)
    if ler_estado().get("congelados"):
        _soltar("o vigia reiniciou")
    serial = ((cfg or {}).get("publicacao") or {}).get("serial")
    dev, prox_cel, prox_csv, prox_resumo, cel, aviso_cel = None, 0.0, 0.0, 0.0, {}, ""
    pc_aviso = ""
    _log(f"vigia ligado · CPU: congela em {lim['pc_congelar']} °C, solta em {lim['pc_soltar']} °C · celular: "
         f"pausa com bateria > {lim['cel_bateria_pausa']} °C ou pele > {lim['cel_pele_pausa']} °C")
    while True:
        t0 = time.monotonic()
        pc = ler_pc()
        cpu = pc["cpu"] or 0
        st = ler_estado()
        congelados = st.get("congelados") or []
        if not congelados and cpu >= lim["pc_congelar"] and (not celular_ocupado() or cpu >= lim["pc_congelar"] + 4):
            us = unidades_ativas()
            feitos = [u for u in us if _systemctl("freeze", u).returncode == 0]
            if feitos:
                gravar(congelados=feitos, congelado_em=agora().isoformat(timespec="seconds"))
                _log(f"❄ CPU a {cpu:.0f} °C: pilotos congelados ({', '.join(feitos)}) até {lim['pc_soltar']} °C")
        elif congelados:
            desde = _desde("congelado_em") or agora()
            minutos = (agora() - desde).total_seconds() / 60
            if cpu <= lim["pc_soltar"]:
                _soltar(f"CPU a {cpu:.0f} °C depois de {minutos:.0f} min")
            elif minutos >= 20 and cpu < lim["pc_congelar"] - 5:
                _soltar(f"20 min congelados; CPU a {cpu:.0f} °C, abaixo do limite")
        aviso = ""
        if pc["tomada"] is False and pc["bateria"] is not None and pc["bateria"] <= 25:
            degrau = next(d for d in (5, 10, 15, 20, 25) if pc["bateria"] <= d)   # avisa a cada degrau
            aviso = f"notebook fora da tomada com {degrau} % de bateria ou menos ({pc['bateria']} %)"
        if aviso.split(" (")[0] != pc_aviso.split(" (")[0]:
            _log(f"⚠ {aviso}" if aviso else "notebook de volta à tomada / bateria ok")
            pc_aviso = aviso
        if t0 >= prox_cel:
            prox_cel = t0 + 60
            try:
                if dev is None:
                    import adbutils
                    dev = adbutils.adb.device(serial) if serial else adbutils.adb.device_list()[0]
                cel = ler_celular(lambda a: dev.shell(a))
                motivo = celular_quente(cel, lim)
                if motivo != aviso_cel:
                    _log(f"🌡 celular quente: {motivo} ({_fmt_cel(cel)})" if motivo
                         else f"celular ok de novo ({_fmt_cel(cel)})")
                    aviso_cel = motivo
                if motivo and not celular_ocupado():   # parado e quente: tela apagada ajuda a esfriar
                    apagar_tela(lambda a: dev.shell(a))
            except Exception as e:  # sem celular no cabo, adb reiniciando...
                dev, cel = None, {}
                if aviso_cel != "sem celular":
                    _log(f"celular não lido ({type(e).__name__}: {str(e)[:80]})")
                    aviso_cel = "sem celular"
        if t0 >= prox_csv:
            prox_csv = t0 + 60
            _registrar({"hora": f"{datetime.now():%H:%M:%S}", "cpu": pc["cpu"], "carga": pc["carga_media"],
                        "pc_bateria": pc["bateria"], "tomada": pc["tomada"],
                        "cel_bateria": cel.get("bateria"), "cel_pele": cel.get("pele"),
                        "cel_processador": cel.get("processador"), "cel_status": cel.get("status"),
                        "cel_nivel": cel.get("nivel"), "congelados": len(ler_estado().get("congelados") or [])})
        if t0 >= prox_resumo:
            prox_resumo = t0 + 1800
            _log(f"CPU {cpu:.0f} °C · notebook {pc['bateria']} % {'na tomada' if pc['tomada'] else 'na bateria'}"
                 + (f" · celular: {_fmt_cel(cel)}, {cel.get('nivel')} %" if cel else ""))
        time.sleep(20)


def status(cfg: dict | None) -> int:
    lim, pc, st = limites(cfg), ler_pc(), ler_estado()
    print(f"PC: CPU {pc['cpu']:.0f} °C · carga {pc['carga_media']:.1f} · bateria {pc['bateria']} % "
          f"({'na tomada' if pc['tomada'] else 'FORA DA TOMADA'}, {pc['carga_estado']})")
    ok, motivo = pode_renderizar(cfg)
    print(f"    render: {'liberado' if ok else 'em pausa: ' + motivo}")
    if st.get("congelados"):
        print(f"    congelados pelo vigia desde {st.get('congelado_em')}: {', '.join(st['congelados'])}")
    try:
        import adbutils
        serial = ((cfg or {}).get("publicacao") or {}).get("serial")
        dev = adbutils.adb.device(serial) if serial else adbutils.adb.device_list()[0]
        m = ler_celular(lambda a: dev.shell(a))
        motivo = celular_quente(m, lim)
        print(f"celular: {_fmt_cel(m)} · carga {m['nivel']} % {'(carregando)' if m['carregando'] else ''}")
        print(f"    publicar: {'em pausa: ' + motivo if motivo else 'liberado'}"
              + (f" · descanso: faltam {f:.0f} min" if (f := descanso_restante(cfg)) > 0 else ""))
    except Exception as e:
        print(f"celular: não lido ({e})")
    return 0


def pode(cfg: dict | None) -> int:
    """Para o piloto do gpcvsf: 0 = pode renderizar/publicar agora; PAUSA = esperar (motivo no stdout)."""
    ok, motivo = pode_renderizar(cfg)
    if not ok:
        print(f"pausa do PC: {motivo}")
        return PAUSA
    falta = descanso_restante(cfg)
    if falta > 0:
        print(f"celular descansando: faltam {falta:.0f} min")
        return PAUSA
    return 0
