from eqpost.cenas.equacao import CenaEquacao
from eqpost.cenas.historia import CenaHistoria
from eqpost.cenas.prova import CenaProva


def classe_cena(tipo: str):
    """prova → dedução passo a passo; equacao → equação do dia; historia/conceito/noticia → blocos."""
    return {"prova": CenaProva, "equacao": CenaEquacao}.get(tipo, CenaHistoria)
