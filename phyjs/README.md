# eqpost — vídeos diários de ciência com Manim

Gera automaticamente **vídeos verticais (1080×1920, 9:16)** de matemática, física, astronomia e
métodos numéricos, prontos para **TikTok, Instagram Reels, X, Kwai e YouTube Shorts**: vídeo,
capa e legendas com hashtags para cada plataforma. O **conteúdo publicado é em português do
Brasil** desde 08/12/2026 (`idioma: pt` no `config.yaml`; antes era em inglês).

```
./eq hoje          # gera o vídeo de hoje → saida/AAAA-MM-DD_<id>/
./eq agenda        # o que sai em cada dia
./eq validar       # confere todos os roteiros
```

## O que sai em cada dia

```
saida/2026-12-07_pythagoras/
├── video.mp4        H.264 + AAC, faststart, barra de progresso no topo
├── capa.jpg         quadro com o resultado final (capa/thumbnail)
├── tiktok.txt       legenda + hashtags (limite de cada rede respeitado)
├── instagram.txt
├── x.txt            ≤ 280 caracteres
├── kwai.txt
├── youtube.txt      título (#shorts) + descrição com fontes + tags
└── legendas.json    tudo junto, para automações
```

## Formatos de vídeo (`tipo`)

| tipo | estrutura | exemplo |
|---|---|---|
| `prova` | gancho → equação que se transforma passo a passo + nota + diagrama → selo (Q.E.D.) | Pitágoras, Newton-Raphson, 3ª lei de Kepler |
| `historia` | gancho → linha do tempo com **contador de ano** → cartão final com curiosidade | E = mc², Maxwell, Schrödinger |
| `conceito` | gancho → blocos explicativos (+ fórmula/diagrama) → curiosidade | ano-luz, paralaxe, céu azul |
| `noticia` | manchete → blocos com **datas** grandes → dica | boletim *Sky This Week* |

## Assuntos (`categoria`) e rodízio

A pasta define a categoria: `conteudo/matematica/`, `conteudo/fisica/`, `conteudo/astronomia/`,
`conteudo/metodos_numericos/` (crie outras à vontade e adicione em `config.yaml → categorias`).

`agenda.sequencia` define o rodízio diário (categorias ou tipos). Dentro de cada categoria sai
primeiro o roteiro de menor `ordem` ainda não publicado. `agenda.yaml` fixa datas específicas.

### Boletim astronômico automático — *Sky This Week*

Todo domingo (`agenda.informe_semanal`) o sistema **calcula** o céu da semana e monta o vídeo:
fases da Lua (UTC), planetas visíveis ao anoitecer/madrugada (pela elongação ao Sol — vale no
mundo todo), aproximações Lua–planeta e picos de chuvas de meteoros (calendário IMO, com nota de
hemisfério e de interferência da Lua). Nada é inventado: posições vêm do PyEphem.

Cada bloco diz **quando olhar**, em hora local: a janela em que o astro fica a ≥ 10° de altura com o
céu escuro (Sol a −6°), calculada em 40°N, 0° e 30°S e resumida numa faixa só (vale para ~30°S–40°N),
mais a hora em que ele fica mais alto (igual em qualquer latitude). Ex.: *"Jupiter visible from
~10:30–11:45 PM until dawn, highest ~4:15 AM (local time)"*. Quando a diferença entre latitudes passa
de 1h30, mostra o horário da latitude mais favorecida + *"later farther south"*. A mesma informação
aparece numa linha amarela no alto da carta. Planetas: janela do meio da semana; Lua e meteoros: da
noite do evento. O instante exato das fases da Lua continua em UTC. Ajustes no topo de `eqpost/ceu.py`
(`LATS_REF`, `ALT_MIN`, `SOL_ESCURO`).

```
./eq ceu --data 2026-12-13            # só o texto
./eq ceu --data 2026-12-13 --render   # prévia do vídeo
```

