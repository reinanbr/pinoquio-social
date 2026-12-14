"""Liga e desliga a VPN do celular pelo app eEagle VPN (com.eeaglevpn.vpn) — `./eq vpn`.

Caminho gravado com o usuário em 14/12/2026 (ele abriu o app e conectou):
  tela inicial: botão redondo `btnConnectAnimation`, texto `tvConnect` ("Tap to Connect" quando
  desligada), servidor em `txtCountryName` (ex.: "United States - Seattle"); tocar no botão →
  "Securing your connection… Please wait" → tela "Connect & Secure" (IP e local do servidor) com
  o botão `btnContinue` → volta à tela inicial, com a notificação "VPN Connected".
O primeiro uso do app pede a permissão de VPN do Android (com.android.vpndialogs): "OK".

Atenção: o "Transports: VPN" do Android pode continuar aparecendo com o app desconectado (na
gravação, o app mostrava "Tap to Connect" e a internet saía pelo Brasil, sem túnel). Por isso o
estado vem da tela do próprio app e a confirmação final é o país de saída.
"""
from __future__ import annotations

import re
import time

from eqpost.celular import Celular, Falha, log, pausa

PACOTE = "com.eeaglevpn.vpn"
BOTAO = {"id": r"btnConnectAnimation$"}
TEXTO = r"tvConnect$"
SERVIDOR = r"txtCountryName$"
CONTINUAR = {"id": r"btnContinue$"}
DESLIGADA = re.compile(r"tap to connect|toque para conectar", re.I)
# confirmação de desconectar (não gravada; textos comuns em apps de VPN)
CONFIRMAR_SAIR = re.compile(r"^(disconnect|yes|ok|sim|desconectar|confirmar)$", re.I)
PERMITIR = re.compile(r"^(ok|permitir|allow)$", re.I)


def _no(nos: list, padrao: str) -> dict | None:
    return next((n for n in nos if re.search(padrao, n["id"])), None)


def estado(cel: Celular, abrir: bool = True) -> dict:
    """{'ligada': bool | None, 'texto': ..., 'servidor': ...} lido da tela do app."""
    if abrir:
        cel.abrir_app(PACOTE)
    fim = time.monotonic() + 25
    while time.monotonic() < fim:
        nos = cel.nos()
        txt = _no(nos, TEXTO)
        if txt and txt["texto"]:
            srv = _no(nos, SERVIDOR)
            return {"ligada": not DESLIGADA.search(txt["texto"]), "texto": txt["texto"],
                    "servidor": srv["texto"] if srv else ""}
        cont = cel.achar([CONTINUAR], nos)
        if cont:  # tela "Connect & Secure" de uma conexão recente
            cel.tocar(cont)
        time.sleep(1.5)
    return {"ligada": None, "texto": "", "servidor": ""}


def _passos_ate(cel: Celular, quer_ligada: bool, espera: float) -> dict:
    fim = time.monotonic() + espera
    est = {"ligada": None}
    while time.monotonic() < fim:
        nos = cel.nos()
        perm = next((n for n in nos if n["pacote"] == "com.android.vpndialogs" and PERMITIR.match(n["texto"])), None)
        if perm:
            log("    vpn: permissão do Android (OK)")
            cel.tocar(perm)
            continue
        cont = cel.achar([CONTINUAR], nos)
        if cont:
            cel.tocar(cont)
            pausa(1, 2)
            continue
        if not quer_ligada:
            conf = next((n for n in nos if n["pacote"] == PACOTE and n["clicavel"] and CONFIRMAR_SAIR.match(n["texto"])), None)
            if conf:
                cel.tocar(conf)
                continue
        txt = _no(nos, TEXTO)
        if txt and txt["texto"]:
            est = {"ligada": not DESLIGADA.search(txt["texto"]), "texto": txt["texto"]}
            if est["ligada"] == quer_ligada:
                return est
        time.sleep(2)
    return est


def ligar(cel: Celular, espera: float = 60) -> dict:
    """Conecta pelo app (no servidor já escolhido nele). Devolve o país de saída."""
    est = estado(cel)
    if est["ligada"] is None:
        raise Falha("o app da VPN não mostrou o botão de conectar")
    if not est["ligada"]:
        log(f"    vpn: conectando ({est['servidor'] or 'servidor do app'})")
        botao = cel.esperar([BOTAO], 15, [])
        if not botao:
            raise Falha("o botão de conectar da VPN não apareceu")
        cel.tocar(botao)
        est = _passos_ate(cel, True, espera)
        if not est.get("ligada"):
            raise Falha("a VPN não conectou")
    pais = cel.pais_de_saida()
    log(f"    vpn: ligada · saída por {pais['pais']} ({pais['cidade']})" if pais else "    vpn: ligada")
    cel.d.press("home")
    return pais or {}


def desligar(cel: Celular, espera: float = 40) -> dict:
    est = estado(cel)
    if est["ligada"]:
        log("    vpn: desconectando")
        botao = cel.esperar([BOTAO], 15, [])
        if not botao:
            raise Falha("o botão da VPN não apareceu")
        cel.tocar(botao)
        est = _passos_ate(cel, False, espera)
        if est.get("ligada") is not False:
            raise Falha("a VPN não desconectou")
    pais = cel.pais_de_saida()
    log(f"    vpn: desligada · saída por {pais['pais']} ({pais['cidade']})" if pais else "    vpn: desligada")
    cel.d.press("home")
    return pais or {}
