"""Controle de um celular Android por ADB (biblioteca uiautomator2), usado por `./eq publicar`.

Lê a tela pela acessibilidade, toca, escreve, copia vídeos para a galeria, abre apps pelo
"Compartilhar" do Android e confere a VPN (se ela cobre os apps e por qual país a internet sai).

Seletor de elemento (dicionário; todas as chaves precisam casar, maiúsculas tanto faz):
  {"texto": regex}    no texto OU na descrição de acessibilidade do elemento
  {"id": regex}       no resource-id (ex.: r"profile_tab$")
  {"classe": regex}   na classe (ex.: r"EditText$")
  {"area": [x1, y1, x2, y2]}  o centro do elemento está nesse retângulo (frações da tela, 0–1)
"""
from __future__ import annotations

import json
import random
import re
import subprocess
import time
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path

ICONES = Path(__file__).resolve().parent.parent / "assets" / "celular"  # ícones recortados de capturas

# Elementos destes pacotes nunca são alvo (teclado, barra de status/navegação, tela inicial:
# lá um ícone chamado "OK" ou "Fechar" seria confundido com um aviso).
IGNORAR = re.compile(r"inputmethod|keyboard|honeyboard|com\.android\.systemui|launcher", re.I)
# Diálogo de permissão do Android ("Permitir que o app acesse…?").
DIALOGO_PERMISSAO = re.compile(r"permissioncontroller", re.I)
# Só estas permissões são concedidas automaticamente (o vídeo precisa ser lido da galeria).
# Todo o resto — principalmente LOCALIZAÇÃO, que entregaria o país real — é negado.
EDITAVEL = re.compile(r"(EditText|AutoCompleteTextView)$")
# o app ainda processando o vídeo (16/12/2026 09:13: o Instagram ficou mais de 50 s em "Processando…"
# depois do "Avançar" e o passo da legenda desistiu): enquanto isso aparece, a espera continua
PROCESSANDO = re.compile(r"^(Processando|Processing)(…|\.{3})?$", re.I)
PROCESSANDO_MAX_S = 180


def _inicio(s: str) -> str:
    """Só letras e números do começo de um texto, em minúsculas (sem emoji, pontuação e espaços):
    para comparar o começo da legenda com o que ficou no campo."""
    return re.sub(r"[\W_]+", "", (s or "").lower())[:12]
# Notificação flutuante da barra do sistema (heads-up), que cobre o topo do app aberto.
NOTIFICACAO = re.compile(r"expandableNotificationRow$")
# Janelas flutuantes dos apps que ficam por cima do conteúdo e podem roubar o toque. 15/12/2026: à
# tarde o Kwai mostra a bolinha "ganhe moedas" com contador (floating_container, canto esquerdo,
# y≈313–626) por cima do perfil, bem onde ficam o nome e o @ da conta. O toque desvia dela.
FLUTUANTE = re.compile(r"(:id/floating_container|:id/earn_coin_container)$")
PERMISSAO_MIDIA = re.compile(r"foto|v[íi]deo|m[íi]dia|photo|video|media", re.I)
PERMISSAO_PROIBIDA = re.compile(r"local|location|contato|contact|c[âa]mera|camera|microfone|microphone"
                                r"|tire fotos|tirar fotos|grave (v[íi]deos|[áa]udio)|gravar"
                                r"|take pictures|record (video|audio)|dispositivos? (por )?perto|nearby", re.I)


def botao(*palavras: str) -> dict:
    """Seletor de um elemento cujo texto (ou descrição) é exatamente uma das palavras."""
    return {"texto": r"^\s*(" + "|".join(palavras) + r")\s*$"}


PERMITIR_TUDO = [botao("permitir tudo", "permitir todos", "permitir acesso a tudo", "allow all",
                       "permitir acesso a todas as fotos e vídeos", "allow access to all"),
                 botao("permitir", "allow")]
NEGAR = [botao("não permitir", "nao permitir", "don't allow", "dont allow", "deny", "negar")]


class Falha(Exception):
    """Um passo não deu certo."""


class SemCelular(Exception):
    """Não há celular pronto para uso."""


def log(msg: str) -> None:
    print(f"{datetime.now():%H:%M:%S} {msg}", flush=True)


def pausa(minimo: float = 1.2, maximo: float = 2.6) -> None:
    """Espera um tempo sorteado (ritmo de pessoa, não de robô)."""
    time.sleep(random.uniform(minimo, maximo))


def conectar(serial: str | None = None) -> "Celular":
    try:
        import adbutils
        import uiautomator2 as u2
    except ImportError:
        raise SemCelular("falta a biblioteca uiautomator2: rode  .venv/bin/pip install -r requirements.txt")
    try:
        aparelhos = adbutils.adb.list()
    except Exception as e:
        raise SemCelular(f"não deu para iniciar o adb: {e}")
    if serial:
        aparelhos = [a for a in aparelhos if a.serial == serial]
    if not aparelhos:
        raise SemCelular("nenhum celular encontrado. Ative a Depuração USB, conecte o cabo e aceite "
                         "o aviso 'Permitir depuração USB?' no celular.")
    prontos = [a for a in aparelhos if a.state == "device"]
    if not prontos:
        estados = ", ".join(f"{a.serial} ({a.state})" for a in aparelhos)
        raise SemCelular(f"celular encontrado, mas não liberado: {estados}. Desbloqueie o celular e "
                         "aceite 'Permitir depuração USB?' (marque 'Sempre permitir').")
    if len(prontos) > 1:
        raise SemCelular("mais de um celular conectado: defina CELULAR_SERIAL no .env "
                         f"({', '.join(a.serial for a in prontos)})")
    try:
        return Celular(u2.connect(prontos[0].serial))
    except Exception as e:
        raise SemCelular(f"não deu para controlar o celular: {e}")


# ───────────────────────────── seletores ─────────────────────────────