Para **notícias** (descobertas, missões, eclipses) use `./eq novo noticia astronomia <id>`,
confira os fatos em fonte primária (NASA/ESA/IAU) e fixe a data em `agenda.yaml`.

## Comandos

| comando | o que faz |
|---|---|
| `./eq hoje [--data D] [--qualidade q] [--forcar]` | gera e registra o vídeo do dia |
| `./eq lote --dias 7` | gera vários dias (para agendar uma semana nas plataformas) |
| `./eq render <id…> \| todos [--qualidade q]` | prévia em `saida/previa/<id>` (padrão: baixa, rápido) |
| `./eq agenda [--dias 14]` | programação simulada |
| `./eq listar` | roteiros e onde já foram usados |
| `./eq validar [id…]` | estrutura, fórmulas, diagramas, tamanho dos textos, duração estimada |
| `./eq novo <tipo> <categoria> <id>` | novo roteiro a partir do modelo |
| `./eq ceu [--data D] [--render]` | boletim do céu |
| `./eq info` | diagnóstico (LaTeX, ffmpeg, narração, trilhas) |

Qualidades: `baixa` 540×960 (~3 min por vídeo nesta máquina), `media` 720p, `alta` 1080p.

## Escrevendo um roteiro

```yaml
# conteudo/matematica/pythagoras.yaml
id: pythagoras
tipo: prova
ordem: 1
titulo: The Pythagorean Theorem
gancho: You can prove Pythagoras *without any hard algebra*. Watch.   # *x* = destaque
equacao: 'a^2 + b^2 = c^2'
diagrama: pitagoras
tags: [pythagoras, geometry]
legenda: >
  Texto das legendas nas redes.
passos:
  - etapa: montar                                   # etapa do diagrama
    tex: '(a+b)^2 = c^2 + 4 \cdot \frac{ab}{2}'     # a equação se transforma de um passo ao outro
    nota: A square of side a + b holding 4 identical right triangles.
```

Modelos comentados: `conteudo/_modelo_*.yaml`. Rode sempre `./eq validar` depois de editar.

**Curiosidades** (desde 14/12/2026, "quanto mais curiosidades melhor"): além de `curiosidade:`, um
roteiro pode ter `curiosidades:` (lista). No fim do vídeo elas entram uma de cada vez, com o selo
"CURIOSIDADE 1/3, 2/3…", em qualquer tipo de vídeo (na prova, depois do C.Q.D.), e todas vão para as
legendas. Só fatos conferidos: datas, números e contas que dá para checar.

**Transições**: o bloco de informação que sai (texto, nota, cartão, fórmula) some *antes* de o
próximo entrar (`limpar()` em `eqpost/cenas/base.py`); nada fica um por cima do outro.

**Visual e trilha fixos**: `estilo: lousa` e `trilha: Mountains` (nome do arquivo ou título de
`music/`) num roteiro passam por cima do rodízio.

### Idioma dos roteiros

O roteiro base (`pythagoras.yaml`) é em inglês. A versão em português fica ao lado, com o
código do idioma antes da extensão (`pythagoras.pt.yaml`): cópia completa, **mesmo `id`**, mesmas
etapas e fórmulas, só os textos traduzidos (título, gancho, notas, legenda, tags, curiosidade…).
Com `idioma: pt`, a tradução substitui o original. Sem tradução, `./eq agenda` e `./eq validar`
marcam o item com ⚠ e o `./eq hoje` se recusa a gerá-lo (nada sai em inglês por engano).
O boletim do céu (`eqpost/ceu.py`) é gerado no idioma do config: em pt sai como *O Céu da Semana*, com horas em 24 h ("22h30"), datas "13 de dez." e vírgula decimal.

**Fórmulas**: TeX entre aspas simples. Sem LaTeX instalado o sistema usa o *mathtext* do
matplotlib (Computer Modern); com LaTeX (`latex` + `dvisvgm` no PATH) usa `MathTex` sozinho.
Para compatibilidade com os dois: `\mathrm{..}` em vez de `\text{..}`, e listas de `tex` para
empilhar linhas (em vez de `aligned`).

