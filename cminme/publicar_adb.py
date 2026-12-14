#!/usr/bin/env python3
"""
Publica os vídeos da fila (publicar/fila.json) no TikTok, Kwai, YouTube Shorts e Instagram,
mexendo nos apps de um celular Android conectado por ADB, como uma pessoa faria.

Para cada item da fila:
  1. copia o vídeo para o celular (pasta Movies/cminme) e avisa a galeria;
  2. abre o vídeo no app pelo "Compartilhar" do Android;
  3. segue os passos do app (apps_adb.py): avançar, escrever a legenda, publicar;
  4. anota o resultado em publicar/publicacoes.json e na fila.

Comece pelo diagnóstico e por um ensaio (faz tudo, menos tocar no botão de publicar):
    .venv/bin/python publicar_adb.py --diagnostico
    .venv/bin/python publicar_adb.py --ensaio --redes tiktok

Uso: veja o README.md ou rode com --help.
"""
import argparse
import random
import re
import sys
import time
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path

import apps_adb
from organizar_publicacao import RAIZ, agora, gravar_json, ler_json, ler_lista

REDES = list(apps_adb.APPS)
SAIDA = RAIZ / "publicar"
FILA = SAIDA / "fila.json"
ESTADO = SAIDA / "publicacoes.json"
CAPTURAS = SAIDA / ".adb"
PASTA_NO_CELULAR = "/storage/emulated/0/Movies/cminme"
MAX_TENTATIVAS = 3
JA_FOI = ("publicado", "verificar")  # não publica de novo
# Elementos destes apps nunca são alvo (teclado, barra de status).
IGNORAR_PACOTES = re.compile(r"inputmethod|keyboard|honeyboard|com\.android\.systemui", re.I)


class Falha(Exception):
    """Um passo não deu certo (nada foi publicado)."""


def log(msg: str) -> None:
    print(f"{datetime.now():%H:%M:%S} {msg}", flush=True)


# ------------------------------------------------------------------ celular

def conectar(serial: str | None):
    import adbutils
    import uiautomator2 as u2
    try:
        aparelhos = adbutils.adb.list()
    except Exception as e:
        sys.exit(f"Não deu para iniciar o adb: {e}")
    if serial:
        aparelhos = [a for a in aparelhos if a.serial == serial]
    if not aparelhos:
        sys.exit("Nenhum celular encontrado. No celular: ative as Opções do desenvolvedor e a "
                 "Depuração USB, conecte o cabo e aceite o aviso 'Permitir depuração USB?'.")
    prontos = [a for a in aparelhos if a.state == "device"]
    if not prontos:
        estados = ", ".join(f"{a.serial} ({a.state})" for a in aparelhos)
        sys.exit(f"Celular encontrado, mas não liberado: {estados}. Se aparecer 'unauthorized', "
                 "desbloqueie o celular e aceite o aviso 'Permitir depuração USB?'.")
    if len(prontos) > 1:
        sys.exit("Mais de um celular conectado: escolha um com --serial "
                 f"({', '.join(a.serial for a in prontos)}).")
    try:
        return Celular(u2.connect(prontos[0].serial))
    except Exception as e:
        sys.exit(f"Não deu para controlar o celular ({e}).")


