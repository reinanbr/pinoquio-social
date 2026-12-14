"""Partes comuns aos scripts: login, sessão do navegador e lista de contas seguidas."""
import argparse
import getpass
import glob
import os
import random
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
from typing import Iterator, Optional, Tuple

import instaloader
from instaloader.exceptions import (
    BadCredentialsException,
    LoginException,
    ProfileNotExistsException,
    TwoFactorAuthRequiredException,
)

def _env_do_projeto() -> None:
    """Lê o .env da raiz do Pinóquio Social (contas ficam fora do git)."""
    arq = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".env")
    if not os.path.exists(arq):
        return
    for linha in open(arq, encoding="utf-8"):
        linha = linha.strip()
        if linha and not linha.startswith("#") and "=" in linha:
            nome, _, valor = linha.partition("=")
            valor = valor.split(" #")[0].strip().strip('"').strip("'")
            os.environ.setdefault(nome.strip(), valor)


_env_do_projeto()
# conta do Instagram usada pelo instaloader para ler os perfis (sessão em ~/.config/instaloader)
USUARIO_PADRAO = os.environ.get("CMINME_INSTALOADER_CONTA", "")

NAVEGADORES_CHROMIUM = {  # nome: (pasta de dados, nome no chaveiro do sistema)
    "brave": ("~/.config/BraveSoftware/Brave-Browser", "brave"),
    "chrome": ("~/.config/google-chrome", "chrome"),
    "chromium": ("~/.config/chromium", "chromium"),
}
NAVEGADORES = ["firefox", *NAVEGADORES_CHROMIUM]


# ---------------------------------------------------------------- sessão do navegador

def _copiar_banco(original: str, tmp: str) -> str:
    # O navegador mantém o banco travado enquanto está aberto: lê de uma cópia.
    copia = os.path.join(tmp, "cookies.db")
    shutil.copy2(original, copia)
    for sufixo in ("-wal", "-journal"):
        if os.path.exists(original + sufixo):
            shutil.copy2(original + sufixo, copia + sufixo)
    return copia


def cookies_firefox() -> dict:
    padroes = [
        "~/.mozilla/firefox/*/cookies.sqlite",
        "~/.config/mozilla/firefox/*/cookies.sqlite",
        "~/snap/firefox/common/.mozilla/firefox/*/cookies.sqlite",
    ]
    cookies = {}
    for original in sorted((f for p in padroes for f in glob.glob(os.path.expanduser(p))),
                           key=os.path.getmtime):
        with tempfile.TemporaryDirectory() as tmp:
            con = sqlite3.connect(_copiar_banco(original, tmp))
            try:
                linhas = con.execute(
                    "SELECT name, value FROM moz_cookies WHERE host LIKE '%instagram.com'").fetchall()
            finally:
                con.close()
        if any(nome == "sessionid" for nome, _ in linhas):
            cookies = dict(linhas)  # o perfil usado por último prevalece
    return cookies


def _chave_chromium(prefixo: bytes, app: str) -> bytes:
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

    if prefixo == b"v11":  # chave guardada no chaveiro do sistema (GNOME Keyring/KWallet)
        r = subprocess.run(["secret-tool", "lookup", "application", app],
                           capture_output=True, text=True)
        senha = r.stdout.strip().encode() if r.returncode == 0 else b""
    else:  # v10: senha fixa que o Chromium usa no Linux sem chaveiro
        senha = b"peanuts"
    return PBKDF2HMAC(algorithm=hashes.SHA1(), length=16, salt=b"saltysalt", iterations=1).derive(senha)


def _decifrar_chromium(valor: bytes, versao_banco: int, app: str, chaves: dict) -> str:
    from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

    prefixo = valor[:3]
    if prefixo not in chaves:
        chaves[prefixo] = _chave_chromium(prefixo, app)
    dec = Cipher(algorithms.AES(chaves[prefixo]), modes.CBC(b" " * 16)).decryptor()
    texto = dec.update(valor[3:]) + dec.finalize()
    texto = texto[:-texto[-1]]  # remove o padding PKCS#7
    if versao_banco >= 24:  # versões novas põem um hash de 32 bytes do domínio na frente
        texto = texto[32:]
    return texto.decode()


def cookies_chromium(navegador: str) -> dict:
    pasta, app = NAVEGADORES_CHROMIUM[navegador]
    pasta = os.path.expanduser(pasta)
    bancos = glob.glob(os.path.join(pasta, "*", "Cookies")) + \
        glob.glob(os.path.join(pasta, "*", "Network", "Cookies"))
    cookies = {}
    for original in sorted(bancos, key=os.path.getmtime):
        with tempfile.TemporaryDirectory() as tmp:
            con = sqlite3.connect(_copiar_banco(original, tmp))
            try:
                linha = con.execute("SELECT value FROM meta WHERE key = 'version'").fetchone()
                versao = int(linha[0]) if linha else 0
                linhas = con.execute(
                    "SELECT name, value, encrypted_value FROM cookies "
                    "WHERE host_key LIKE '%instagram.com'").fetchall()
            finally:
                con.close()
        chaves = {}
        atuais = {}
        for nome, valor, cifrado in linhas:
            try:
                atuais[nome] = valor or _decifrar_chromium(cifrado, versao, app, chaves)
            except (ValueError, UnicodeDecodeError, IndexError):
                pass  # cookie que não deu para decifrar: ignora
        if "sessionid" in atuais:
            cookies = atuais  # o perfil usado por último prevalece
    return cookies


