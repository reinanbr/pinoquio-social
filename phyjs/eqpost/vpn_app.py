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

16/12/2026: o app é aberto SEM "force-stop" (o force-stop mata o serviço do túnel WireGuard e o
app volta a "Tap to Connect"), e "ligada" só vale com "Tap to Disconnect" na tela: durante o
"Securing your connection…" a conexão ainda não terminou, e sair do app nessa hora a deixava cair.

19/12/2026: com a tela apagada por muito tempo o túnel cai (o app ainda mostra "Tap to Disconnect")
e a internet sai pelo Brasil; ao abrir o app ele religa sozinho (o cronômetro `txtUpTime` volta a
00:00:0x). Por isso reconectar() confere o país de novo depois de abrir o app, antes de desconectar.
Com a VPN conectada o botão redondo é outro: `btnDisConnectAnimation`.
"""
from __future__ import annotations

import re
import time

from eqpost.celular import Celular, Falha, log, pausa

PACOTE = "com.eeaglevpn.vpn"
BOTAO = {"id": r"btnConnectAnimation$"}
BOTAO_DESLIGAR = {"id": r"btnDisConnectAnimation$"}   # o botão com a VPN conectada (19/12/2026)
TEXTO = r"tvConnect$"
SERVIDOR = r"txtCountryName$"
CONTINUAR = {"id": r"btnContinue$"}
DESLIGADA = re.compile(r"tap to connect|toque para conectar", re.I)
LIGADA = re.compile(r"tap to disconnect|toque para desconectar", re.I)
# confirmação de desconectar (não gravada; textos comuns em apps de VPN)
CONFIRMAR_SAIR = re.compile(r"^(disconnect|yes|ok|sim|desconectar|confirmar)$", re.I)
PERMITIR = re.compile(r"^(ok|permitir|allow)$", re.I)


def _no(nos: list, padrao: str) -> dict | None:
    return next((n for n in nos if re.search(padrao, n["id"])), None)


def _ligada(texto: str) -> bool | None:
    """True com "Tap to Disconnect", False com "Tap to Connect", None no meio do caminho."""
    return True if LIGADA.search(texto) else False if DESLIGADA.search(texto) else None


def estado(cel: Celular, abrir: bool = True) -> dict:
    """{'ligada': bool | None, 'texto': ..., 'servidor': ...} lido da tela do app."""
    if abrir:
        cel.abrir_app(PACOTE, parar=False)   # sem force-stop: ele derruba o túnel
    fim = time.monotonic() + 25
    while time.monotonic() < fim:
        nos = cel.nos()
        txt = _no(nos, TEXTO)
        if txt and txt["texto"] and _ligada(txt["texto"]) is not None:
            srv = _no(nos, SERVIDOR)
            return {"ligada": _ligada(txt["texto"]), "texto": txt["texto"],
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
        if txt and txt["texto"] and _ligada(txt["texto"]) is not None:
            est = {"ligada": _ligada(txt["texto"]), "texto": txt["texto"]}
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
        time.sleep(3)   # o túnel acabou de subir: dá um instante antes de perguntar o país
    pais = cel.pais_de_saida()
    log(f"    vpn: ligada · saída por {pais['pais']} ({pais['cidade']})" if pais else "    vpn: ligada")
    cel.d.press("home")
    return pais or {}


def desligar(cel: Celular, espera: float = 40) -> dict:
    est = estado(cel)
    if est["ligada"]:
        log("    vpn: desconectando")
        botao = cel.esperar([BOTAO_DESLIGAR, BOTAO], 15, [])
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


def reconectar(cel: Celular, pais_local: str | None = None) -> dict:
    """VPN "ligada" para o Android, mas sem túnel (16/12/2026: a internet saía pelo Brasil). Se o app
    mostra desconectada, só conecta. Se mostra conectada, primeiro confere o país de novo: abrir o
    app costuma religar o túnel que caiu com a tela apagada (19/12/2026). Só se a saída continua
    pelo país do celular (`pais_local`) desconecta e conecta de novo. Sempre no servidor já
    escolhido no app (a escolha é do usuário)."""
    est = estado(cel)
    log(f"    vpn: o app mostra '{est['texto'] or '?'}' ({est['servidor'] or 'servidor do app'})")
    if est["ligada"] and pais_local:
        for espera in (2, 4, 6):
            time.sleep(espera)
            pais = cel.pais_de_saida()
            if pais and pais["codigo"].upper() != pais_local.upper():
                log(f"    vpn: o túnel voltou ao abrir o app · saída por {pais['pais']} ({pais['cidade']})")
                cel.d.press("home")
                return pais
    if est["ligada"]:
        desligar(cel)
    return ligar(cel)