class Celular:
    def __init__(self, d):
        self.d = d

    def shell(self, cmd) -> str:
        return self.d.shell(cmd, timeout=60).output

    # ---------------------------------------------------------- tela

    def nos(self) -> list:
        """Elementos visíveis da tela (menos teclado e barra de status)."""
        raiz = ET.fromstring(self.d.dump_hierarchy())
        lista = []
        for n in raiz.iter("node"):
            numeros = [int(x) for x in re.findall(r"-?\d+", n.get("bounds", ""))]
            if len(numeros) != 4 or IGNORAR_PACOTES.search(n.get("package", "")):
                continue
            x1, y1, x2, y2 = numeros
            if x2 <= x1 or y2 <= y1:
                continue
            lista.append({
                "texto": n.get("text", ""), "desc": n.get("content-desc", ""),
                "id": n.get("resource-id", ""), "classe": n.get("class", ""),
                "pacote": n.get("package", ""), "habilitado": n.get("enabled") == "true",
                "clicavel": n.get("clickable") == "true", "centro": ((x1 + x2) // 2, (y1 + y2) // 2),
            })
        return lista

    def esperar(self, seletores: list, espera: float, popups: list):
        """Espera um elemento que case com algum seletor e esteja habilitado. Enquanto ele
        não aparece, fecha avisos (popups). Devolve o elemento, um elemento desabilitado
        (se só achou assim) ou None."""
        fim = time.monotonic() + espera
        while True:
            nos = self.nos()
            no = achar(nos, seletores)
            if no and no["habilitado"]:
                return no
            if time.monotonic() > fim:
                return no
            aviso = None if no else achar(nos, popups)
            if aviso and aviso["habilitado"]:
                log(f"    fechando aviso: '{aviso['texto'] or aviso['desc']}'")
                self.tocar(aviso)
                time.sleep(1.2)
            else:
                time.sleep(0.8)

    def sumiu(self, seletores: list, espera: float) -> bool:
        fim = time.monotonic() + espera
        while time.monotonic() < fim:
            if not achar(self.nos(), seletores):
                return True
            time.sleep(1)
        return False

    def tocar(self, no: dict) -> None:
        self.d.click(*no["centro"])

    def escrever(self, no: dict, texto: str, conferir: str) -> None:
        self.tocar(no)
        time.sleep(1.0)
        campo = self.d(focused=True)
        if not campo.exists:
            campo = self.d(resourceId=no["id"]) if no["id"] else self.d(className=no["classe"])
        campo.set_text(texto)  # pela acessibilidade: aceita emoji e quebras de linha
        time.sleep(0.8)
        if self.teclado_aberto():
            self.d.press("back")  # com o teclado aberto, "voltar" só fecha o teclado
            time.sleep(0.8)
        if not any(conferir.lower() in n["texto"].lower() for n in self.nos()):
            raise Falha("o texto não entrou no campo")

    def teclado_aberto(self) -> bool:
        return bool(re.search(r"(mInputShown|InputViewShown)=true", self.shell(["dumpsys", "input_method"])))

    def captura(self, nome: str) -> Path:
        pasta = CAPTURAS / datetime.now().strftime("%Y-%m-%d")
        pasta.mkdir(parents=True, exist_ok=True)
        base = pasta / f"{datetime.now():%H-%M-%S}_{re.sub(r'[^A-Za-z0-9._-]+', '_', nome)}"
        try:
            self.d.screenshot(str(base.with_suffix(".png")))
            base.with_suffix(".xml").write_text(self.d.dump_hierarchy(), encoding="utf-8")
        except Exception as e:
            log(f"    (não deu para salvar a captura da tela: {e})")
        return base

    # ---------------------------------------------------------- aparelho e apps

    def bloqueado(self) -> bool:
        saida = self.shell(["dumpsys", "window"])
        return bool(re.search(r"(mDreamingLockscreen|mShowingLockscreen|isKeyguardShowing|"
                              r"mKeyguardShowing)=true", saida))

    def acordar(self) -> None:
        self.shell(["input", "keyevent", "KEYCODE_WAKEUP"])
        time.sleep(0.8)
        if self.bloqueado():
            self.d.swipe(0.5, 0.85, 0.5, 0.25, 0.2)
            time.sleep(1.5)
        if self.bloqueado():
            sys.exit("O celular está na tela de bloqueio. Desbloqueie e rode de novo (enquanto "
                     "publica, deixe o bloqueio por senha desligado ou a tela sempre ligada).")

    def instalado(self, pacote: str) -> bool:
        return f"package:{pacote}" in self.shell(["pm", "list", "packages", pacote]).split()

    def versao(self, pacote: str) -> str:
        m = re.search(r"versionName=(\S+)", self.shell(["dumpsys", "package", pacote]))
        return m.group(1) if m else "?"

    def telas_de_compartilhar(self, pacote: str) -> list:
        """Telas do app que recebem um vídeo pelo "Compartilhar", como pacote/atividade."""
        saida = self.shell(["cmd", "package", "query-activities", "--brief",
                            "-a", "android.intent.action.SEND", "-t", "video/mp4"])
        telas = re.findall(r"^\s*([\w.]+/[\w.$]+)\s*$", saida, re.M)
        if not telas:  # Android sem --brief
            saida = self.shell(["cmd", "package", "query-activities",
                                "-a", "android.intent.action.SEND", "-t", "video/mp4"])
            telas = [f"{p}/{n}" for n, p in
                     re.findall(r"^\s*name=([\w.$]+)\s*\n\s*packageName=([\w.]+)", saida, re.M)]
        return [t for t in telas if t.split("/")[0] == pacote]

    def tela_de_compartilhar(self, pacote: str, preferencia: dict):
        telas = [t for t in self.telas_de_compartilhar(pacote)
                 if not any(e.lower() in t.lower() for e in preferencia.get("evitar", []))]
        for parte in preferencia.get("preferir", []):
            for t in telas:
                if parte.lower() in t.lower():
                    return t
        return telas[0] if telas else None

    def enviar_video(self, local: Path) -> str:
        """Copia o vídeo para o celular e devolve o endereço dele na galeria (content://)."""
        destino = f"{PASTA_NO_CELULAR}/{local.name}"
        tamanho = self.shell(["stat", "-c", "%s", destino]).strip()
        if tamanho != str(local.stat().st_size):
            self.shell(["mkdir", "-p", PASTA_NO_CELULAR])
            self.d.push(str(local), destino)
            self.shell(["am", "broadcast", "-a", "android.intent.action.MEDIA_SCANNER_SCAN_FILE",
                        "-d", f"file://{destino}"])
        for _ in range(30):
            saida = self.shell(["content", "query", "--uri", "content://media/external/video/media",
                                "--projection", "_id", "--where", f"_data='{destino}'"])
            m = re.search(r"_id=(\d+)", saida)
            if m:
                return f"content://media/external/video/media/{m.group(1)}"
            time.sleep(0.5)
        raise Falha("a galeria do celular não registrou o vídeo copiado")

    def limpar_videos_antigos(self) -> None:
        """Apaga do celular os vídeos copiados há mais de 2 dias."""
        self.shell(["find", PASTA_NO_CELULAR, "-name", "*.mp4", "-mtime", "+1", "-delete"])

    def abrir_no_app(self, pacote: str, tela, uri: str) -> None:
        cmd = ["am", "start", "-a", "android.intent.action.SEND", "-t", "video/mp4",
               "--eu", "android.intent.extra.STREAM", uri, "--grant-read-uri-permission"]
        cmd += ["-n", tela] if tela else ["-p", pacote]
        saida = self.shell(cmd)
        if re.search(r"Error|Exception", saida):
            raise Falha(f"o Android não abriu o app: {saida.strip().splitlines()[-1]}")
        fim = time.monotonic() + 20
        while time.monotonic() < fim:
            try:
                if self.d.app_current().get("package") == pacote:
                    return
            except Exception:
                pass
            time.sleep(0.5)
        raise Falha("o app não abriu (o celular está bloqueado?)")

    def fechar_app(self, pacote: str) -> None:
        self.d.app_stop(pacote)
        time.sleep(0.5)


def achar(nos: list, seletores: list):
    """Primeiro elemento que casa com um dos seletores (na ordem dos seletores),
    preferindo os habilitados."""
    for seletor in seletores:
        achados = [n for n in nos if casa(n, seletor)]
        if achados:
            return next((n for n in achados if n["habilitado"]), achados[0])
    return None


def casa(no: dict, seletor: dict) -> bool:
    for chave, padrao in seletor.items():
        if chave == "texto":
            alvos = (no["texto"], no["desc"])
        elif chave == "id":
            alvos = (no["id"],)
        elif chave == "classe":
            alvos = (no["classe"],)
        else:
            raise ValueError(f"apps_adb.py: seletor com chave desconhecida '{chave}' (use texto, id ou classe)")
        if not any(a and re.search(padrao, a, re.I) for a in alvos):
            return False
    return True


# ------------------------------------------------------------------ publicação de um item

def publicar_item(cel: Celular, item: dict, app: dict, pacote: str, tela, ensaio: bool,
                  espera_envio: float) -> tuple:
    """Devolve (resultado, detalhe); resultado: publicado, verificar, erro ou ensaio_ok."""
    textos = {"legenda": item["legenda"], "titulo": item.get("titulo") or item["legenda"][:100]}
    popups = app.get("popups", []) + apps_adb.POPUPS
    nome = f"{item['plataforma']}_{item['post_id']}"
    passo = "copiar o vídeo para o celular"
    tocou_publicar = False
    try:
        uri = cel.enviar_video(RAIZ / item["video"])
        passo = "abrir o vídeo no app"
        cel.fechar_app(pacote)  # começa do zero, sem tela ou rascunho aberto
        cel.abrir_no_app(pacote, tela, uri)
        for p in app["passos"]:
            passo = p["nome"]
            seletores = p.get("tocar") or p.get("campo") or p.get("publicar")
            no = cel.esperar(seletores, p.get("espera", 20), popups)
            if no is None or not no["habilitado"]:
                if p.get("opcional"):
                    continue
                raise Falha("não apareceu na tela" if no is None else "o botão está desativado")
            log(f"    {passo}")
            if "tocar" in p:
                cel.tocar(no)
                time.sleep(1.5)
            elif "escrever" in p:
                cel.escrever(no, textos[p["escrever"]], conferir=item["conta"])
            elif "publicar" in p:
                if ensaio:
                    captura = cel.captura(f"{nome}_ensaio")
                    return "ensaio_ok", f"pronto para publicar (tela salva em {captura.with_suffix('.png')})"
                tocou_publicar = True
                cel.tocar(no)
                passo = "confirmar a publicação"
                if not cel.sumiu(p["publicar"], 40):
                    raise Falha("o botão de publicar continuou na tela")
                log(f"    enviando (aguardando {espera_envio:g} s no app)")
                time.sleep(espera_envio)
                return "publicado", ""
        raise Falha("apps_adb.py: os passos deste app não têm um passo 'publicar'")
    except Exception as e:
        captura = cel.captura(f"{nome}_erro")
        detalhe = f"{passo}: {e} (tela salva em {captura.with_suffix('.png')})"
        return ("verificar" if tocou_publicar else "erro"), detalhe
    finally:
        try:
            if ensaio or not tocou_publicar:
                cel.fechar_app(pacote)  # descarta o que ficou pela metade
            cel.d.press("home")
        except Exception:
            pass


# ------------------------------------------------------------------ fila e estado

def ler_estado() -> dict:
    return ler_json(ESTADO, {"itens": {}})


def anotar(estado: dict, item: dict, **campos) -> None:
    e = estado["itens"].setdefault(item["id"], {
        "post_id": item["post_id"], "plataforma": item["plataforma"], "conta": item["conta"],
        "tentativas": 0})
    e.update(campos)
    gravar_json(ESTADO, estado)


def sincronizar_fila(estado: dict) -> None:
    """Passa o status de publicacoes.json para a fila (o organizador mantém esses campos)."""
    fila = ler_json(FILA, None)
    if not fila:
        return
    for item in fila["itens"]:
        e = estado["itens"].get(item["id"])
        if not e:
            continue
        item["status"] = e["status"] if e.get("status") in JA_FOI else "pendente"
        item["publicado_em"] = e.get("publicado_em")
        for chave in ("tentativas", "ultimo_erro", "ensaio"):
            if chave in e:
                item[chave] = e[chave]
    fila["resumo"] = {p: sum(1 for i in fila["itens"] if i["plataforma"] == p and i.get("status") == "pendente")
                      for p in REDES}
    gravar_json(FILA, fila)


def publicados_hoje(estado: dict, rede: str) -> int:
    hoje = datetime.now().astimezone().date().isoformat()
    return sum(1 for e in estado["itens"].values()
               if e.get("plataforma") == rede and e.get("status") in JA_FOI
               and (e.get("publicado_em") or "").startswith(hoje))


def proximo(fila: dict, estado: dict, rede: str, autorizadas, so_item: str | None):
    for item in fila["itens"]:
        if item["plataforma"] != rede or (so_item and so_item not in (item["id"], item["post_id"])):
            continue
        e = estado["itens"].get(item["id"], {})
        if e.get("status") in JA_FOI or item.get("status") in JA_FOI:
            continue
        if e.get("tentativas", 0) >= MAX_TENTATIVAS or item.get("atencao"):
            continue
        if autorizadas is not None and item["conta"].lower() not in autorizadas:
            continue
        if not (RAIZ / item["video"]).is_file():
            continue
        return item
    return None


# ------------------------------------------------------------------ modos

def diagnostico(cel: Celular, fila: dict, estado: dict, autorizadas) -> None:
    modelo = cel.shell(["getprop", "ro.product.model"]).strip()
    android = cel.shell(["getprop", "ro.build.version.release"]).strip()
    print(f"Celular: {modelo}, Android {android}")
    print(f"Tela: {'bloqueada' if cel.bloqueado() else 'desbloqueada'}")
    print(f"App em primeiro plano: {cel.d.app_current().get('package')}\n")
    for rede, app in apps_adb.APPS.items():
        pacote = next((p for p in app["pacotes"] if cel.instalado(p)), None)
        if not pacote:
            print(f"{rede}: app não instalado ({' ou '.join(app['pacotes'])})")
            continue
        tela = cel.tela_de_compartilhar(pacote, app["atividade"])
        print(f"{rede}: {pacote} versão {cel.versao(pacote)}")
        print(f"    tela de compartilhar usada: {tela or 'nenhuma encontrada (o Android vai perguntar)'}")
        outras = [t for t in cel.telas_de_compartilhar(pacote) if t != tela]
        if outras:
            print(f"    outras: {', '.join(outras)}")
    print()
    pendentes = {r: 0 for r in REDES}
    for item in fila["itens"]:
        if proximo({"itens": [item]}, estado, item["plataforma"], autorizadas, None):
            pendentes[item["plataforma"]] += 1
    for rede in REDES:
        print(f"{rede}: {pendentes[rede]} para publicar, {publicados_hoje(estado, rede)} publicados hoje")


def inspecionar(cel: Celular) -> None:
    captura = cel.captura("inspecao")
    app = cel.d.app_current()
    print(f"App: {app.get('package')}  tela: {app.get('activity')}\n")
    for n in cel.nos():
        if not (n["texto"] or n["desc"] or n["id"]):
            continue
        marcas = ("C" if n["clicavel"] else "-") + ("" if n["habilitado"] else " (desativado)")
        idc = n["id"].split(":id/")[-1]
        print(f"[{marcas}] {n['classe'].split('.')[-1]:<16} id={idc:<28} texto={n['texto']!r:<30} "
              f"desc={n['desc']!r}  {n['centro']}")
    print(f"\nTela salva em {captura.with_suffix('.png')} (e a estrutura em .xml)")


def intervalo(texto: str) -> tuple:
    m = re.fullmatch(r"(\d+(?:\.\d+)?)(?:-(\d+(?:\.\d+)?))?", texto)
    if not m:
        raise argparse.ArgumentTypeError("use minutos, ex.: 30-60 ou 45")
    a = float(m.group(1))
    b = float(m.group(2) or a)
    return (min(a, b), max(a, b))


def main() -> None:
    ap = argparse.ArgumentParser(description="Publica os vídeos da fila pelos apps de um celular Android (ADB).")
    ap.add_argument("--redes", default=",".join(REDES), help=f"redes, separadas por vírgula (padrão: {','.join(REDES)})")
    ap.add_argument("--quantidade", type=int, default=1,
                    help="rodadas; cada rodada publica até 1 vídeo em cada rede (padrão: 1)")
    ap.add_argument("--por-dia", type=int, default=4, help="máximo de publicações por rede por dia (padrão: 4)")
    ap.add_argument("--intervalo", type=intervalo, default=(30.0, 60.0),
                    help="minutos de espera entre uma rodada e outra, sorteados (padrão: 30-60)")
    ap.add_argument("--espera-envio", type=float, default=60,
                    help="segundos no app depois de publicar, para o envio terminar (padrão: 60)")
    ap.add_argument("--ensaio", action="store_true",
                    help="faz tudo, menos tocar no botão de publicar (e não conta como publicado)")
    ap.add_argument("--item", help="só este item (id da fila ou id do post)")
    ap.add_argument("--diagnostico", action="store_true", help="confere celular, apps e fila, sem mexer em nada")
    ap.add_argument("--inspecionar", action="store_true",
                    help="lista os elementos da tela atual do celular (para ajustar o apps_adb.py)")
    ap.add_argument("--refazer-erros", action="store_true", help="zera as tentativas dos itens que deram erro")
    ap.add_argument("--autorizadas", type=Path, default=RAIZ / "contas_autorizadas.txt",
                    help="só publica contas listadas neste arquivo (padrão: contas_autorizadas.txt)")
    ap.add_argument("--todas-as-contas", action="store_true",
                    help="publica mesmo sem o arquivo de contas autorizadas")
    ap.add_argument("--serial", help="qual celular, se houver mais de um conectado")
    args = ap.parse_args()
    sys.stdout.reconfigure(line_buffering=True)

    redes = [r.strip() for r in args.redes.split(",") if r.strip()]
    desconhecidas = [r for r in redes if r not in apps_adb.APPS]
    if desconhecidas:
        sys.exit(f"Rede desconhecida: {', '.join(desconhecidas)}. Use: {', '.join(REDES)}")

    fila = ler_json(FILA, None)
    if not fila and not args.inspecionar:
        sys.exit(f"{FILA} não existe. Rode antes o organizar_publicacao.py.")
    estado = ler_estado()
    if args.refazer_erros:
        for e in estado["itens"].values():
            if e.get("status") == "erro":
                e["tentativas"] = 0
        gravar_json(ESTADO, estado)
        print("Tentativas dos itens com erro zeradas.")

    autorizadas = ler_lista(args.autorizadas)
    publicar_de_verdade = not (args.ensaio or args.diagnostico or args.inspecionar)
    if autorizadas is None and publicar_de_verdade and not args.todas_as_contas:
        sys.exit(f"'{args.autorizadas.name}' não existe. Para não publicar conteúdo de quem não "
                 "combinou a divulgação, crie o arquivo com as contas autorizadas (uma por linha). "
                 "Para publicar todas as contas da fila assim mesmo, rode com --todas-as-contas.")
    if args.todas_as_contas:
        autorizadas = None

    cel = conectar(args.serial)
    if args.inspecionar:
        return inspecionar(cel)
    if args.diagnostico:
        return diagnostico(cel, fila, estado, autorizadas)

    cel.acordar()
    cel.limpar_videos_antigos()
    sincronizar_fila(estado)
    apps = {}
    for rede in redes:
        app = apps_adb.APPS[rede]
        pacote = next((p for p in app["pacotes"] if cel.instalado(p)), None)
        if not pacote:
            log(f"{rede}: app não instalado no celular; pulando.")
            continue
        apps[rede] = (app, pacote, cel.tela_de_compartilhar(pacote, app["atividade"]))

    rodadas = 1 if args.ensaio else max(1, args.quantidade)
    falhas_seguidas = {r: 0 for r in apps}
    for rodada in range(1, rodadas + 1):
        feitos = 0
        for rede, (app, pacote, tela) in apps.items():
            if falhas_seguidas[rede] >= 2:
                continue  # app com problema: não insiste nesta execução
            if not args.ensaio and publicados_hoje(estado, rede) >= args.por_dia:
                log(f"{rede}: já são {args.por_dia} hoje (--por-dia); pulando.")
                continue
            item = proximo(fila, estado, rede, autorizadas, args.item)
            if not item:
                log(f"{rede}: nada pendente.")
                continue
            if feitos:
                pausa = random.uniform(20, 60)
                log(f"(pausa de {pausa:.0f} s entre um app e outro)")
                time.sleep(pausa)
            log(f"{rede}: {'ensaio de ' if args.ensaio else ''}{item['post_id']}")
            resultado, detalhe = publicar_item(cel, item, app, pacote, tela, args.ensaio, args.espera_envio)
            if resultado == "ensaio_ok":
                anotar(estado, item, ensaio={"em": agora(), "resultado": "ok"})
                log(f"    ensaio ok: {detalhe}")
            elif resultado == "publicado":
                anotar(estado, item, status="publicado", publicado_em=agora(), ultimo_erro=None)
                log("    publicado")
            elif resultado == "verificar":
                anotar(estado, item, status="verificar", publicado_em=agora(), ultimo_erro=detalhe)
                log(f"    VERIFIQUE NO APP se foi publicado (não será tentado de novo): {detalhe}")
            elif args.ensaio:
                anotar(estado, item, ensaio={"em": agora(), "resultado": detalhe})
                log(f"    ensaio falhou: {detalhe}")
            else:
                tentativas = estado["itens"].get(item["id"], {}).get("tentativas", 0) + 1
                anotar(estado, item, status="erro", tentativas=tentativas, ultimo_erro=detalhe)
                log(f"    erro (tentativa {tentativas} de {MAX_TENTATIVAS}): {detalhe}")
            falhas_seguidas[rede] = 0 if resultado in ("publicado", "ensaio_ok") else falhas_seguidas[rede] + 1
            sincronizar_fila(estado)
            feitos += 1
        if rodada < rodadas:
            minutos = random.uniform(*args.intervalo)
            log(f"Próxima rodada em {minutos:.0f} min.")
            time.sleep(minutos * 60)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nInterrompido.")
