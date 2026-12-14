"""As músicas mais tocadas no mundo, em trechos de 30 s, para a trilha dos vídeos.

Fonte: a playlist "Top Worldwide" do Deezer (as 100 mais tocadas no mundo, atualizada pelo
próprio Deezer), lida pela API pública dele, que não pede chave nem login. Para cada faixa a
API dá um trecho oficial de 30 s em MP3; o vídeo usa um pedaço de menos de 30 s desse trecho
e, se for longo, emenda outra música (veja video_curto.py).

Os trechos ficam em musicas/top/<id>.mp3 e a lista (posição, título, artista, link) em
musicas/top/faixas.json. A lista é baixada de novo quando tem mais de 7 dias, ou com
--atualizar-musicas; sem internet, fica valendo a última baixada.

Atenção: são músicas com direitos autorais. O TikTok, o YouTube e o Kwai reconhecem a
música no vídeo enviado e podem silenciá-lo, limitar o alcance ou repassar a monetização
ao dono dos direitos. Para usar só músicas livres, rode com --musicas-locais.
"""
import json
import os
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path

PLAYLIST_TOP_MUNDO = 3155776842  # "Top Worldwide", da Deezer Charts
URL_FAIXAS = "https://api.deezer.com/playlist/{playlist}/tracks?limit=100"
FONTE = "Deezer, playlist Top Worldwide"
VALIDADE = timedelta(days=7)
CABECALHO = {"User-Agent": "Mozilla/5.0"}
MIN_BYTES = 50_000  # um trecho de 30 s tem ~480 kB; menos que isso não é um trecho válido


def _baixar(url: str, timeout: float = 30) -> bytes:
    req = urllib.request.Request(url, headers=CABECALHO)
    with urllib.request.urlopen(req, timeout=timeout) as resposta:
        return resposta.read()


def _gravar(caminho: Path, conteudo: bytes) -> None:
    tmp = caminho.with_name(caminho.name + ".tmp")
    tmp.write_bytes(conteudo)
    os.replace(tmp, caminho)


def _ler_lista(arquivo: Path):
    try:
        return json.loads(arquivo.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return None


def _musicas(lista: dict, pasta: Path) -> list:
    return [{**f, "arquivo": str(pasta / f["arquivo"])}
            for f in lista["faixas"] if (pasta / f["arquivo"]).is_file()]


def carregar(pasta: Path, atualizar: bool = False) -> list:
    """Músicas mais tocadas no mundo, como [{"arquivo", "titulo", "artista", "link", "posicao"}].

    Devolve [] se não conseguir baixar a lista e não houver nenhuma baixada antes."""
    lista = _ler_lista(pasta / "faixas.json")
    if lista and not atualizar:
        idade = datetime.now().astimezone() - datetime.fromisoformat(lista["atualizado_em"])
        if idade < VALIDADE:
            return _musicas(lista, pasta)
    try:
        return _musicas(_baixar_lista(pasta), pasta)
    except (OSError, ValueError, KeyError) as e:
        if lista:
            print(f"Não deu para atualizar as músicas mais tocadas ({e}); "
                  f"usando a lista de {lista['atualizado_em'][:10]}.")
            return _musicas(lista, pasta)
        print(f"Não deu para baixar as músicas mais tocadas ({e}).")
        return []


def _baixar_lista(pasta: Path) -> dict:
    print(f"Baixando as músicas mais tocadas no mundo ({FONTE})...")
    dados = json.loads(_baixar(URL_FAIXAS.format(playlist=PLAYLIST_TOP_MUNDO)))
    if "error" in dados:
        raise ValueError(dados["error"].get("message", "erro da API do Deezer"))
    pasta.mkdir(parents=True, exist_ok=True)
    faixas = []
    for posicao, t in enumerate(dados.get("data", []), start=1):
        if not t.get("preview"):
            continue  # faixa sem trecho liberado
        nome = f"{int(t['id'])}.mp3"
        destino = pasta / nome
        if not destino.is_file() or destino.stat().st_size < MIN_BYTES:
            try:
                conteudo = _baixar(t["preview"])
            except OSError as e:
                print(f"  não baixou '{t.get('title')}': {e}")
                continue
            if len(conteudo) < MIN_BYTES or not (conteudo[:3] == b"ID3" or conteudo[0] == 0xFF):
                continue
            _gravar(destino, conteudo)
        faixas.append({"posicao": posicao, "titulo": t.get("title", ""),
                       "artista": t.get("artist", {}).get("name", ""), "link": t.get("link"),
                       "arquivo": nome})
    if not faixas:
        raise ValueError("nenhuma faixa com trecho disponível")
    lista = {"atualizado_em": datetime.now().astimezone().isoformat(timespec="seconds"),
             "fonte": FONTE, "faixas": faixas}
    _gravar(pasta / "faixas.json", json.dumps(lista, ensure_ascii=False, indent=2).encode())
    atuais = {f["arquivo"] for f in faixas}
    for velho in pasta.glob("*.mp3"):  # músicas que saíram do ranking
        if velho.name not in atuais:
            velho.unlink()
    print(f"  {len(faixas)} músicas prontas em {pasta}/")
    return lista