def importar_sessao_navegador(L: instaloader.Instaloader, usuario: str, navegador: str) -> str:
    cookies = cookies_firefox() if navegador == "firefox" else cookies_chromium(navegador)
    if "sessionid" not in cookies:
        sys.exit(f"O {navegador} não tem uma sessão do Instagram. "
                 f"Entre em instagram.com pelo {navegador} e rode de novo.")
    L.context._session.cookies.update(cookies)
    logado = L.test_login()
    if not logado:
        sys.exit(f"A sessão do Instagram no {navegador} expirou. "
                 f"Entre de novo em instagram.com pelo {navegador} e rode de novo.")
    if logado != usuario:
        sys.exit(f"O {navegador} está logado como '{logado}', não como '{usuario}'. "
                 f"Entre com a conta {usuario} no {navegador} ou use --usuario {logado}.")
    L.context.username = logado
    L.save_session_to_file()
    print(f"Sessão de {logado} importada do {navegador} e salva.")
    return logado


# ---------------------------------------------------------------- login

def autenticar(L: instaloader.Instaloader, usuario: str, navegador: Optional[str]) -> str:
    if navegador:
        return importar_sessao_navegador(L, usuario, navegador)

    try:
        L.load_session_from_file(usuario)
        if L.test_login() == usuario:
            print(f"Sessão salva de {usuario} carregada.")
            return usuario
        print("A sessão salva expirou, fazendo login de novo.")
    except FileNotFoundError:
        pass

    senha = os.environ.get("IG_PASSWORD") or getpass.getpass(f"Senha do Instagram ({usuario}): ")
    try:
        L.login(usuario, senha)
    except TwoFactorAuthRequiredException:
        while True:
            codigo = input("Código de verificação em 2 etapas: ").strip()
            try:
                L.two_factor_login(codigo)
                break
            except BadCredentialsException:
                print("Código inválido, tente de novo.")
    except BadCredentialsException:
        sys.exit("Usuário ou senha incorretos.")
    except LoginException as e:
        msg = str(e)
        if "Checkpoint required" in msg:
            caminho = re.search(r"(/auth_platform/\S+|/challenge/\S+)", msg)
            link = f"https://www.instagram.com{caminho.group(1)}" if caminho else "https://www.instagram.com"
            sys.exit("A senha foi aceita, mas o Instagram pediu verificação (checkpoint).\n"
                     "1. Abra o app do Instagram e toque em 'Fui eu' no aviso de login; ou abra este link\n"
                     f"   no navegador logado na conta e siga as instruções:\n   {link}\n"
                     "2. Rode o script de novo.\n"
                     "Ou entre em instagram.com por um navegador e rode com --navegador brave "
                     "(ou firefox, chrome, chromium).")
        sys.exit(f"O Instagram recusou o login: {msg}")
    L.save_session_to_file()
    print(f"Login feito como {usuario}; sessão salva.")
    return usuario


# ---------------------------------------------------------------- contas

def contas_seguidas(L: instaloader.Instaloader) -> Iterator[instaloader.Profile]:
    """Contas que a conta logada segue, pela API do app de celular (i.instagram.com).

    O Profile.get_followees() do instaloader 4.16 usa uma consulta GraphQL antiga que o
    Instagram desativou (responde HTML em vez de JSON), e o mesmo endereço no site
    (www.instagram.com/api/v1/...) responde 429 para clientes que não são o navegador."""
    max_id = None
    vistos = set()  # a paginação às vezes repete uma conta
    while True:
        params = {"count": 50}
        if max_id:
            params["max_id"] = max_id
        dados = L.context.get_iphone_json(f"api/v1/friendships/{L.context.user_id}/following/", params)
        for u in dados.get("users", []):
            if u["pk"] in vistos:
                continue
            vistos.add(u["pk"])
            yield instaloader.Profile(L.context, {"username": u["username"], "id": str(u["pk"])})
        max_id = dados.get("next_max_id")
        if not max_id:
            return


def _contas_por_nome(L: instaloader.Instaloader, nomes: list) -> Iterator[instaloader.Profile]:
    for nome in nomes:
        try:
            yield instaloader.Profile.from_username(L.context, nome)
        except ProfileNotExistsException:
            print(f"@{nome}: conta não encontrada, pulando")


# ---------------------------------------------------------------- linha de comando

def argumentos_comuns(ap: argparse.ArgumentParser, pausa_padrao: float) -> None:
    ap.add_argument("--usuario", default=USUARIO_PADRAO, help=f"sua conta (padrão: {USUARIO_PADRAO})")
    ap.add_argument("--navegador", choices=NAVEGADORES,
                    help="usa a sessão do Instagram já logada nesse navegador, em vez da senha")
    ap.add_argument("--contas",
                    help="só essas contas, separadas por vírgula (ex.: --contas fulano,ciclano), "
                         "em vez de todas que você segue; bom para testar")
    ap.add_argument("--pausa", type=float, default=pausa_padrao,
                    help=f"pausa média em segundos entre contas, para evitar bloqueio (padrão: {pausa_padrao:g})")


def preparar(args: argparse.Namespace, **opcoes_loader) -> Tuple[instaloader.Instaloader, str,
                                                                 Iterator[instaloader.Profile], int]:
    """Faz login e devolve (loader, sua conta, contas a processar, quantidade de contas)."""
    L = instaloader.Instaloader(**opcoes_loader)
    usuario = autenticar(L, args.usuario, args.navegador)
    if args.contas:
        nomes = [c.strip().lstrip("@") for c in args.contas.split(",") if c.strip()]
        return L, usuario, _contas_por_nome(L, nomes), len(nomes)
    eu = instaloader.Profile.from_username(L.context, usuario)
    return L, usuario, contas_seguidas(L), eu.followees


def pausar(media: float) -> None:
    time.sleep(random.uniform(media * 0.6, media * 1.4))