### Diagramas e etapas

| diagrama | etapas |
|---|---|
| `pitagoras` | montar, rearranjar, destacar |
| `gauss` | escada, copia, retangulo |
| `serie_geometrica` | quadrado, preencher, total |
| `circulo_unitario` | mostrar, girar |
| `quadrado_diagonal` | mostrar, destacar |
| `onda` (eletromagnética) | propagar |
| `newton_raphson` | curva, iterar, raiz |
| `monte_carlo_pi` | quadrado, sortear |
| `metodo_euler` | eixos, passos, exata, refinar |
| `trapezios` | curva, trapezios, refinar |
| `orbita` | orbita, forca, periodo |
| `paralaxe` | mostrar, angulo |
| `expansao` (Hubble) | galaxias, expandir |
| `corpo_negro` (Wien) | curvas, picos |

Todos têm também a etapa `sair`. Novos diagramas: subclasse de `Diagrama` em
`eqpost/diagramas_ciencia.py`, métodos `etapa_<nome>`, e registro em `EXTRAS`.

## Áudio

- **Trilha**: as faixas de `music/` (`audio.musica_dir`). Uma é sorteada por data e **cortada no
  tamanho do vídeo**: o trecho é escolhido pela sonoridade para **terminar onde a própria música
  encerra uma frase** (a queda logo depois de um clímax, ou o fim da faixa), nunca no meio do
  clímax, com 1,5 s do acorde soando antes do fim; prefere trechos cheios e sem introdução muda.
  Fade de entrada (1 s) e saída (2 s), normalizado a −16 LUFS. Para fixar o trecho,
  ponha `"inicio": 95` (segundos) na faixa em `music/creditos.json`.
  O crédito ("Música: "Detach", de Hans Zimmer (Interstellar)") vai nas legendas sozinho, lido de
  `creditos.json` ou do nome do arquivo (`Autor - Título.m4a`).
  Cortar **não** impede a detecção de direitos autorais (Content ID etc.): o comum é o áudio ser
  silenciado ou o vídeo ser reivindicado. No TikTok a mesma faixa é escolhida na biblioteca de sons
  licenciada do app (`publicacao.trilhas`); se ela não for achada, nada é publicado e dá para subir
  a versão com a trilha embutida com `./eq publicar --redes tiktok --trilha-embutida`.
  As faixas livres de Kevin MacLeod (CC BY 4.0) continuam em `assets/musica/`.
- **Narração** (opcional): `pip install edge-tts` e `audio.narracao: true`. Voz neural
  (`pt-BR-AntonioNeural`; em inglês, `en-US-AndrewNeural`); o ritmo do vídeo passa a seguir a duração da fala. Símbolos são
  lidos por extenso ("p squared", "the square root of 2"). Use `fala:` num passo para controlar
  exatamente o que é dito.

## Visual: rodízio de estilos

Cada post sai com uma cara diferente do anterior (`eqpost/estilos.py`, `estilos` no `config.yaml`),
alternando fundo claro e escuro, na ordem de publicação:

| estilo | fundo | selo | fonte |
|---|---|---|---|
| `papel` | folha de caderno creme, pauta azul, margem vermelha | faixa | serifada |
| `lousa` | quadro-negro verde, cores de giz, moldura de madeira | contorno | sem serifa |
| `mostarda` | pôster suíço amarelo, círculo e barra chapados | faixa | sem serifa |
| `planta` | planta técnica azul com papel milimetrado | colchetes | sem serifa |
| `jornal` | papel-jornal, fios de coluna, preto + um vermelho | faixa | serifada |
| `cafe` | marrom-escuro com curvas de nível de mapa | contorno | sem serifa |