def casa(no: dict, seletor: dict, tela: tuple[int, int]) -> bool:
    for chave, padrao in seletor.items():
        if chave == "area":
            x1, y1, x2, y2 = padrao
            cx, cy = no["centro"]
            if not (x1 * tela[0] <= cx <= x2 * tela[0] and y1 * tela[1] <= cy <= y2 * tela[1]):
                return False
            continue
        if chave == "texto":
            alvos = (no["texto"], no["desc"])
        elif chave == "id":
            alvos = (no["id"],)
        elif chave == "classe":
            alvos = (no["classe"],)
        else:
            raise ValueError(f"seletor com chave desconhecida '{chave}' (use texto, id, classe ou area)")
        if not any(a and re.search(padrao, a, re.I) for a in alvos):
            return False
    return True


def achar(nos: list, seletores: list, tela: tuple[int, int]):
    """Primeiro elemento que casa com um dos seletores (na ordem dos seletores), preferindo
    os habilitados."""
    for seletor in seletores:
        achados = [n for n in nos if casa(n, seletor, tela)]
        if achados:
            return next((n for n in achados if n["habilitado"]), achados[0])
    return None


def _faixas(texto: str) -> list[tuple[int, int]]:
    """'0-99999, 10100-10200' → [(0, 99999), (10100, 10200)]."""
    faixas = []
    for a, b in re.findall(r"(\d+)\s*-\s*(\d+)", texto):
        faixas.append((int(a), int(b)))
    return faixas


# ───────────────────────────── celular ─────────────────────────────

def achar_icone(imagem, modelo: Path, area=(0.0, 0.0, 1.0, 1.0), minimo: float = 0.95):
    """Procura o ícone `modelo` (png) na `imagem` (PIL), dentro de `area` (frações da tela).
    Compara as imagens binarizadas (claro/escuro): nota = fração de pixels que batem.
    Devolve a caixa (x1, y1, x2, y2) do melhor ponto se a nota passar de `minimo`, senão None."""
    import numpy as np
    from PIL import Image
    from scipy.signal import fftconvolve

    tela = np.asarray(imagem.convert("L"), dtype=float) > 128
    ico = np.asarray(Image.open(modelo).convert("L"), dtype=float) > 128
    h, w = tela.shape
    x1, y1, x2, y2 = int(area[0] * w), int(area[1] * h), int(area[2] * w), int(area[3] * h)
    janela = tela[y1:y2, x1:x2].astype(float)
    t = ico.astype(float)
    if janela.shape[0] < t.shape[0] or janela.shape[1] < t.shape[1]:
        return None
    # pixels claros que batem + pixels escuros que batem, para cada posição
    claros = fftconvolve(janela, t[::-1, ::-1], mode="valid")
    escuros = fftconvolve(1 - janela, (1 - t)[::-1, ::-1], mode="valid")
    nota = (claros + escuros) / t.size
    iy, ix = np.unravel_index(int(np.argmax(nota)), nota.shape)
    if nota[iy, ix] < minimo:
        return None
    return (x1 + ix, y1 + iy, x1 + ix + t.shape[1], y1 + iy + t.shape[0])


def _duracao_ms(video: Path) -> int | None:
    try:
        r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                            str(video)], capture_output=True, text=True, timeout=60)
        return int(float(r.stdout.strip()) * 1000)
    except (ValueError, OSError, subprocess.SubprocessError):
        return None


