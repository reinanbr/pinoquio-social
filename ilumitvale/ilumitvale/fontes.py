"""Textos em domínio público (Projeto Gutenberg) de onde saem as citações, e a conferência:
toda citação precisa estar, letra por letra, no texto da obra (espaços e quebras de linha à parte)."""
from __future__ import annotations

import re
import unicodedata
from functools import lru_cache
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
PASTA = RAIZ / "fontes" / "gutenberg"

# id do Gutenberg → (autor, obra, ano da 1ª edição)
OBRAS = {
    54829: ("Machado de Assis", "Memórias Póstumas de Brás Cubas", 1881),
    55752: ("Machado de Assis", "Dom Casmurro", 1899),
    55682: ("Machado de Assis", "Quincas Borba", 1891),
    55797: ("Machado de Assis", "Memorial de Aires", 1908),
    56737: ("Machado de Assis", "Esaú e Jacó", 1904),
    57001: ("Machado de Assis", "Papéis Avulsos", 1882),
    33056: ("Machado de Assis", "Histórias sem Data", 1884),
    67935: ("Machado de Assis", "Relíquias de Casa Velha", 1906),
    61653: ("Machado de Assis", "Poesias Completas", 1901),
    40409: ("Eça de Queirós", "Os Maias", 1888),
    18220: ("Eça de Queirós", "A Cidade e as Serras", 1901),
    16384: ("Eça de Queirós", "O Mandarim", 1880),
    17515: ("Eça de Queirós", "A Relíquia", 1887),
    3333: ("Luís de Camões", "Os Lusíadas", 1572),
    19046: ("Antero de Quental", "Sonetos", 1886),
    24401: ("Almeida Garrett", "Viagens na Minha Terra", 1846),
    67535: ("Lima Barreto", "Triste Fim de Policarpo Quaresma", 1915),
    68541: ("Raul Pompeia", "O Ateneu", 1888),
    69187: ("Aluísio Azevedo", "O Cortiço", 1890),
    67740: ("José de Alencar", "Iracema", 1865),
    16425: ("Camilo Castelo Branco", "Amor de Perdição", 1862),
}


def _plano(s: str) -> str:
    """Só letras e números, minúsculas e sem acento: compara ignorando espaços, quebras de
    linha, pontuação tipográfica e as marcações _itálico_ do Gutenberg."""
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().casefold()
    return re.sub(r"[^a-z0-9]+", "", s)


@lru_cache(maxsize=None)
def texto(gid: int) -> str:
    bruto = (PASTA / f"pg{gid}.txt").read_text(encoding="utf-8-sig")
    ini = re.search(r"\*\*\* ?START OF (THE|THIS) PROJECT GUTENBERG.*", bruto)
    fim = re.search(r"\*\*\* ?END OF (THE|THIS) PROJECT GUTENBERG", bruto)
    return bruto[ini.end() if ini else 0: fim.start() if fim else len(bruto)]


@lru_cache(maxsize=None)
def _plano_obra(gid: int) -> str:
    return _plano(texto(gid))


def confere(gid: int, citacao: str) -> bool:
    """A citação está na obra, letra por letra (ignorando espaços/pontuação/maiúsculas)?"""
    return _plano(citacao) in _plano_obra(gid)