Foram escolhidos para **não** parecer vídeo feito por IA. O típico (pesquisa de 13/12/2026) é o
visual 3Blue1Brown (fundo escuro, amarelo/azul) ou o "padrão de IA" de interface: fundo quase
preto com brilho ciano, degradê roxo→azul, fonte Inter e halos. Nada disso entra no rodízio.
Astronomia (céu estrelado ao fundo) usa só os escuros. O visual antigo continua como `noturno`
(fora do rodízio). Um roteiro pode fixar o seu com `estilo: jornal`. Prévia:
`./eq render <id> --estilo cafe`.

## Piloto automático (PC ligado em casa)

`./eq piloto` faz uma rodada: publica o post mais antigo que já passou da hora e ainda não saiu
em todas as redes, gerando-o antes se preciso. Sem nada vencido, gera com antecedência os posts de
hoje e amanhã. **São 3 vídeos por dia por marca** (14/12/2026): um vídeo novo só sai no próprio dia
(`atraso_novos_dias: 0`); de dias anteriores, o piloto só completa as redes que faltaram num vídeo
que já saiu em alguma (até `atraso_max_dias`). Ajustes em `automacao` no `config.yaml`:
horários de cada post (09:00, 12:30, 18:30 e o boletim de domingo às 21:00), janela do dia
(07:30–23:30), intervalo mínimo entre posts (20 min) e os dois limites de atraso.

Antes de pegar o celular, todo pacote passa pelo verificador (`eqpost/verificar.py`, também
`./eq verificar`): vídeo que não abre ou incompleto, conteúdo nas faixas que o celular corta ou
embaixo dos botões, imagens do pacote truncadas/transparentes/com faixa vazia. Reprovado vai para
`saida/.reprovados/`, é refeito uma vez e conferido de novo; se falhar outra vez, não sobe.
O gpcvsf (`gpcvsf`) tem o seu piloto (10:30, 15:30, 20:00). As duas marcas dividem o
celular pela mesma trava: quando um publica, o outro espera a próxima rodada.

```bash
../deploy/instalar.sh         # liga os timers do systemd (usuário, sem sudo) de todas as marcas
./eq piloto --status          # o que está na fila agora
tail -f saida/piloto.log      # o que o piloto fez
systemctl --user list-timers  # quando roda de novo
```

VPN: `./eq vpn` mostra o estado (app, Android e país de saída); `./eq vpn ligar` / `./eq vpn desligar`
usam o app eEagle VPN do celular (caminho gravado com o usuário em 14/12/2026). Antes de publicar,
se a VPN estiver desligada, o robô liga pelo app (`publicacao.vpn.religar: false` desativa).

Timers: `eqpost-piloto.timer` (a cada 10 min), `datapost-piloto.timer` (a cada 10 min, 5 min
depois) e `eqpost.timer` (gera hoje + amanhã às 04:00). Enquanto publica, o serviço segura a
suspensão do PC (`systemd-inhibit`). Para funcionar depois de reiniciar sem fazer login:
`loginctl enable-linger $USER`. Deixe o celular no cabo, carregando, com a VPN ligada. Se a VPN
cair, nada é publicado e o piloto tenta de novo na rodada seguinte.

## Estrutura

```
config.yaml          canal, cores, idioma, rodízio, hashtags por plataforma
agenda.yaml          datas fixas (opcional)
conteudo/<categoria>/*.yaml   roteiros (em inglês) + *.pt.yaml (traduções)
eqpost/              código (cenas Manim, diagramas, render, legendas, agenda, céu)
music/               trilhas em uso (+ creditos.json)
assets/musica/       faixas livres CC BY (Kevin MacLeod)
saida/               vídeos gerados
estado.json          histórico do que já foi gerado (criado automaticamente; fora do git)
publicacoes.json     o que já saiu em cada rede (fora do git)
```

Fora do git: vídeos (`saida/`), caches, `.venv`, o PIN do celular e as contas (`.env` na raiz do projeto) e os áudios
(`music/` tem trilhas com direitos autorais; só os `creditos.json` vão para o repositório).
