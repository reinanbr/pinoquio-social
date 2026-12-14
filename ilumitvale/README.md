# ilumitvale

Dois posts por dia, em português (pt-BR), em vídeo vertical (1080x1920), publicados pelo
celular com o mesmo publicador e piloto automático das outras marcas (`eqpost`, em
`phyjs`):

| Post | O que é | Fonte |
|---|---|---|
| `citacao` | citação do dia, linha a linha, com autor e obra | Projeto Gutenberg (conferida letra por letra no texto da obra) e Wikiquote em português |
| `arte` | arte do dia: a obra emoldurada na parede, com a etiqueta do museu, e um passeio por um detalhe | The Metropolitan Museum of Art, Open Access (domínio público, CC0) |

Nada é inventado: a citação só entra com fonte, e a obra só com os dados do museu.

## Comandos

```bash
python3 -m ilumitvale conferir               # cada citação do citacoes.yaml está no texto da obra?
python3 -m ilumitvale wikiquote              # baixa/atualiza as citações do Wikiquote (fontes/wikiquote/)
python3 -m ilumitvale arte                   # baixa/atualiza o catálogo do Met (fontes/arte/met.json)
python3 -m ilumitvale fila                   # visuais dos próximos dias e o tamanho das filas
python3 -m ilumitvale pacote --post citacao  # gera o post de hoje em saida/<data>_citacao/
python3 -m ilumitvale pacote --post arte --data 2026-12-20 --estilo verde --forcar
```

A mesma data sempre dá o mesmo post (fica anotado em `usados.json`), e nada se repete.

## Citações

- **Gutenberg** (`citacoes.yaml`): escolhidas à mão em obras de domínio público (Machado, Eça,
  Camões, José de Alencar, Almeida Garrett, Lima Barreto, Raul Pompeia), na grafia da edição digitalizada.
  `ilumitvale/fontes.py` tem os livros (`fontes/gutenberg/pg<id>.txt`), confere a frase
  e acha sozinho o capítulo, o conto, a estância ou a entrada do diário. Um trecho que começa no
  meio de uma frase aparece com "…" na frente.
- **Wikiquote** (`ilumitvale/wikiquote.py`): só citações com obra/fonte indicada na página,
  fora das seções de atribuídas, disputadas e "sobre". Cada arquivo em `fontes/wikiquote/` guarda a
  revisão da página. Na fila entram só as curtas (até ~210 caracteres), sem marcação de wiki
  e sem temas que pedem contexto. A legenda credita o Wikiquote (CC BY-SA) com o link.
- Os dias alternam as duas fontes.

## Arte

- Destaques do Met (`isHighlight`) em domínio público com imagem: pinturas europeias e
  americanas, Coleção Lehman e pintura asiática.
- Título em português só quando o Wikidata tem um (a obra tem o número do Met, P3634). Sem
  isso fica o título do museu. Técnica, país e data são traduzidos por regras fixas
  (`ilumitvale/arte.py`), e o que não se traduz com segurança fica de fora.
- **Nus e temas violentos ficam fora da fila** (TikTok e Instagram derrubam até pintura clássica):
  primeiro pelo título, depois pela imagem com o NudeNet (o do ambiente do `cminme`).

## Visual

Visuais de impressão em rodízio diário, sem a cara de vídeo feito por IA (fundo escuro com
brilho, roxo, ciano). Citação: papel, lousa, jornal, pergaminho, caderno, linho. Arte: paredes de
museu verde, gesso, bordô, azul, grafite, ocre. A fonte é a EB Garamond (OFL, em `assets/fontes/`).
A trilha é um trecho das músicas das outras marcas, com crédito na legenda.

## Publicação

`publicar.yaml` tem o bloco `marca` (posts `citacao` às 08:30 e `arte` às 19:30) e as contas.
**As contas ainda estão vazias e inativas**: quando existirem no celular, preencha `conta` e troque
`ativo` para `true`. O piloto (`eqpost-marca@ilumitvale.timer`, instalado por
`deploy/instalar.sh`, na raiz do projeto) passa então a gerar e publicar sozinho.

```bash
phyjs/eq --config ilumitvale/publicar.yaml piloto --status
```