def procurar(gid: int, padrao: str, contexto: int = 260) -> list[str]:
    """Trechos da obra que casam com a regex (para achar a redação exata)."""
    t = texto(gid)
    return [re.sub(r"\s+", " ", t[max(0, m.start() - contexto // 3): m.end() + contexto]).strip()
            for m in re.finditer(padrao, t, re.I)]


@lru_cache(maxsize=None)
def _indice(gid: int) -> tuple[str, list[int]]:
    """Texto plano da obra + posição de cada letra dele no texto original."""
    t = texto(gid)
    plano, idx = [], []
    for i, ch in enumerate(t):
        p = _plano(ch)
        if p:
            plano.append(p)
            idx.extend([i] * len(p))
    return "".join(plano), idx


_CAP = re.compile(r"^\s*(?:CAP[IÍ]T?ULO\s+)?([IVXLC]+)\.?\s*(.*)$")

# Livros de contos: o local é o conto (grafia da edição → título em grafia atual)
CONTOS = {
    57001: [("O ALIENISTA", "O Alienista"), ("THEORIA DO MEDALHÃO", "Teoria do Medalhão"),
            ("A CHINELA TURCA", "A Chinela Turca"), ("NA ARCA", "Na Arca"), ("D. BENEDICTA", "D. Benedita"),
            ("O SEGREDO DO BONZO", "O Segredo do Bonzo"), ("O ANNEL DE POLYCRATES", "O Anel de Polícrates"),
            ("O EMPRESTIMO", "O Empréstimo"), ("A SERENISSIMA REPUBLICA", "A Sereníssima República"),
            ("O ESPELHO", "O Espelho"), ("UMA VISITA DE ALCIBIADES", "Uma Visita de Alcibíades"),
            ("VERBA TESTAMENTARIA", "Verba Testamentária")],
    33056: [("A EGREJA DO DIABO", "A Igreja do Diabo"), ("O LAPSO", "O Lapso"), ("ULTIMO CAPITULO", "Último Capítulo"),
            ("CANTIGA DE ESPONSAES", "Cantiga de Esponsais"), ("UMA SENHORA", "Uma Senhora"),
            ("SINGULAR OCCURRENCIA", "Singular Ocorrência"), ("FULANO", "Fulano"),
            ("CAPITULO DOS CHAPÉOS", "Capítulo dos Chapéus"), ("GALERIA POSTHUMA", "Galeria Póstuma"),
            ("CONTO ALEXANDRINO", "Conto Alexandrino"), ("PRIMAS DE SAPUCAIA", "Primas de Sapucaia!"),
            ("ANECDOTA PECUNIARIA", "Anedota Pecuniária"), ("A SEGUNDA VIDA", "A Segunda Vida"),
            ("EX-CATHEDRA", "Ex Cathedra"), ("MANUSCRIPTO DE UM SACRISTÃO", "Manuscrito de um Sacristão"),
            ("AS ACADEMIAS DE SIÃO", "As Academias de Sião"), ("NOITE DE ALMIRANTE", "Noite de Almirante"),
            ("A SENHORA DO GALVÃO", "A Senhora do Galvão")],
    67935: [("PAE CONTRA MÃE", "Pai contra Mãe"), ("MARIA CORA", "Maria Cora"), ("MARCHA FUNEBRE", "Marcha Fúnebre"),
            ("UM CAPITÃO DE VOLUNTARIOS", "Um Capitão de Voluntários"), ("SUJE-SE GORDO!", "Suje-se Gordo!"),
            ("UMAS FERIAS", "Umas Férias"), ("EVOLUÇÃO", "Evolução"), ("PYLADES E ORESTES", "Pílades e Orestes"),
            ("ANECDOTA DO CABRIOLET", "Anedota do Cabriolé"), ("NÃO CONSULTES MEDICO", "Não Consultes Médico"),
            ("LICÇÃO DE BOTANICA", "Lição de Botânica")],
}


def localizar(gid: int, citacao: str) -> str:
    """Onde a citação está na obra: "cap. CXIX (Parenthesis)", "Canto I, estância 3"…
    (vazio se não der para dizer com segurança)."""
    t = texto(gid)
    plano, idx = _indice(gid)
    k = plano.find(_plano(citacao)[:40])
    if k < 0:
        return ""
    pos = idx[k]
    antes = t[:pos].splitlines()
    if gid == 3333:  # Os Lusíadas: "Canto Primeiro" + número da estância
        canto = next((l.strip() for l in reversed(antes) if re.match(r"^\s*Canto\s+\w+\s*$", l, re.I)), "")
        est = next((l.strip() for l in reversed(antes) if re.match(r"^\s*\d+\s*$", l)), "")
        return f"{canto.title()}, estância {est}".strip(", ") if canto else ""
    if gid in CONTOS:
        nomes = {_plano(velho): novo for velho, novo in CONTOS[gid]}
        inicio = len(antes) // 25  # pula o frontispício e o índice
        for linha in reversed(antes[inicio:]):
            if linha.strip() and _plano(linha) in nomes:
                return f'conto "{nomes[_plano(linha)]}"'
        return ""
    if gid == 55797:  # Memorial de Aires: diário, entrada do dia
        dia = next((l.strip().rstrip(".") for l in reversed(antes) if re.match(r"^\s*\d{1,2} de \w+\.?\s*$", l)), "")
        ano = next((l.strip() for l in reversed(antes) if re.match(r"^\s*18\d\d\s*$", l)), "")
        return f"entrada de {dia.lower()} de {ano}" if dia and ano else ""
    for n in range(len(antes) - 1, -1, -1):
        linha = antes[n].strip()
        m = _CAP.match(linha)
        if not m or not linha:
            continue
        cabecalho = re.match(r"^CAP[IÍ]T?ULO\b", linha) or m.group(2) == ""  # "CAPITULO X" ou só "X"
        if not cabecalho:
            continue
        titulo = m.group(2).strip()
        if not titulo:  # título na linha seguinte (não vazia)
            titulo = next((l.strip() for l in antes[n + 1:n + 4] if l.strip()), "")
            if titulo.endswith((".", ",", ";")) or titulo[:1].islower():
                titulo = ""
        if len(titulo) > 40:
            titulo = ""
        return f"cap. {m.group(1)}" + (f" ({titulo})" if titulo else "")
    return ""