class Celular:
    def __init__(self, d):
        self.d = d
        self.serial = d.serial
        self.tela = tuple(d.window_size())
        self.notificacao: tuple | None = None  # caixa da notificação flutuante vista no último nos()
        self.pasta_capturas: Path | None = None  # onde captura() guarda telas de diagnóstico

    def shell(self, cmd) -> str:
        return self.d.shell(cmd, timeout=60).output

    def prop(self, nome: str) -> str:
        return self.shell(["getprop", nome]).strip()

    # ---------------------------------------------------------- tela

    def nos(self) -> list:
        """Elementos visíveis da tela (menos teclado e barra de status)."""
        raiz = ET.fromstring(self.d.dump_hierarchy())
        lista = []
        self.notificacao = None
        self.flutuantes = []
        for n in raiz.iter("node"):
            numeros = [int(x) for x in re.findall(r"-?\d+", n.get("bounds", ""))]
            if len(numeros) == 4 and FLUTUANTE.search(n.get("resource-id", "")):
                self.flutuantes.append(tuple(numeros))
            if (len(numeros) == 4 and NOTIFICACAO.search(n.get("resource-id", ""))
                    and "systemui" in n.get("package", "") and numeros[3] < self.tela[1] * 0.4):
                self.notificacao = tuple(numeros)  # notificação flutuante (heads-up) por cima do app
            if len(numeros) != 4 or IGNORAR.search(n.get("package", "")):
                continue
            x1, y1, x2, y2 = numeros
            if x2 <= x1 or y2 <= y1:
                continue
            lista.append({
                "texto": n.get("text", ""), "desc": n.get("content-desc", ""),
                "id": n.get("resource-id", ""), "classe": n.get("class", ""),
                "pacote": n.get("package", ""), "habilitado": n.get("enabled") == "true",
                "clicavel": n.get("clickable") == "true", "selecionado": n.get("selected") == "true",
                "focado": n.get("focused") == "true",
                "marcavel": n.get("checkable") == "true", "marcado": n.get("checked") == "true",
                "centro": ((x1 + x2) // 2, (y1 + y2) // 2), "caixa": (x1, y1, x2, y2),
            })
        return lista

    def achar(self, seletores: list, nos: list | None = None):
        return achar(self.nos() if nos is None else nos, seletores, self.tela)

    def esperar(self, seletores: list, espera: float, avisos: list):
        """Espera um elemento que case com algum seletor e esteja habilitado. Enquanto ele não
        aparece, fecha avisos. Devolve o elemento, um elemento desabilitado (se só achou assim)
        ou None."""
        fim = time.monotonic() + espera
        teto, avisou = fim + PROCESSANDO_MAX_S, False
        while True:
            nos = self.nos()
            no = achar(nos, seletores, self.tela)
            if no and no["habilitado"]:
                return no
            if time.monotonic() > fim:
                if time.monotonic() < teto and any(PROCESSANDO.search(n["texto"]) for n in nos):
                    if not avisou:
                        log("    o app ainda está processando o vídeo: esperando mais")
                        avisou = True
                    fim = time.monotonic() + 3
                    time.sleep(1.5)
                    continue
                return no
            if not (no is None and self.fechar_aviso(nos, avisos)):
                time.sleep(0.8)

    def fechar_aviso(self, nos: list, avisos: list) -> bool:
        """Responde a um diálogo de permissão ou fecha um aviso conhecido. True se fez algo.

        Aviso: {"seletor": {...}, "acao": "tocar" | "voltar" | "ignorar", "alvo": {...}}: quando o
        seletor aparece, toca nele (ou no "alvo", se houver), aperta "voltar" ou, com "ignorar",
        não fecha nada nesta tela (os avisos seguintes da lista nem são olhados)."""
        if any(DIALOGO_PERMISSAO.search(n["pacote"]) for n in nos):
            return self._responder_permissao(nos)
        for aviso in avisos:
            no = achar(nos, [aviso["seletor"]], self.tela)
            if no and aviso.get("alvo"):
                rotulo = (no["texto"] or no["desc"])[:40]
                no = achar(nos, [aviso["alvo"]], self.tela)
                if no and no["habilitado"]:
                    log(f"    aviso '{rotulo}': tocando '{(no['texto'] or no['desc'])[:30]}'")
                    self.tocar(no)
                    pausa()
                    return True
                continue
            if aviso.get("acao") == "ignorar":  # conteúdo da tela que parece aviso: não fechar nada
                if no:
                    return False
                continue
            if not no or not no["habilitado"]:
                continue
            rotulo = (no["texto"] or no["desc"] or no["id"])[:60]
            if aviso.get("acao") == "icone":  # X que a acessibilidade não enxerga: achado pela imagem
                x = self.icone_na_tela(ICONES / aviso["icone"], aviso.get("area_icone", (0.0, 0.0, 1.0, 1.0)), 0.9)
                if x:
                    log(f"    fechando aviso (X): '{rotulo}'")
                    self.tocar(x)
                else:
                    log(f"    fechando aviso (voltar; X não achado): '{rotulo}'")
                    self.d.press("back")
                pausa()
                return True
            if aviso.get("acao") == "voltar":
                log(f"    fechando aviso (voltar): '{rotulo}'")
                self.d.press("back")
            else:
                log(f"    fechando aviso: '{rotulo}'")
                self.tocar(no)
            pausa()
            return True
        return False

    def _responder_permissao(self, nos: list) -> bool:
        pedido = " ".join(n["texto"] for n in nos if DIALOGO_PERMISSAO.search(n["pacote"]) and n["texto"])
        permitir = PERMISSAO_MIDIA.search(pedido) and not PERMISSAO_PROIBIDA.search(pedido)
        no = achar(nos, PERMITIR_TUDO if permitir else NEGAR, self.tela)
        if not no:
            return False
        log(f"    permissão {'CONCEDIDA' if permitir else 'negada'}: {pedido[:90]!r}")
        self.tocar(no)
        pausa()
        return True

    def sumiu(self, seletores: list, espera: float) -> bool:
        fim = time.monotonic() + espera
        while time.monotonic() < fim:
            if not self.achar(seletores):
                return True
            time.sleep(1)
        return False

    # Toques e deslizes "de gente": apps como TikTok e Instagram analisam o padrão dos toques,
    # e toques sempre no centro exato, instantâneos e em ritmo fixo parecem robô.

    def _ponto(self, no: dict) -> tuple[int, int]:
        """Ponto sorteado no miolo do elemento. Desde 14/12/2026 ("deixar mais random ainda") o alvo
        de cada toque também é sorteado (até ±18% do tamanho a partir do centro), como um polegar
        que não mira sempre no meio; em volta dele, o espalhamento normal."""
        x1, y1, x2, y2 = self._fora_dos_flutuantes(no["caixa"])
        cx = (x1 + x2) / 2 + random.uniform(-0.18, 0.18) * (x2 - x1)
        cy = (y1 + y2) / 2 + random.uniform(-0.18, 0.18) * (y2 - y1)
        x = random.gauss(cx, (x2 - x1) / random.uniform(7, 11))
        y = random.gauss(cy, (y2 - y1) / random.uniform(7, 11))
        mx, my = (x2 - x1) * 0.15, (y2 - y1) * 0.15
        return round(min(max(x, x1 + mx), x2 - mx)), round(min(max(y, y1 + my), y2 - my))

    def _fora_dos_flutuantes(self, caixa: tuple) -> tuple:
        """Parte do elemento que não fica atrás de uma janela flutuante (FLUTUANTE). Se o elemento
        é a própria janela (ou está dentro dela), ou se não sobra nada, a caixa volta inteira."""
        x1, y1, x2, y2 = caixa
        for fx1, fy1, fx2, fy2 in getattr(self, "flutuantes", []):
            if fx1 <= x1 and fy1 <= y1 and x2 <= fx2 and y2 <= fy2:
                continue                      # tocar na própria janela flutuante
            if fx2 <= x1 or x2 <= fx1 or fy2 <= y1 or y2 <= fy1:
                continue                      # não se cruzam
            sobras = [(fx2 + 12, y1, x2, y2), (x1, y1, fx1 - 12, y2),   # à direita, à esquerda
                      (x1, fy2 + 12, x2, y2), (x1, y1, x2, fy1 - 12)]   # abaixo, acima
            sobras = [c for c in sobras if c[2] - c[0] >= 40 and c[3] - c[1] >= 30]
            if sobras:
                x1, y1, x2, y2 = max(sobras, key=lambda c: (c[2] - c[0]) * (c[3] - c[1]))
        return x1, y1, x2, y2

    def _pressionar(self, x: int, y: int, duracao: float) -> None:
        """Dedo encosta, às vezes treme uns pixels, e solta quando o relógio manda.

        O tempo é contado no relógio, não somado em pausas: cada chamada ao aparelho leva 70–120 ms.
        Em 14/12/2026 um toque com 3 tremores durou mais de 0,5 s, e o Instagram leu a aba Perfil
        como toque longo (abre a gaveta de contas; a publicação parou em "lista de contas")."""
        t0 = time.monotonic()
        self.d.touch.down(x, y)
        curto = duracao < 0.35
        for _ in range(random.choice([0, 1, 1, 2]) if curto else random.randint(1, 3)):
            if time.monotonic() - t0 > duracao * 0.6:   # sem tempo para tremer: só solta
                break
            time.sleep(random.uniform(0.0, 0.25) * duracao)
            x, y = x + random.randint(-3, 3), y + random.randint(-4, 4)
            self.d.touch.move(x, y)
        resta = duracao - (time.monotonic() - t0)
        if resta > 0:
            time.sleep(resta)
        self.d.touch.up(x, y)

    def afastar_notificacao(self, y_alvo: int) -> None:
        """Notificações flutuantes (ex.: "500 Dinheiro para você" do Kwai) descem por cima do topo
        da tela e roubam o toque. Se o toque vai cair no alto da tela, confere de novo e, havendo
        uma, empurra para cima (some sem abrir nada)."""
        if y_alvo > self.tela[1] * 0.4:
            return
        self.nos()
        for _ in range(3):
            if not self.notificacao:
                return
            x1, y1, x2, y2 = self.notificacao
            log("    notificação por cima do app: empurrando para cima")
            cx, cy = (x1 + x2) / 2 / self.tela[0], (y1 + y2) / 2 / self.tela[1]
            self.deslizar(cx, cy, cx, max(0.0, cy - 0.12), random.uniform(0.18, 0.3))
            time.sleep(random.uniform(0.9, 1.4))
            self.nos()

    def tocar(self, no: dict) -> None:
        # tempo de "achar o botão com os olhos": quase sempre rápido, às vezes uma hesitação
        time.sleep(min(2.2, max(0.18, random.lognormvariate(-0.75, 0.5))))
        x, y = self._ponto(no)
        self.afastar_notificacao(y)
        # tempo do dedo na tela, do encostar ao soltar (com a demora das chamadas): 0,1 a 0,22 s
        self._pressionar(x, y, random.choice([random.uniform(0.1, 0.15), random.uniform(0.12, 0.22)]))

    def toque_longo(self, no: dict) -> None:
        self._pressionar(*self._ponto(no), random.uniform(0.75, 1.1))

    def deslizar(self, x0: float, y0: float, x1: float, y1: float, duracao: float) -> None:
        """Deslize com curva leve e velocidade variável (acelera e freia), em frações da tela."""
        w, h = self.tela
        curva = random.uniform(-0.04, 0.04) * w
        passos = random.randint(7, 11)
        self.d.touch.down(round(x0 * w), round(y0 * h))
        for i in range(1, passos + 1):
            t = i / passos
            t = t * t * (3 - 2 * t)  # suaviza: lento no começo e no fim
            x = (x0 + (x1 - x0) * t) * w + curva * 4 * t * (1 - t)
            y = (y0 + (y1 - y0) * t) * h
            self.d.touch.move(round(x), round(y))
            time.sleep(duracao / passos * random.uniform(0.7, 1.3))
        self.d.touch.up(round(x), round(y))

    def deslizar_gravado(self, pontos: list[list[float]], outro: list[list[float]] | None = None) -> None:
        """Um deslize no jeito do usuário (eqpost/gestos.py), feito de uma vez no próprio aparelho
        (swipePoints; toque a toque, um flick de 0,1 s viraria um arrasto lento). Pedido de 14/12/2026:
        "deixar mais random ainda". Nenhum sai igual a outro:
          - mistura dois deslizes gravados com peso sorteado (trajeto novo a cada vez)
          - tamanho ×0,8–1,25, tempo ×0,75–1,3, ponto de partida ±6% x / ±4% y
          - leve inclinação e um tremor no meio do caminho; 4 a 9 pontos"""
        from eqpost.gestos import amostrar
        w, h = self.tela
        n = random.randint(4, 9)
        a = amostrar(pontos, n)
        if outro:
            b, peso = amostrar(outro, n), random.uniform(0.0, 0.6)
            a = [(xa + (xb - xa) * peso, ya + (yb - ya) * peso) for (xa, ya), (xb, yb) in zip(a, b)]
            dur0 = pontos[-1][0] + (outro[-1][0] - pontos[-1][0]) * peso
        else:
            dur0 = pontos[-1][0]
        dur = max(0.035, dur0 * random.uniform(0.75, 1.3))
        escala, incl = random.uniform(0.8, 1.25), random.uniform(-0.05, 0.05)
        ox, oy = random.uniform(-0.06, 0.06), random.uniform(-0.04, 0.04)
        x0, y0 = a[0]
        pts = []
        for i, (fx, fy) in enumerate(a):
            meio = 4 * (i / (n - 1)) * (1 - i / (n - 1))        # 0 nas pontas, 1 no meio
            dx, dy = (fx - x0) * escala, (fy - y0) * escala
            x = x0 + ox + dx + incl * dy + random.gauss(0, 0.006) * meio
            y = y0 + oy + dy + random.gauss(0, 0.004) * meio
            pts.append((round(min(max(x * w, 20), w - 20)), round(min(max(y * h, 120), h - 260))))
        self.d.swipe_points(pts, max(0.005, dur / (n - 1)))

    def aquecer(self, vezes: int, app: str | None = None) -> None:
        """Rola o feed como quem abriu o app para olhar, antes de postar. Com a biblioteca de
        rolagens do usuário (assets/celular/rolagens.json, gravada em 14/12/2026), no ritmo dele:
        rajadas de flicks rápidos, às vezes uma parada longa para olhar um post, às vezes volta um."""
        from eqpost import gestos
        lib = gestos.carregar()
        if lib:
            for i in range(vezes):
                volta = i > 0 and lib.get("voltas") and random.random() < 0.12
                chave = "voltas" if volta else "gestos"
                pontos, espera = gestos.sortear(lib, app, chave)
                outro = gestos.sortear(lib, app, chave)[0] if random.random() < 0.7 else None
                if random.random() < 0.12:          # parou para olhar um post
                    espera = random.uniform(3.0, 12.0)
                time.sleep(min(15.0, max(0.3, espera)) * random.uniform(0.7, 1.4))
                self.deslizar_gravado(pontos, outro)
            pausa(1.5, 5)
            return
        for _ in range(vezes):
            pausa(3, 9)  # "assistindo"
            x = random.uniform(0.38, 0.62)
            self.deslizar(x, random.uniform(0.68, 0.78), x + random.uniform(-0.06, 0.06),
                          random.uniform(0.22, 0.32), random.uniform(0.25, 0.5))
        pausa(2, 5)

    def voltar(self) -> None:
        self.d.press("back")
        pausa(0.9, 1.8)

    def manter_acordado(self) -> str:
        """Deixa a tela ligada enquanto o celular está no cabo (Opções do desenvolvedor →
        Permanecer ativo). Devolve o valor anterior, para restaurar com restaurar_tela()."""
        antes = self.shell(["settings", "get", "global", "stay_on_while_plugged_in"]).strip()
        self.shell(["svc", "power", "stayon", "usb"])
        return antes

    def restaurar_tela(self, antes: str) -> None:
        if re.fullmatch(r"\d+", antes or ""):
            self.shell(["settings", "put", "global", "stay_on_while_plugged_in", antes])

    def esperar_acordado(self, segundos: float) -> None:
        """Espera longa sem deixar a tela apagar (acorda a tela a cada ~20 s)."""
        fim = time.monotonic() + segundos
        while (falta := fim - time.monotonic()) > 0:
            time.sleep(min(falta, random.uniform(15, 25)))
            self.shell(["input", "keyevent", "KEYCODE_WAKEUP"])

    def campo_atual(self, no: dict) -> dict | None:
        """O campo de texto relido da tela (o layout pode ter mudado depois do toque): o que
        tem o cursor; senão o de mesmo id; senão o primeiro editável de mesma classe."""
        nos = self.nos()
        editaveis = [n for n in nos if EDITAVEL.search(n["classe"])]
        return (next((n for n in editaveis if n["focado"]), None)
                or next((n for n in nos if no["id"] and n["id"] == no["id"]), None)
                or next((n for n in editaveis if n["classe"] == no["classe"]), None))

    def escrever(self, no: dict, texto: str) -> str:
        """Põe o texto no campo como uma pessoa que copiou a legenda de outro lugar: área de
        transferência → toque longo no campo → "Colar". Se o menu "Colar" não aparecer, escreve
        pela acessibilidade. Aceita emoji e quebras de linha. Confere no fim e devolve
        "colado" ou "escrito".

        Texto que termina em #hashtag ou @menção ganha um espaço no fim: sem ele o app (TikTok,
        X…) deixa aberta a lista de sugestões, que cobre o botão de publicar."""
        if re.search(r"[#@][\w.]+$", texto.rstrip()):
            texto = texto.rstrip() + " "
        self.tocar(no)
        pausa(0.8, 1.6)
        campo = self.campo_atual(no)  # o toque pode ter aberto um editor maior em outro lugar
        trecho = texto.strip().splitlines()[0][:24].lower()
        inicio = _inicio(texto)

        def entrou() -> bool:
            return not trecho or any(trecho in (n["texto"] or "").lower() for n in self.nos())

        def comeco_certo() -> bool:
            """O campo começa pelo nosso texto (sem letra solta antes)?"""
            c = self.campo_atual(no)
            return not (c and c["texto"]) or not inicio or _inicio(c["texto"]).startswith(inicio)

        def colar() -> str | None:
            c = self.campo_atual(no) or campo
            if not c:
                return None
            try:
                self.d.set_clipboard(texto)
                self.toque_longo(c)
                botao_colar = self.esperar([botao("colar", "paste")], 3, [])
                if botao_colar:
                    self.tocar(botao_colar)
                    pausa(0.8, 1.6)
                    return "colado" if entrou() else None
            except Exception:
                pass
            return None

        def escrever_direto() -> str:  # escrita pela acessibilidade (substitui o que estiver no campo)
            alvo = self.d(focused=True)
            if not alvo.exists:
                ref = self.campo_atual(no) or campo or no
                alvo = self.d(resourceId=ref["id"]) if ref["id"] else self.d(className=ref["classe"])
            try:
                alvo.set_text(texto)
            except Exception as e:
                raise Falha(f"o campo de texto sumiu da tela antes de escrever ({type(e).__name__})")
            pausa(0.8, 1.6)
            return "escrito"

        # 14/12/2026 (Kwai, globo do gpcvsf): a tela da legenda abriu atrasada, o robô tocou de novo
        # no "Próximo" e o campo ficou com um "g" solto; nem colar nem escrever entraram e o post não
        # saiu. Agora: campo com texto que não é o nosso é limpo antes; colar/escrever ganham uma 2ª
        # rodada (com o campo limpo); e o texto tem de começar pelo nosso (nada de letra solta antes).
        if campo and campo["texto"] and not comeco_certo():
            self._limpar_campo(no)
        modo, inicio_ok = None, False
        for rodada in (1, 2):
            modo = colar() or escrever_direto()
            inicio_ok = comeco_certo()   # conferido com o campo ainda focado (antes de fechar o teclado)
            if entrou() and inicio_ok:
                break
            if rodada == 1:
                log("    o texto não entrou direito no campo: limpando e tentando de novo")
                self._limpar_campo(no)
                pausa(0.8, 1.4)
        # Com o teclado aberto, "voltar" só fecha o teclado. Mas o Android às vezes ainda diz
        # "teclado aberto" depois que o app fechou o editor (Instagram, ao colar): aí "voltar"
        # sairia da tela. Só aperta se ainda houver um campo de texto na tela.
        if self.teclado_aberto() and any(EDITAVEL.search(n["classe"]) for n in self.nos()):
            self.voltar()
        if not entrou():
            raise Falha("o texto não entrou no campo")
        if not inicio_ok:
            raise Falha("o campo ficou com texto a mais antes da legenda")
        self._conferir_texto(no, texto)
        return modo

    def _limpar_campo(self, no: dict) -> None:
        """Apaga o que houver no campo de texto (o focado; senão o do passo)."""
        alvo = self.d(focused=True)
        if not alvo.exists:
            ref = self.campo_atual(no) or no
            alvo = self.d(resourceId=ref["id"]) if ref["id"] else self.d(className=ref["classe"])
        try:
            alvo.clear_text()
        except Exception:
            try:
                alvo.set_text("")
            except Exception:
                pass

    def _conferir_texto(self, no: dict, texto: str) -> None:
        """Avisa se o app cortou o texto (ex.: TikTok descarta hashtags além do limite)."""
        def norm(s: str) -> str:
            return re.sub(r"\s+", " ", s or "").strip()
        campo = self.campo_atual(no)
        if not campo or not campo["texto"]:
            return
        enviado, ficou = norm(texto), norm(campo["texto"])
        if ficou != enviado and enviado.startswith(ficou):
            log(f"    ⚠ o app cortou o texto: faltou {enviado[len(ficou):].strip()[:80]!r}")

    def digitar(self, no: dict, texto: str) -> None:
        """Toca no campo e põe `texto` no lugar do que houver (para buscas). Apaga com a tecla
        DEL e cola pela área de transferência, como a legenda: o set_text às vezes só escreve
        "g" (busca de sons do TikTok, 13/12/2026: "g", "gg", "ggg"). Sem o menu "Colar",
        digita pelo teclado (input text, só ASCII) ou, por último, set_text."""
        self.tocar(no)
        pausa(0.6, 1.2)
        campo = self.campo_atual(no) or no
        atual = next((n["texto"] for n in self.nos()
                      if n["classe"] == campo.get("classe") and n["id"] == campo.get("id")), "") or ""
        self.shell(["input", "keyevent", "KEYCODE_MOVE_END"])
        if atual:
            self.shell(["input", "keyevent", *(["KEYCODE_DEL"] * (len(atual) + 3))])
        try:
            self.d.set_clipboard(texto)
            self.toque_longo(campo)
            colar = self.esperar([botao("colar", "paste")], 3, [])
            if colar:
                self.tocar(colar)
                pausa(0.6, 1.0)
                return
        except Exception:
            pass
        if texto.isascii() and "%" not in texto:
            self.shell(["input", "text", texto.replace(" ", "%s")])
            return
        alvo = self.d(focused=True)
        if not alvo.exists:
            alvo = self.d(resourceId=no["id"]) if no["id"] else self.d(className=no["classe"])
        try:
            alvo.set_text(texto)
        except Exception as e:
            raise Falha(f"não deu para escrever no campo ({type(e).__name__})")

    def botoes_por_cor(self, rgb_min, rgb_max, area=(0.0, 0.0, 1.0, 1.0)) -> list[dict]:
        """Botões achados pela COR na captura da tela, para listas que a acessibilidade não
        enxerga (ex.: resultados da busca de sons do TikTok). Devolve pseudo-elementos
        {"caixa": ...} de manchas com jeito de botão (mais largas que altas), de cima para baixo."""
        import numpy as np
        from scipy import ndimage

        im = np.asarray(self.d.screenshot(format="pillow").convert("RGB"))
        lo, hi = np.array(rgb_min), np.array(rgb_max)
        mascara = np.all((im >= lo) & (im <= hi), axis=-1)
        h, w = mascara.shape
        x1, y1, x2, y2 = area
        botoes = []
        for fatia in ndimage.find_objects(ndimage.label(mascara)[0]):
            ys, xs = fatia
            bw, bh = xs.stop - xs.start, ys.stop - ys.start
            cx, cy = (xs.start + xs.stop) / 2, (ys.start + ys.stop) / 2
            if (0.05 * w < bw < 0.3 * w and 0.015 * h < bh < 0.07 * h and bw > bh
                    and x1 * w <= cx <= x2 * w and y1 * h <= cy <= y2 * h):
                botoes.append({"caixa": (xs.start, ys.start, xs.stop, ys.stop), "texto": "", "desc": "",
                               "id": "", "habilitado": True})
        return sorted(botoes, key=lambda b: b["caixa"][1])

    def icone_na_tela(self, modelo: Path, area=(0.0, 0.0, 1.0, 1.0), minimo: float = 0.95) -> dict | None:
        """Acha um ícone (png recortado de uma captura deste celular) na tela atual, para linhas
        que a acessibilidade não enxerga. Devolve um pseudo-elemento {"caixa": ...} ou None."""
        im = self.d.screenshot(format="pillow")
        achado = achar_icone(im, modelo, area, minimo)
        if achado is None:
            return None
        x1, y1, x2, y2 = achado
        return {"caixa": (x1, y1, x2, y2), "texto": "", "desc": "", "id": "", "habilitado": True}

    def teclado_aberto(self) -> bool:
        return bool(re.search(r"(mInputShown|InputViewShown)=true", self.shell(["dumpsys", "input_method"])))

    def captura(self, pasta: Path, nome: str) -> Path:
        """Salva a tela (png) e a estrutura (xml). Devolve o caminho sem extensão."""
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

    def acordar(self, pin: str | None = None) -> None:
        """Liga a tela e desbloqueia (deslizando e, se preciso, digitando o PIN uma única vez,
        para nunca arriscar o bloqueio por tentativas erradas)."""
        self.shell(["input", "keyevent", "KEYCODE_WAKEUP"])
        time.sleep(0.8)
        if not self.bloqueado():
            return
        self.deslizar(0.5, 0.85, 0.5, 0.3, 0.3)
        time.sleep(1.5)
        # o PIN só é digitado de novo se da outra vez ele desbloqueou (nunca arrisca tentativas
        # erradas); precisa disso depois das pausas de tela apagada do termico.py
        if self.bloqueado() and pin and (not getattr(self, "_pin_usado", False) or getattr(self, "_pin_ok", False)):
            self._pin_usado = True
            self.shell(["input", "text", pin])
            time.sleep(0.4)
            self.shell(["input", "keyevent", "KEYCODE_ENTER"])
            # 16/12/2026 09:01: o PIN certo desbloqueou (o Android registrou a senha às 09:01:31, sem
            # nenhuma tentativa errada), mas a checagem única 2 s depois ainda viu a tela de bloqueio
            # e o post não saiu. Espera o desbloqueio terminar, até 10 s
            fim = time.time() + 10
            time.sleep(1.5)
            while self.bloqueado() and time.time() < fim:
                time.sleep(0.8)
            self._pin_ok = not self.bloqueado()
        if self.bloqueado():
            raise SemCelular("o celular continua na tela de bloqueio. Desbloqueie e rode de novo "
                             "(ou confira o PIN_CELULAR no .env).")

    def instalado(self, pacote: str) -> bool:
        return f"package:{pacote}" in self.shell(["pm", "list", "packages", pacote]).split()

    def versao(self, pacote: str) -> str:
        m = re.search(r"versionName=(\S+)", self.shell(["dumpsys", "package", pacote]))
        return m.group(1) if m else "?"

    def uid(self, pacote: str) -> int | None:
        m = re.search(rf"package:{re.escape(pacote)} uid:(\d+)", self.shell(["pm", "list", "packages", "-U", pacote]))
        return int(m.group(1)) if m else None

    def permissoes_concedidas(self, pacote: str) -> set[str]:
        saida = self.shell(["dumpsys", "package", pacote])
        return set(re.findall(r"android\.permission\.(\w+): granted=true", saida))

    def liberar_videos(self, pacote: str) -> bool:
        """Dá ao app acesso aos vídeos da galeria ("Fotos e vídeos"), se ainda não tiver: sem ele,
        o app descarta o vídeo recebido pelo "Compartilhar" (o Android recusa a permissão que o
        adb tenta passar junto). Devolve True se precisou conceder."""
        sdk = int(self.prop("ro.build.version.sdk") or 0)
        permissao = "READ_MEDIA_VIDEO" if sdk >= 33 else "READ_EXTERNAL_STORAGE"
        if permissao in self.permissoes_concedidas(pacote):
            return False
        saida = self.shell(["pm", "grant", pacote, f"android.permission.{permissao}"])
        if re.search(r"Exception|Error", saida):
            raise Falha(f"não deu para liberar o acesso a vídeos para {pacote}: {saida.strip()[:120]}")
        return True

    def telas_de_compartilhar(self, pacote: str) -> list:
        """Telas do app que recebem um vídeo pelo "Compartilhar", como pacote/atividade."""
        saida = self.shell(["cmd", "package", "query-activities", "--brief",
                            "-a", "android.intent.action.SEND", "-t", "video/mp4"])
        telas = re.findall(r"^\s*([\w.]+/[\w.$]+)\s*$", saida, re.M)
        return [t for t in telas if t.split("/")[0] == pacote]

    def tela_de_compartilhar(self, pacote: str, preferencia: dict):
        telas = [t for t in self.telas_de_compartilhar(pacote)
                 if not any(e.lower() in t.lower() for e in preferencia.get("evitar", []))]
        for parte in preferencia.get("preferir", []):
            for t in telas:
                if parte.lower() in t.lower():
                    return t
        return telas[0] if telas else None

    def video_mais_recente(self) -> str | None:
        """Caminho do vídeo mais recente da galeria."""
        saida = self.shell(["content", "query", "--uri", "content://media/external/video/media",
                            "--projection", "_data", "--sort", "date_added DESC"])
        m = re.search(r"_data=([^\n]+)", saida)
        return m.group(1).strip() if m else None

    def enviar_video(self, local: Path, pasta_no_celular: str, nome: str, mais_recente: bool = False) -> str:
        """Copia o vídeo para o celular e devolve o endereço dele na galeria (content://).
        `mais_recente`: garante que ele seja o 1º da galeria (para apps em que o vídeo é
        escolhido no álbum do próprio app); se não for, apaga a cópia e envia de novo."""
        destino = f"{pasta_no_celular}/{nome}"
        tamanho = self.shell(["stat", "-c", "%s", destino]).strip()
        if mais_recente and tamanho == str(local.stat().st_size) and self.video_mais_recente() != destino:
            self.shell(["rm", "-f", destino])
            self.shell(["content", "delete", "--uri", "content://media/external/video/media",
                        "--where", f"_data='{destino}'"])
            tamanho = ""
        if tamanho != str(local.stat().st_size):
            self.shell(["mkdir", "-p", pasta_no_celular])
            self.d.push(str(local), destino)
            self.shell(["am", "broadcast", "-a", "android.intent.action.MEDIA_SCANNER_SCAN_FILE",
                        "-d", f"file://{destino}"])
        esperado = _duracao_ms(local)
        achado = None
        for _ in range(40):
            saida = self.shell(["content", "query", "--uri", "content://media/external/video/media",
                                "--projection", "_id:duration:_size", "--where", f"_data='{destino}'"])
            m = re.search(r"_id=(\d+), duration=(\w+), _size=(\w+)", saida)
            if m:
                achado = m
                # a galeria tem de conhecer o arquivo NOVO inteiro: tamanho e duração do vídeo local
                # (o app lê a duração dela; um registro velho/incompleto corta o vídeo no app)
                dur_ok = esperado is None or (m.group(2).isdigit() and abs(int(m.group(2)) - esperado) <= 600)
                if m.group(3) == str(local.stat().st_size) and dur_ok:
                    return f"content://media/external/video/media/{m.group(1)}"
            time.sleep(0.5)
        if achado:
            raise Falha(f"a galeria registrou o vídeo com {achado.group(2)} ms e {achado.group(3)} bytes; "
                        f"o arquivo tem {esperado} ms e {local.stat().st_size} bytes (não publico vídeo cortado)")
        raise Falha("a galeria do celular não registrou o vídeo copiado")

    def limpar_videos_antigos(self, pasta_no_celular: str, dias: int = 3) -> None:
        self.shell(["find", pasta_no_celular, "-name", "*.mp4", "-mtime", f"+{dias - 1}", "-delete"])

    def em_primeiro_plano(self) -> str | None:
        try:
            return self.d.app_current().get("package")
        except Exception:
            return None

    def _esperar_app(self, pacote: str, segundos: float) -> None:
        fim = time.monotonic() + segundos
        while time.monotonic() < fim:
            atual = self.em_primeiro_plano()
            if atual == pacote:
                return
            if atual and DIALOGO_PERMISSAO.search(atual):  # o app pediu permissão ao abrir (Kwai)
                if self.fechar_aviso(self.nos(), []):
                    continue
            time.sleep(0.5)
        raise Falha("o app não abriu (o celular está bloqueado?)")

    def atividade_inicial(self, pacote: str) -> str | None:
        """A tela que o ícone do app abre (pacote/atividade)."""
        saida = self.shell(["cmd", "package", "resolve-activity", "--brief", "-a", "android.intent.action.MAIN",
                            "-c", "android.intent.category.LAUNCHER", pacote])
        linhas = [l.strip() for l in saida.splitlines() if l.strip().startswith(f"{pacote}/")]
        return linhas[-1] if linhas else None

    def abrir_app(self, pacote: str, parar: bool = True) -> None:
        """Abre o app do zero (fecha antes, para não cair em tela ou rascunho pela metade), como o
        ícone da tela inicial: a partida padrão do uiautomator2 levava o Kwai à câmera.
        parar=False só traz o app para a frente: o "force-stop" no app da VPN derruba a conexão."""
        if parar:
            self.shell(["am", "force-stop", pacote])
            time.sleep(0.5)
        atividade = self.atividade_inicial(pacote)
        if atividade:
            self.shell(["am", "start", "-W", "-a", "android.intent.action.MAIN",
                        "-c", "android.intent.category.LAUNCHER", "-n", atividade])
        else:
            self.d.app_start(pacote, stop=parar)
        self._esperar_app(pacote, 25)
        time.sleep(3)

    def abrir_no_app(self, pacote: str, tela, uri: str) -> None:
        """Abre o vídeo no app pelo "Compartilhar" do Android."""
        cmd = ["am", "start", "-a", "android.intent.action.SEND", "-t", "video/mp4",
               "--eu", "android.intent.extra.STREAM", uri, "--grant-read-uri-permission"]
        cmd += ["-n", tela] if tela else ["-p", pacote]
        saida = self.shell(cmd)
        if re.search(r"Error|Exception", saida):
            raise Falha(f"o Android não abriu o app: {saida.strip().splitlines()[-1]}")
        self._esperar_app(pacote, 25)

    def fechar_app(self, pacote: str) -> None:
        self.d.app_stop(pacote)
        time.sleep(0.5)

    # ---------------------------------------------------------- rede

    def vpn(self) -> dict:
        """Estado da VPN: {'ativa', 'pacote', 'faixas' (uids cobertos), 'contornavel'}."""
        info = {"ativa": False, "pacote": None, "faixas": [], "contornavel": None}
        saida = self.shell(["dumpsys", "vpn_management"])
        m = re.search(r"Active package name:\s*(\S+)", saida)
        caps = re.search(r"NetworkCapabilities: \[[^\n]*Transports: VPN[^\n]*", saida)
        if not caps:  # Android sem vpn_management: procura a rede VPN conectada
            saida = self.shell(["dumpsys", "connectivity"])
            caps = re.search(r"ni\{VPN CONNECTED[^\n]*", saida)
        if not caps:
            return info
        linha = caps.group(0)
        info["ativa"] = True
        info["pacote"] = m.group(1) if m else None
        uids = re.search(r"Uids: <\{([^}]*)\}>", linha)
        info["faixas"] = _faixas(uids.group(1)) if uids else [(0, 99999)]
        byp = re.search(r"bypassable=(true|false)", linha)
        info["contornavel"] = (byp.group(1) == "true") if byp else None
        return info

    def pais_de_saida(self) -> dict | None:
        """País por onde a internet do celular sai (consulta ip-api.com a partir do celular).
        Devolve {'codigo', 'pais', 'cidade', 'ip'} ou None se não deu para consultar."""
        pedido = ('printf "GET /json/?fields=status,countryCode,country,city,query HTTP/1.0\\r\\n'
                  'Host: ip-api.com\\r\\nConnection: close\\r\\n\\r\\n" | nc -w 10 ip-api.com 80')
        try:
            saida = self.d.shell(pedido, timeout=30).output
            corpo = saida.split("\r\n\r\n", 1)[-1].strip()
            dados = json.loads(corpo[corpo.index("{"):])
        except Exception:
            return None
        if dados.get("status") != "success":
            return None
        return {"codigo": dados.get("countryCode", "?"), "pais": dados.get("country", "?"),
                "cidade": dados.get("city", ""), "ip": dados.get("query", "")}
