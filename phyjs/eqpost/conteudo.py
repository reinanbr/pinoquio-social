"""Modelo e carregamento dos roteiros (YAML).

Tipos (formato do vídeo):
  prova     dedução passo a passo (equação que se transforma + nota + diagrama)
  historia  linha do tempo com contador de ano
  conceito  explicação em blocos (como a história, sem anos)
  noticia   informe/boletim (o "ano" vira data: ano_texto: "DEC 13")
  equacao   equação do dia: cada símbolo destacado e explicado (simbolos) + exemplo numérico

Desenho do céu: `ceu:` num capítulo mostra uma carta celeste real naquele bloco (ver
eqpost/carta_ceu.py); `ceu:` no roteiro escolhe a região do céu do fundo (só astronomia).

Categoria (assunto): vem do campo 'categoria' ou da pasta (conteudo/<categoria>/arquivo.yaml).

Idioma: o roteiro base (arquivo.yaml) é em inglês, a não ser que declare `idioma: pt` (roteiros
escritos direto em português, sem original em inglês). A tradução fica ao lado, com o código do
idioma antes da extensão (arquivo.pt.yaml), completa e com o mesmo id. Com `idioma: pt` no
config.yaml, a tradução substitui o original; sem ela, o item fica com idioma "en" e o
`./eq hoje` se recusa a gerá-lo.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import yaml

from eqpost.config import RAIZ

IDIOMA_BASE = "en"

PASTA_CONTEUDO = RAIZ / "conteudo"
TIPOS = ("prova", "historia", "conceito", "noticia", "equacao")
TIPOS_NARRATIVOS = ("historia", "conceito", "noticia")
TRANSICOES = ("transformar", "reescrever", "substituir")

CHAVES_ITEM = {
    "id", "tipo", "categoria", "ordem", "titulo", "gancho", "fala_gancho", "equacao", "tags", "legenda",
    "diagrama", "passos", "capitulos", "personagem", "ano", "assinatura", "curiosidade", "fontes",
    "selo", "conclusao", "rotulo_final", "ceu", "simbolos", "exemplo", "idioma", "estilo", "trilha", "curiosidades",
}
CHAVES_PASSO = {"tex", "nota", "fala", "etapa", "transicao"}
CHAVES_CAPITULO = {"texto", "ano", "ano_texto", "tex", "fala", "etapa", "ceu"}
CHAVES_SIMBOLO = {"tex", "nome", "texto", "unidade", "ocorrencia", "cor", "fala"}
CORES_SIMBOLO = ("secundaria", "destaque", "verde", "primaria", "texto")


class ErroConteudo(Exception):
    pass


@dataclass
class Passo:
    tex: str | list[str] | None = None
    nota: str = ""
    fala: str | None = None
    etapa: str | None = None
    transicao: str = "transformar"


@dataclass
class Capitulo:
    texto: str
    ano: int | None = None
    ano_texto: str | None = None
    tex: str | list[str] | None = None
    fala: str | None = None
    etapa: str | None = None
    ceu: dict | None = None


@dataclass
class Simbolo:
    """Um símbolo da equação do dia: o trecho do TeX (`tex`) que é destacado na equação inteira."""
    tex: str
    nome: str
    texto: str
    unidade: str | None = None      # TeX, ex.: '\\mathrm{kg}'
    ocorrencia: int = 1             # qual ocorrência de `tex` na equação (1 = a primeira)
    cor: str | None = None          # secundaria | destaque | verde | primaria | texto (padrão: rodízio)
    fala: str | None = None


@dataclass
class Item:
    id: str
    tipo: str
    titulo: str
    gancho: str
    arquivo: Path | None
    equacao: str = ""
    categoria: str = "geral"
    ordem: int = 999
    fala_gancho: str | None = None
    tags: list[str] = field(default_factory=list)
    legenda: str = ""
    diagrama: str | None = None
    passos: list[Passo] = field(default_factory=list)
    capitulos: list[Capitulo] = field(default_factory=list)
    personagem: str | None = None
    ano: int | None = None
    assinatura: str | None = None
    curiosidade: str | None = None
    curiosidades: list[str] = field(default_factory=list)   # mais curiosidades, depois da `curiosidade`
    fontes: list[str] = field(default_factory=list)
    selo: str | None = None
    conclusao: str | None = None
    rotulo_final: str | None = None
    ceu: dict | None = None
    simbolos: list[Simbolo] = field(default_factory=list)
    exemplo: list[Passo] = field(default_factory=list)
    idioma: str = IDIOMA_BASE
    estilo: str | None = None   # fixa o visual deste roteiro (eqpost/estilos.py); None = rodízio
    trilha: str | None = None   # fixa a faixa de music/ (nome do arquivo ou título); None = rodízio

    def lista_curiosidades(self) -> list[str]:
        """`curiosidade` + `curiosidades`, na ordem em que aparecem no vídeo."""
        return ([self.curiosidade] if self.curiosidade else []) + list(self.curiosidades)

    def credito(self, cfg: dict | None = None) -> str | None:
        """Linha de crédito da tela final, ex.: 'Albert Einstein · 1905'."""
        from eqpost.textos import formatar_ano
        if self.assinatura:
            return self.assinatura
        partes = [p for p in (self.personagem, formatar_ano(self.ano, cfg)) if p]
        return " · ".join(partes) or None


def _texto_limpo(s) -> str:
    return " ".join(str(s).split()) if s is not None else ""


def _tex(valor, onde: str, erros: list[str]):
    if valor is None:
        return None
    if isinstance(valor, list):
        if not all(isinstance(v, str) and v.strip() for v in valor):
            erros.append(f"{onde}: 'tex' em lista deve conter apenas textos não vazios")
        return [str(v).strip() for v in valor]
    return str(valor).strip()


def _avisar_chaves(dados: dict, validas: set, onde: str, erros: list[str]):
    for chave in dados:
        if chave not in validas:
            erros.append(f"{onde}: chave desconhecida '{chave}' (válidas: {', '.join(sorted(validas))})")


def de_dict(dados: dict, nome: str = "<gerado>", arq: Path | None = None, categoria: str = "geral") -> Item:
    erros: list[str] = []
    _avisar_chaves(dados, CHAVES_ITEM, nome, erros)
    tipo = dados.get("tipo")
    if tipo not in TIPOS:
        erros.append(f"{nome}: 'tipo' deve ser um de {TIPOS} (recebido: {tipo!r})")
    for obrig in ("titulo", "gancho"):
        if not dados.get(obrig):
            erros.append(f"{nome}: campo obrigatório '{obrig}' ausente")
    if tipo in ("prova", "historia", "equacao") and not dados.get("equacao"):
        erros.append(f"{nome}: campo obrigatório 'equacao' ausente")

    passos = _passos(dados.get("passos"), f"{nome} passo", erros)
    exemplo = _passos(dados.get("exemplo"), f"{nome} exemplo", erros)

    simbolos: list[Simbolo] = []
    for i, sb in enumerate(dados.get("simbolos") or [], 1):
        onde = f"{nome} símbolo {i}"
        if not isinstance(sb, dict):
            erros.append(f"{onde}: deve ser um mapeamento (tex, nome, texto…)")
            continue
        _avisar_chaves(sb, CHAVES_SIMBOLO, onde, erros)
        for obrig in ("tex", "nome", "texto"):
            if not sb.get(obrig):
                erros.append(f"{onde}: campo obrigatório '{obrig}' ausente")
        if sb.get("cor") is not None and sb["cor"] not in CORES_SIMBOLO:
            erros.append(f"{onde}: cor deve ser uma de {CORES_SIMBOLO}")
        oc = sb.get("ocorrencia", 1)
        if not isinstance(oc, int) or oc < 1:
            erros.append(f"{onde}: 'ocorrencia' deve ser inteiro ≥ 1")
            oc = 1
        simbolos.append(Simbolo(
            tex=str(sb.get("tex") or "").strip(), nome=_texto_limpo(sb.get("nome")),
            texto=_texto_limpo(sb.get("texto")),
            unidade=str(sb["unidade"]).strip() if sb.get("unidade") is not None else None,
            ocorrencia=oc, cor=sb.get("cor"), fala=_texto_limpo(sb.get("fala")) or None,
        ))

    capitulos: list[Capitulo] = []
    for i, c in enumerate(dados.get("capitulos") or [], 1):
        onde = f"{nome} capítulo {i}"
        if not isinstance(c, dict):
            erros.append(f"{onde}: deve ser um mapeamento")
            continue
        _avisar_chaves(c, CHAVES_CAPITULO, onde, erros)
        if not c.get("texto"):
            erros.append(f"{onde}: campo 'texto' obrigatório")
        ano = c.get("ano")
        if ano is not None and not isinstance(ano, int):
            erros.append(f"{onde}: 'ano' deve ser inteiro (negativo = a.C.); use 'ano_texto' para textos livres")
            ano = None
        ceu = c.get("ceu")
        if ceu is not None and not isinstance(ceu, dict):
            erros.append(f"{onde}: 'ceu' deve ser um mapeamento (centro, campo, marcar…)")
            ceu = None
        if ceu and (c.get("tex") or c.get("etapa")):
            erros.append(f"{onde}: use 'ceu' OU 'tex'/'etapa' no mesmo capítulo (ocupam o mesmo espaço)")
        capitulos.append(Capitulo(
            texto=_texto_limpo(c.get("texto")), ano=ano,
            ano_texto=str(c["ano_texto"]) if c.get("ano_texto") is not None else None,
            tex=_tex(c.get("tex"), onde, erros), fala=_texto_limpo(c.get("fala")) or None,
            etapa=c.get("etapa"), ceu=ceu,
        ))

    if tipo == "prova" and not passos:
        erros.append(f"{nome}: uma prova precisa de 'passos'")
    if tipo in TIPOS_NARRATIVOS and not capitulos:
        erros.append(f"{nome}: um item do tipo '{tipo}' precisa de 'capitulos'")
    if tipo == "equacao" and not simbolos:
        erros.append(f"{nome}: uma equação do dia precisa de 'simbolos'")
    if tipo != "equacao" and (simbolos or exemplo):
        erros.append(f"{nome}: 'simbolos' e 'exemplo' só valem para o tipo 'equacao'")
    if dados.get("ceu") is not None and not isinstance(dados.get("ceu"), dict):
        erros.append(f"{nome}: 'ceu' deve ser um mapeamento (ex.: ceu: {{centro: Cyg}})")
    if erros:
        raise ErroConteudo("\n".join(erros))

    return Item(
        id=str(dados.get("id") or (arq.stem if arq else "item")), tipo=tipo,
        categoria=str(dados.get("categoria") or categoria),
        titulo=_texto_limpo(dados["titulo"]), gancho=_texto_limpo(dados["gancho"]),
        equacao=str(dados.get("equacao") or "").strip(), arquivo=arq,
        ordem=int(dados.get("ordem", 999)), fala_gancho=_texto_limpo(dados.get("fala_gancho")) or None,
        tags=[str(t) for t in dados.get("tags") or []], legenda=_texto_limpo(dados.get("legenda")),
        diagrama=dados.get("diagrama"), passos=passos, capitulos=capitulos,
        personagem=dados.get("personagem"), ano=dados.get("ano"), assinatura=dados.get("assinatura"),
        curiosidade=_texto_limpo(dados.get("curiosidade")) or None,
        curiosidades=[_texto_limpo(c) for c in dados.get("curiosidades") or [] if _texto_limpo(c)],
        fontes=[str(f) for f in dados.get("fontes") or []],
        selo=dados.get("selo"), conclusao=dados.get("conclusao"), rotulo_final=dados.get("rotulo_final"),
        ceu=dados.get("ceu") if isinstance(dados.get("ceu"), dict) else None,
        simbolos=simbolos, exemplo=exemplo, idioma=str(dados.get("idioma") or IDIOMA_BASE).lower(),
        estilo=dados.get("estilo") or None, trilha=dados.get("trilha") or None,
    )


def _passos(lista, prefixo: str, erros: list[str]) -> list[Passo]:
    passos: list[Passo] = []
    for i, p in enumerate(lista or [], 1):
        onde = f"{prefixo} {i}"
        if not isinstance(p, dict):
            erros.append(f"{onde}: deve ser um mapeamento")
            continue
        _avisar_chaves(p, CHAVES_PASSO, onde, erros)
        trans = p.get("transicao", "transformar")
        if trans not in TRANSICOES:
            erros.append(f"{onde}: transicao deve ser um de {TRANSICOES}")
        if not p.get("tex") and not p.get("nota") and not p.get("etapa"):
            erros.append(f"{onde}: precisa de pelo menos 'tex', 'nota' ou 'etapa'")
        passos.append(Passo(
            tex=_tex(p.get("tex"), onde, erros), nota=_texto_limpo(p.get("nota")),
            fala=_texto_limpo(p.get("fala")) or None, etapa=p.get("etapa"), transicao=trans,
        ))
    return passos


def carregar_arquivo(arq: Path) -> Item:
    try:
        dados = yaml.safe_load(arq.read_text(encoding="utf-8")) or {}
    except yaml.YAMLError as e:
        raise ErroConteudo(f"{arq.name}: YAML inválido: {e}") from e
    if not isinstance(dados, dict):
        raise ErroConteudo(f"{arq.name}: o arquivo deve ser um mapeamento YAML")
    categoria = arq.parent.name if arq.parent != PASTA_CONTEUDO else "geral"
    return de_dict(dados, arq.name, arq, categoria)


def idioma_do_arquivo(arq: Path) -> str | None:
    """'pt' para arquivo.pt.yaml; None para o roteiro base (arquivo.yaml)."""
    partes = arq.name.split(".")
    if len(partes) == 3 and 2 <= len(partes[1]) <= 5 and partes[1].replace("-", "").isalpha():
        return partes[1].lower()
    return None


def traducao(arq: Path, idioma: str) -> Path | None:
    """Arquivo traduzido ao lado do roteiro base, se existir."""
    if idioma == IDIOMA_BASE:
        return None
    for ext in (".yaml", ".yml"):
        alvo = arq.with_name(f"{arq.stem}.{idioma}{ext}")
        if alvo.exists():
            return alvo
    return None


def _idioma_padrao() -> str:
    from eqpost.config import carregar
    return carregar().get("idioma", IDIOMA_BASE)


def carregar_todos(pasta: Path = PASTA_CONTEUDO, idioma: str | None = None) -> list[Item]:
    """Carrega todos os .yaml (arquivos começando com '_' são modelos e são ignorados), cada um
    no idioma pedido (padrão: o do config.yaml) quando houver tradução."""
    idioma = (idioma or _idioma_padrao()).lower()
    itens, erros, vistos = [], [], {}
    for base in sorted(pasta.rglob("*.y*ml")):
        if base.name.startswith("_") or idioma_do_arquivo(base):
            continue
        arq = traducao(base, idioma) or base
        try:
            item = carregar_arquivo(arq)
        except ErroConteudo as e:
            erros.append(str(e))
            continue
        if arq != base:
            item.idioma = idioma
            try:
                id_base = carregar_arquivo(base).id
            except ErroConteudo:
                id_base = item.id
            if id_base != item.id:
                erros.append(f"{arq.name}: id '{item.id}' diferente do original {base.name} ('{id_base}')")
                continue
        if item.id in vistos:
            erros.append(f"{arq.name}: id '{item.id}' duplicado (já usado em {vistos[item.id].name})")
            continue
        vistos[item.id] = arq
        itens.append(item)
    if erros:
        raise ErroConteudo("\n".join(erros))
    return sorted(itens, key=lambda i: (i.categoria, i.ordem, i.id))


def por_id(itens: list[Item], item_id: str) -> Item:
    for item in itens:
        if item.id == item_id:
            return item
    raise ErroConteudo(f"item '{item_id}' não encontrado. Disponíveis: {', '.join(i.id for i in itens)}")
