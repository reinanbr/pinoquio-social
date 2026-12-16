"""Carrega config.yaml mesclando com valores padrão.

Coisas pessoais (PIN do celular, contas de cada rede, número de série) ficam no `.env` da raiz do
Pinóquio Social, fora do git; os YAML as citam como `${NOME}`. `${PINOQUIO}` é a raiz do projeto
(descoberta sozinha), para nenhum caminho depender da pasta de quem instalou."""
from __future__ import annotations

import copy
import os
import re
from pathlib import Path

import yaml

RAIZ = Path(__file__).resolve().parent.parent      # phyjs/ (o publicador eqpost mora aqui)
PROJETO = RAIZ.parent                               # raiz do Pinóquio Social
CACHE = RAIZ / ".cache"
ARQ_ENV = PROJETO / ".env"
_VAR = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}")


def carregar_env(arq: Path = ARQ_ENV) -> None:
    """Lê o .env (linhas NOME=valor; # comenta) para os.environ, sem sobrescrever o que já existe."""
    os.environ.setdefault("PINOQUIO", str(PROJETO))
    if not arq.exists():
        return
    for linha in arq.read_text(encoding="utf-8").splitlines():
        linha = linha.strip()
        if not linha or linha.startswith("#") or "=" not in linha:
            continue
        nome, _, valor = linha.partition("=")
        valor = valor.strip()
        if len(valor) >= 2 and valor[0] == valor[-1] and valor[0] in "\"'":
            valor = valor[1:-1]
        else:   # comentário no fim da linha: NOME=valor   # explicação
            valor = re.split(r"\s#|^#", valor, maxsplit=1)[0].strip()
        os.environ.setdefault(nome.strip(), valor)


def expandir(obj):
    """Troca ${NOME} pelo valor do ambiente (.env) em todas as strings de um YAML carregado.
    Um ${NOME} que não existe vira texto vazio, e o aviso diz qual falta."""
    if isinstance(obj, dict):
        return {k: expandir(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [expandir(v) for v in obj]
    if isinstance(obj, str) and "${" in obj:
        def troca(m):
            if m.group(1) not in os.environ:
                print(f"⚠ {m.group(1)} não está no .env (veja .env.example)")
            return os.environ.get(m.group(1), "")
        return _VAR.sub(troca, obj)
    return obj

PADRAO: dict = {
    "idioma": "en",
    "canal": {"nome": "Channel", "site": "", "cta": "Follow for one equation a day"},
    "video": {
        "largura": 1080, "altura": 1920, "fps": 30, "duracao_max": 60,
        "velocidade_leitura": 3.0, "pausa_minima": 1.6, "barra_progresso": True,
    },
    "tema": {
        "fonte": "Adwaita Sans", "fonte_arquivo": None,
        "fundo": "#0B1020", "grade": "#1B2A4A", "texto": "#F1F5F9", "texto_suave": "#94A3B8",
        "primaria": "#FFD166", "secundaria": "#4CC9F0", "destaque": "#EF476F", "verde": "#06D6A0",
    },
    "formulas": {"motor": "auto"},
    "audio": {
        "musica_dir": "assets/musica", "volume_musica": 0.12, "narracao": False,
        "voz": "en-US-AndrewNeural", "velocidade_voz": "+5%",
    },
    "categorias": {},
    "agenda": {"posts": None, "informe_semanal": None, "reciclar": False, "aviso_fila": 5},
    "saida": {"pasta": "saida", "qualidade_padrao": "alta"},
    "plataformas": {},
    "publicacao": {
        "serial": None, "redes": {},
        "vpn": {"exigir": True, "paises_bloqueados": ["BR"], "pais_local": None},
        "pausa_entre_apps": [20, 60], "aquecimento": [2, 4], "espera_envio": 60, "max_tentativas": 3,
        "pasta_no_celular": "/storage/emulated/0/Movies/phyjs",
    },
}


def _mesclar(base: dict, extra: dict) -> dict:
    for chave, valor in extra.items():
        if isinstance(valor, dict) and isinstance(base.get(chave), dict):
            _mesclar(base[chave], valor)
        else:
            base[chave] = valor
    return base


def carregar(caminho: str | Path | None = None) -> dict:
    carregar_env()
    cfg = copy.deepcopy(PADRAO)
    arq = Path(caminho) if caminho else RAIZ / "config.yaml"
    if arq.exists():
        _mesclar(cfg, expandir(yaml.safe_load(arq.read_text(encoding="utf-8")) or {}))
    return cfg


def marca_canal(cfg: dict) -> str:
    """Como o canal é referenciado no vídeo e nas legendas: o site (sem @)."""
    c = cfg["canal"]
    return (c.get("site") or c.get("nome") or "").strip()


def url_canal(cfg: dict) -> str:
    """Endereço clicável (YouTube): https:// + site."""
    site = marca_canal(cfg)
    return site if site.startswith("http") or "." not in site else f"https://{site}"


def resolver(rel: str | Path) -> Path:
    """Caminho relativo à raiz do projeto (ou absoluto, se já for)."""
    p = Path(rel)
    return p if p.is_absolute() else RAIZ / p
