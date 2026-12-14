"""Narração TTS opcional (edge-tts, vozes neurais pt-BR). Tudo fica em cache por texto."""
from __future__ import annotations

import asyncio
import hashlib
import json
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

from eqpost.config import CACHE
from eqpost.estilo import sem_marcas

TROCAS = {
    "en": [
        (r"(\w)²", r"\1 squared"), (r"(\w)³", r"\1 cubed"), ("√", "the square root of "), ("π", "pi"),
        ("×", " times "), ("÷", " divided by "), ("≠", " is not equal to "), ("≈", " approximately "),
        ("Ψ", "psi"), ("ħ", "h-bar"), ("Σ", "sigma"), ("±", " plus or minus "), ("−", " minus "),
        (r"\bBC\b", "B.C."), (r"\s=\s", " equals "), ("…", "..."), ("°", " degrees"),
        ("~", " about "), (r"(\d)\s?–\s?(\d)", r"\1 to \2"), ("/hour", " per hour"), (" · ", ", "),
    ],
    "pt": [
        (r"(\w)²", r"\1 ao quadrado"), (r"(\w)³", r"\1 ao cubo"), ("√", "raiz de "), ("π", "pi"),
        ("×", " vezes "), ("÷", " dividido por "), ("≠", " diferente de "), ("≈", " aproximadamente "),
        ("Ψ", "psi"), ("ħ", "agá cortado"), ("Σ", "sigma"), ("±", " mais ou menos "),
        (r"\ba\.C\.", "antes de Cristo"), (r"\bd\.C\.", "depois de Cristo"), ("−", " menos "),
        (r"\s=\s", " igual a "), ("…", "..."), ("°", " graus"),
        ("~", " cerca de "), (r"(\d)\s?–\s?(\d)", r"\1 a \2"), ("/hora", " por hora"), (" · ", ", "),
    ],
}


def para_fala(texto: str, idioma: str = "en") -> str:
    s = sem_marcas(texto)
    for padrao, troca in TROCAS.get(idioma, TROCAS["en"]):
        s = re.sub(padrao, troca, s)
    return re.sub(r"\s+", " ", s).strip()


def duracao_audio(arq: Path) -> float:
    saida = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "json", str(arq)],
        capture_output=True, text=True, check=True,
    )
    return float(json.loads(saida.stdout)["format"]["duration"])


@dataclass
class Audio:
    caminho: Path
    duracao: float


class Narrador:
    def __init__(self, cfg: dict):
        a = cfg["audio"]
        self.idioma = cfg.get("idioma", "en")
        self.voz = a.get("voz", "en-US-AndrewNeural")
        self.taxa = a.get("velocidade_voz", "+0%")
        self.pasta = CACHE / "tts"
        self.ativo = bool(a.get("narracao"))
        self.erro: str | None = None
        if self.ativo:
            try:
                import edge_tts  # noqa: F401
            except ImportError:
                self.ativo = False
                self.erro = "edge-tts não instalado (pip install edge-tts)"

    def obter(self, texto: str) -> Audio | None:
        if not self.ativo or not texto:
            return None
        fala = para_fala(texto, self.idioma)
        chave = hashlib.sha1(f"{self.voz}|{self.taxa}|{fala}".encode()).hexdigest()[:16]
        arq = self.pasta / f"{chave}.mp3"
        if not arq.exists():
            self.pasta.mkdir(parents=True, exist_ok=True)
            try:
                import edge_tts
                asyncio.run(edge_tts.Communicate(fala, self.voz, rate=self.taxa).save(str(arq)))
            except Exception as e:  # sem internet, serviço fora do ar...
                arq.unlink(missing_ok=True)
                self.ativo = False
                self.erro = f"falha na narração ({e}); seguindo sem voz"
                print(f"[aviso] {self.erro}")
                return None
        return Audio(arq, duracao_audio(arq))
