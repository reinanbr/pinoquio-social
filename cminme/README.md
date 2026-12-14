# Posts das contas que eu sigo no Instagram

Scripts em Python que entram na conta **<sua_conta>** (ou outra, com `--usuario`), trabalham
sobre todas as contas que ela segue e preparam o conteúdo para divulgar essas contas em outras
redes:

| Script | O que faz | Resultado |
|---|---|---|
| `baixar_posts.py` | Baixa os últimos posts (padrão: 2) de cada conta seguida | pasta `downloads/` |
| `analisar_posts.py` | Lê **todos** os posts de cada conta seguida e acha os mais curtidos e os mais comentados | arquivo `analise_posts.json` |
| `organizar_publicacao.py` | Classifica os posts baixados (o que pode ir para TikTok, Kwai, YouTube Shorts e Instagram), gera os vídeos verticais com trechos das músicas mais tocadas no mundo, as legendas em inglês com o crédito de cada conta e um JSON de informações por post | pasta `publicar/` e a fila `publicar/fila.json` |
| `publicar_adb.py` | Publica os vídeos da fila pelos apps de um celular Android conectado por cabo (ADB) | posts nas redes e `publicar/publicacoes.json` |

Os dois primeiros usam a biblioteca [instaloader](https://instaloader.github.io/) e o módulo
`insta_comum.py` (login, sessão do navegador e lista de contas seguidas). O terceiro não acessa
o Instagram: trabalha só sobre a pasta `downloads/` e **não publica nada**; ele deixa tudo
pronto para o `publicar_adb.py`, que publica pelo celular.

## Instalação

```bash
cd cminme
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
sudo pacman -S ffmpeg        # só para o organizar_publicacao.py (no Debian/Ubuntu: sudo apt install ffmpeg)
```

## Login

**Pelo navegador (recomendado).** O Instagram costuma barrar login por senha vindo de script
com uma verificação de segurança. O caminho que funciona é usar o login já feito no navegador:

1. Entre em instagram.com com a conta <sua_conta> no Brave (ou Firefox, Chrome, Chromium).
2. Rode qualquer um dos scripts com `--navegador brave` (ou `firefox`, `chrome`, `chromium`).

A sessão fica salva em `~/.config/instaloader/session-<sua_conta>`, e as próximas execuções
não precisam mais de `--navegador` nem de senha. Se aparecer "a sessão expirou", entre de novo
pelo navegador e rode outra vez com `--navegador brave`.

**Pela senha.** Sem `--navegador`, o script pede a senha (ou lê a variável `IG_PASSWORD`) e,
se a conta tiver verificação em 2 etapas, o código. Se o Instagram pedir verificação
(checkpoint), o script mostra o link: aprove o acesso pelo app ("Fui eu") e rode de novo.

## Baixar os últimos posts

```bash
.venv/bin/python baixar_posts.py                     # 2 posts de cada conta seguida
.venv/bin/python baixar_posts.py --posts 5           # 5 posts de cada
.venv/bin/python baixar_posts.py --contas fulano,ciclano   # só essas contas
```

Estrutura gerada:

```
downloads/
  <conta>/
    post_<conta>_1_<AAAA-MM-DD_HH-MM-SS>/     ← post mais recente
      post_<conta>_1_<...>.jpg | .webp | .mp4  (carrossel: _1, _2, _3...)
      post_<conta>_1_<...>.txt                 (legenda)
    post_<conta>_2_<AAAA-MM-DD_HH-MM-SS>/
```

- Posts fixados no topo do perfil não contam como "últimos" se forem antigos: vale a data.
- Rodar de novo pula os posts que já estão baixados.
- Se uma conta publicar algo novo, esse post vira o `_1` na próxima execução; as pastas antigas,
  com a numeração anterior, continuam lá.
- Contas sem posts, ou cujos posts o Instagram não libera, não geram pasta.

## Analisar os posts mais curtidos e comentados

```bash
# Primeiro, teste com poucas contas:
.venv/bin/python analisar_posts.py --contas fulano,ciclano

# Depois, todas as contas seguidas, usando todos os posts de cada uma:
.venv/bin/python analisar_posts.py
```

Para cada conta, o script lê o feed inteiro (fotos, vídeos, carrosséis e reels que aparecem
no perfil) e guarda curtidas, comentários e visualizações de cada post. Os números já vêm na
listagem do perfil, então não há uma requisição extra por post.

### O JSON gerado (`analise_posts.json`)

```json
{
  "gerado_em": "2026-12-07T03:10:00-03:00",
  "conta": "<sua_conta>",
  "criterio": "todos os posts do feed de cada conta; top 3 por curtidas e por comentários",
  "resumo": {"contas": 810, "ok": 797, "sem_posts": 9, "com_erro": 4, "posts_analisados": 251340},
  "contas": {
    "fulano": {
      "status": "ok",
      "posts_no_perfil": 412,
      "posts_analisados": 409,
      "limite_de_posts": null,
      "media_curtidas": 1834.2,
      "media_comentarios": 57.9,
      "mais_curtidos": [
        {
          "shortcode": "C1a2B3c4D5e",
          "url": "https://www.instagram.com/p/C1a2B3c4D5e/",
          "data": "2025-08-14T19:02:11-03:00",
          "tipo": "video",
          "reel": true,
          "curtidas": 48211,
          "comentarios": 932,
          "visualizacoes": 1203344,
          "curtidas_ocultas": false,
          "legenda": "primeiros 200 caracteres da legenda..."
        }
      ],
      "mais_comentados": [ "... mesmos campos, ordenados por comentários ..." ],
      "analisado_em": "2026-12-06T23:41:05-03:00"
    },
    "ciclano": {"status": "erro", "erro": "Profile ciclano does not exist."}
  }
}
```

(Os números acima são só ilustrativos.)

- `status`: `ok`, `sem_posts` (a conta não tem posts disponíveis) ou `erro` (o motivo vem em `erro`).
- `tipo`: `foto`, `video` ou `carrossel`. `reel` indica se o vídeo é um reel.
- `visualizacoes`: só para vídeos.
- `curtidas_ocultas`: o dono escondeu as curtidas, então o número pode vir zerado ou impreciso.
- `posts_no_perfil` é o contador do Instagram. Ele pode ser um pouco diferente de
  `posts_analisados`, porque inclui posts que a listagem não devolve (por exemplo, arquivados).

### Tempo, retomada e cache

**Demora.** Para não bloquear a conta, o instaloader limita as consultas a cerca de 200 páginas
de 12 posts a cada 11 minutos, ou seja, **no máximo ~13 mil posts por hora**. Com centenas de
contas e todos os posts de cada uma, a análise completa pode levar **de várias horas a alguns
dias**. Se o Instagram responder 429 (muitas requisições), o instaloader espera sozinho e continua.

**Pode parar e continuar.** Interrompa com Ctrl+C quando quiser e rode o mesmo comando depois:

- contas já analisadas por completo são puladas;
- a conta que estava no meio retoma de onde parou (o progresso é salvo a cada 120 posts);
- o `analise_posts.json` é regravado após cada conta, então dá para abrir o resultado parcial
  enquanto o script roda.

**Cache.** A pasta `analise_cache/` guarda os números de todos os posts lidos de cada conta.
Para mudar o tamanho do ranking (`--top`) sem consultar o Instagram de novo, basta rodar outra
vez com o novo valor: as contas prontas são lidas do cache. Para atualizar os números
(curtidas mudam com o tempo), use `--refazer`. Para começar tudo do zero, apague a pasta.

### Opções

| Opção | Padrão | O que faz |
|---|---|---|
| `--contas a,b,c` | todas as seguidas | analisa só essas contas |
| `--top N` | 3 | quantos posts em cada ranking por conta |
| `--max-posts N` | todos | lê só os N posts mais recentes de cada conta (bem mais rápido) |
| `--refazer` | — | consulta de novo até as contas já analisadas |
| `--saida arquivo.json` | `analise_posts.json` | onde salvar o resultado |
| `--cache pasta` | `analise_cache` | onde guardar o progresso |
| `--pausa S` | 5 | pausa média, em segundos, entre uma conta e outra |
| `--navegador NOME` | — | usa a sessão logada no navegador (veja "Login") |
| `--usuario CONTA` | `<sua_conta>` | sua conta |

## Organizar para publicação (TikTok, Kwai, YouTube Shorts e Instagram)

O `organizar_publicacao.py` pega os posts de `downloads/` e, para cada um:

1. **Classifica** o conteúdo (fotos, quadros dos vídeos e legenda) em uma de três categorias.
2. **Gera o vídeo vertical** 1080x1920, sem nada escrito por cima: post de foto ou carrossel
   vira um vídeo curto e post de vídeo é adaptado ao formato vertical. Todos levam trechos de
   músicas reais (as mais tocadas no mundo) no lugar do áudio original.
3. **Escreve as legendas em inglês**, com o crédito da conta da garota, uma por rede, e grava
   tudo no JSON de informações do post (`<conta>_<data>.json`, ao lado do vídeo).
4. **Atualiza a fila** `publicar/fila.json`, que o script de publicação vai ler.

### As três categorias

| Categoria | Vai para | Quando |
|---|---|---|
| `todas_as_redes` | TikTok, Kwai, YouTube Shorts e Instagram | nada íntimo exposto. Pode ser sensual (+18 "leve": biquíni, lingerie, roupa justa); esses posts levam `"sensual": true` |
| `so_instagram` | só Instagram | nádegas expostas (fio dental), close nas partes íntimas cobertas, **possível** exposição (na dúvida) ou legenda com conteúdo adulto (OnlyFans, Privacy, 🔞, nudes...) |
| `nenhuma` | nenhuma rede | seio, genital ou ânus expostos, ou sinal de que a pessoa pode ser **menor de idade** |

Como funciona a análise:

- A detecção visual usa o [NudeNet](https://github.com/notAI-tech/NudeNet), um modelo que roda
  **no próprio computador** (nenhuma imagem é enviada para a internet). Em vídeo, são analisados
  cerca de um quadro por segundo (de 6 a 40 quadros).
- **Carrossel:** cada foto/vídeo é avaliado separadamente. O vídeo para TikTok/Kwai/Shorts usa só
  as mídias liberadas para essas redes; as outras ficam de fora (o motivo aparece no relatório).
- **Na dúvida, o lado mais restrito.** Uma nota intermediária de exposição manda o post para
  `so_instagram`; um único quadro suspeito num vídeo também.
- **Menor de idade:** se a legenda sugere menor (teen, novinha, "16 years old", 15 anos,
  quinceañera...), o post vai para `nenhuma` e as imagens nem são analisadas. Se o **nome da
  conta** sugere menor (ex.: contém "teen" ou "t33n"), nada da conta é organizado. Isso não tem
  revisão manual pelo `revisao.json`. Se a conta for de uma maior de idade e o nome der falso
  positivo (ex.: "steeny"), confira a idade e ponha a conta em `maiores_verificadas.txt`.
- A legenda original **não é reaproveitada**: ela vem em várias línguas e às vezes traz links
  que o TikTok, o Kwai e o YouTube não aceitam. O texto em inglês é gerado a partir de modelos.
- Os limites (notas e áreas) ficam em `LIMITES`, no começo do `classificador.py`.

**O detector erra às vezes** (roupa cor de pele, ângulos estranhos, ilustrações). Antes de
publicar, dê uma olhada nos posts de `so_instagram` e no `classificacao.json`, e corrija o que
precisar com o `revisao.json` (veja abaixo). O detector também não ouve o áudio dos vídeos e não
lê texto escrito dentro da imagem.

### Antes de rodar

**Contas autorizadas (recomendado).** A pasta `downloads/` tem posts de todas as contas
seguidas, inclusive as que não são de garotas ou que não combinaram a divulgação. Crie o
arquivo `contas_autorizadas.txt`, uma conta por linha, e só elas serão organizadas:

```text
# contas que combinaram a divulgação
beccasoph
quaterty
```

Sem esse arquivo, **todas** as contas baixadas entram (o script avisa).

**Músicas.** Por padrão, a trilha usa as **100 músicas mais tocadas no mundo**: a playlist
"Top Worldwide" do Deezer, lida pela API pública dele (sem chave nem login), que dá um trecho
oficial de 30 s de cada faixa. Os trechos ficam em `musicas/top/` (uns 50 MB) e a lista com
título, artista e link em `musicas/top/faixas.json`. Ela é baixada de novo quando tem mais de
7 dias (ou com `--atualizar-musicas`), então acompanha o ranking (em dezembro, por exemplo,
entram músicas de Natal). Sem internet, vale a última lista baixada.

- Cada música entra com um trecho de **menos de 30 s** (até 28 s). Se o vídeo for mais longo,
  entra **outra música**, emendada com 1 s de mistura: um vídeo de 45 s leva 2 músicas, um de
  60 s leva 3, todas com trechos do mesmo tamanho.
- Cada post usa sempre as mesmas músicas enquanto a lista não mudar. Título e artista de cada
  uma ficam no JSON do post e na fila.
- **Direitos autorais:** são músicas protegidas. O TikTok, o YouTube e o Kwai reconhecem a
  música no vídeo enviado e podem silenciá-lo, limitar o alcance ou repassar a monetização ao
  dono dos direitos (diferente da música escolhida dentro do próprio app, que é licenciada).
  Como o JSON traz o nome da música, o script de publicação também pode escolher a mesma
  música na biblioteca do app.
- Para usar só músicas livres de direitos, ponha os arquivos (mp3, m4a, wav, ogg, flac) em
  `musicas/` e rode com `--musicas-locais`. Com a pasta vazia, o script gera 6 faixas
  instrumentais originais em `musicas/geradas/`.

### Rodar

```bash
# Primeiro, teste com poucas contas:
.venv/bin/python organizar_publicacao.py --contas fulana,ciclana

# Só classificar (rápido, sem vídeos), para conferir o relatório antes:
.venv/bin/python organizar_publicacao.py --so-classificar

# Tudo:
.venv/bin/python organizar_publicacao.py
```

**Tempo.** Num processador fraco (como o Celeron de 2 núcleos desta máquina), a análise leva
cerca de 0,3 s por foto e alguns segundos por vídeo (uns 6 s por post, em média), e gerar o
vídeo leva de 5 a 15 s por post usando a placa de vídeo (VAAPI, escolhida sozinha quando
funciona) ou cerca de 3 vezes isso sem ela. Para ~1.600 posts, conte **várias horas** (algo
como 6 a 9). Com `--resolucao 720` fica cerca de 2x mais rápido. Para acompanhar uma execução
longa, grave a saída num arquivo e veja com `tail -f`:

```bash
.venv/bin/python organizar_publicacao.py > publicar/execucao.log 2>&1 &
tail -f publicar/execucao.log
```

**Pode parar e continuar.** Interrompa com Ctrl+C e rode o mesmo comando depois: as análises
ficam guardadas em `publicar/.cache/` e os vídeos prontos não são refeitos (só se o post, as
mídias usadas ou as opções de vídeo mudarem). Novos posts baixados entram na próxima execução.

### O que é gerado

```
publicar/
  fila.json                           ← o que o script de publicação lê
  classificacao.json                  ← relatório: categoria e motivos de cada post
  .cache/deteccoes.json               ← análises guardadas (pode apagar; só refaz)
  todas_as_redes/
    <conta>/
      <conta>_<AAAA-MM-DD_HH-MM-SS>/
        <conta>_<data>.mp4            vídeo 1080x1920, sem nada escrito por cima
        <conta>_<data>.json           info do post: crédito, legendas, título, músicas (veja abaixo)
        <conta>_<data>_capa.jpg       capa (quadro do início do vídeo)
        <conta>_<data>_01.jpg ...     fotos originais (só posts de foto), para carrossel no Instagram
        legenda_tiktok.txt            legenda em inglês de cada rede permitida
        legenda_kwai.txt
        legenda_youtube_shorts.txt
        titulo_youtube_shorts.txt     título (até 100 caracteres)
        legenda_instagram.txt
        post.json                     tudo sobre o post, para uso interno (categoria, motivos...)
  so_instagram/
    <conta>/<conta>_<data>/           mesma estrutura, só com legenda_instagram.txt
  nao_vai/
    <conta>/<conta>_<data>/           não vai para rede nenhuma
      motivo.txt                      por que não vai e como corrigir se o detector errou
      post_<...>.jpg / .mp4           atalhos para os arquivos originais (nada é copiado)
```

Assim fica tudo separado: o que vai para todas as redes, o que vai só para o Instagram e o que
não vai. A pasta `nao_vai/` não entra na fila. Posts bloqueados por possível menor de idade não
entram nem em `nao_vai/`: aparecem só no `classificacao.json`, com o motivo.

Se a classificação de um post mudar (por revisão ou porque os limites mudaram), a pasta dele é
movida para a categoria nova. Conta retirada de `contas_autorizadas.txt` some das três pastas e
da fila.

O id de cada post é `<conta>_<data>`. Os arquivos levam o id no nome, então dá para copiar vários
vídeos para a mesma pasta do celular sem conflito.

**O vídeo:**

- **Foto ou carrossel:** cada foto aparece com um zoom lento (aproximando e afastando,
  alternado), com transição entre elas, sobre um fundo desfocado da própria foto (nada é
  cortado). Uma foto só: vídeo de 7 s. Várias: 2,5 s cada (no mínimo 7 s no total), até 10
  mídias. Vídeos dentro do carrossel entram como trechos de até 8 s, sem o som. Música com
  entrada e saída suaves (trechos de menos de 30 s; vídeo longo emenda outra música).
- **Vídeo:** é cortado em 60 s (`--max-segundos`) e o áudio original é trocado pela música,
  como nos vídeos de foto (vídeo longo emenda outra música).
- **Crédito:** nada é escrito no vídeo. O crédito ("📸 IG: @conta") vai no texto do post: nas
  legendas e no JSON de informações.

**O JSON de informações** (`<conta>_<data>.json`, um por post, com o mesmo nome do vídeo) traz
o que acompanha o vídeo na publicação:

```json
{
  "id": "fulana_2026-12-05_14-00-04",
  "conta": "fulana",
  "credito": "@fulana",
  "plataformas": ["tiktok", "kwai", "youtube_shorts", "instagram"],
  "sensual": false,
  "video": "fulana_2026-12-05_14-00-04.mp4",
  "capa": "fulana_2026-12-05_14-00-04_capa.jpg",
  "fotos": [],
  "duracao": 43.4,
  "musicas": [
    {"titulo": "Música A", "artista": "Artista A", "link": "https://www.deezer.com/track/...",
     "trecho_da_musica": [3.35, 25.55], "no_video": [0.0, 22.2]},
    {"titulo": "Música B", "artista": "Artista B", "link": "https://www.deezer.com/track/...",
     "trecho_da_musica": [3.23, 25.43], "no_video": [21.2, 43.4]}
  ],
  "textos": {
    "tiktok": {"legenda": "Meet @fulana ✨ Go follow her on Instagram for more!\n\n📸 IG: @fulana\n\n#fyp ..."},
    "youtube_shorts": {"titulo": "Meet @fulana ✨ #shorts", "legenda": "..."}
  }
}
```

Todo vídeo tem música, então `musicas` nunca fica vazio. `no_video` diz em que segundos do
vídeo cada música toca, e `trecho_da_musica` diz que pedaço do trecho de 30 s foi usado.

**As legendas** (modelos em `textos_en.py`, edite à vontade). Exemplo de TikTok:

```text
Meet @fulana ✨ Go follow her on Instagram for more!

📸 IG: @fulana

#fyp #foryou #style #fashion #instagood
```

- TikTok e Kwai: apresentação + "📸 IG: @conta" + hashtags. O "IG:" deixa claro que a conta é do
  Instagram (lá, um @ sozinho apontaria para uma conta daquela rede, talvez de outra pessoa).
- YouTube Shorts: título curto com `#shorts` e descrição igual às outras redes.
- Nenhum texto leva link para o perfil: o `@conta` basta.
- Instagram: a menção `@conta` marca o perfil dela.
- No máximo 5 hashtags por legenda (limite do Instagram), neutras, sem nada sexual.
- Cada post usa sempre o mesmo modelo de texto: rodar de novo não muda a legenda.

### A fila (`publicar/fila.json`) para o script de publicação

Uma entrada por **post e rede**. As contas vêm intercaladas (uma de cada vez, para não publicar
várias da mesma garota em sequência) e, dentro de cada conta, do post mais recente para o mais
antigo. O script de publicação pode seguir a lista de cima para baixo, filtrando pela rede.

```json
{
  "gerado_em": "2026-12-06T16:20:00-03:00",
  "resumo": {"tiktok": 812, "kwai": 812, "youtube_shorts": 812, "instagram": 1105},
  "itens": [
    {
      "id": "fulana_2026-12-05_14-00-04:tiktok",
      "post_id": "fulana_2026-12-05_14-00-04",
      "plataforma": "tiktok",
      "conta": "fulana",
      "credito": "@fulana",
      "categoria": "todas_as_redes",
      "sensual": false,
      "data_original": "2026-12-05_14-00-04",
      "pasta": "publicar/todas_as_redes/fulana/fulana_2026-12-05_14-00-04",
      "video": "publicar/todas_as_redes/fulana/fulana_2026-12-05_14-00-04/fulana_2026-12-05_14-00-04.mp4",
      "info": "publicar/todas_as_redes/fulana/fulana_2026-12-05_14-00-04/fulana_2026-12-05_14-00-04.json",
      "capa": "publicar/todas_as_redes/fulana/fulana_2026-12-05_14-00-04/fulana_2026-12-05_14-00-04_capa.jpg",
      "fotos": [],
      "titulo": null,
      "legenda": "Meet @fulana ✨ Go follow her on Instagram for more!\n\n📸 IG: @fulana\n\n#fyp #foryou ...",
      "musicas": ["Música A - Artista A", "Música B - Artista B"],
      "status": "pendente",
      "publicado_em": null
    }
  ]
}
```

(Os números acima são só ilustrativos.)

- `plataforma`: `tiktok`, `kwai`, `youtube_shorts` ou `instagram`.
- Caminhos são **relativos à pasta do projeto**.
- `titulo`: só no YouTube Shorts. `fotos`: só no Instagram, em posts de foto; o script de
  publicação escolhe entre postar o `video` (reel) ou as `fotos` (carrossel).
- `sensual: true`: conteúdo sensual, mas liberado. Útil para, por exemplo, marcar restrição de
  idade no YouTube.
- **O script de publicação** (`publicar_adb.py`, veja abaixo) muda `status` para `publicado`
  e preenche `publicado_em` depois de publicar. Esses campos, e qualquer outro que ele
  acrescentar (ex.: `tentativas`, `ultimo_erro`), são **mantidos** quando o organizador roda de
  novo.
- Se um post já publicado deixar de ser permitido numa rede (revisão manual, limites novos), a
  entrada continua na fila com um campo `atencao`, para você decidir se apaga a publicação.

### Revisão manual (`revisao.json`)

Para corrigir um erro do detector, crie `revisao.json` com o id do post e a categoria certa:

```json
{
  "fulana_2026-12-05_14-00-04": "todas_as_redes",
  "ciclana_2026-11-30_09-12-44": "nenhuma"
}
```

A revisão vale para o post inteiro (todas as mídias dele) e substitui a análise automática,
menos o bloqueio por menor de idade. Rode o organizador de novo para aplicar.

### Opções

| Opção | Padrão | O que faz |
|---|---|---|
| `--contas a,b,c` | todas | só essas contas |
| `--so-classificar` | — | só gera `publicar/classificacao.json`, sem vídeos nem fila |
| `--limite N` | — | só os N primeiros posts (para testar) |
| `--autorizadas arquivo` | `contas_autorizadas.txt` | se existir, só as contas listadas |
| `--maiores arquivo` | `maiores_verificadas.txt` | contas cuja maioridade você conferiu |
| `--revisao arquivo` | `revisao.json` | categorias definidas à mão |
| `--musicas pasta` | `musicas` | pasta das músicas (as mais tocadas ficam em `musicas/top/`) |
| `--musicas-locais` | — | usa só os arquivos da pasta de músicas, sem baixar as mais tocadas |
| `--atualizar-musicas` | — | baixa a lista das mais tocadas agora, sem esperar os 7 dias |
| `--max-segundos N` | 60 | duração máxima dos vídeos |
| `--seg-por-foto S` | 2.5 | quanto tempo cada foto fica no vídeo |
| `--resolucao 720\|1080` | 1080 | 1080x1920 ou 720x1280 (mais rápido, arquivos menores) |
| `--codificador auto\|vaapi\|x264` | auto | `vaapi` usa a placa de vídeo; `auto` usa se funcionar |
| `--refazer` | — | analisa e gera tudo de novo, ignorando o cache |
| `--downloads pasta` | `downloads` | onde estão os posts baixados |
| `--saida pasta` | `publicar` | onde gravar o resultado |

## Piloto automático (como as outras marcas)

Desde 13/12/2026 o cminme também pode sair pelo publicador e pelo piloto do `eqpost`
(`phyjs`), o mesmo das outras marcas, que troca a conta de cada app antes de publicar
e divide o celular com elas (uma publicação por vez):

```bash
.venv/bin/python pacote_eqpost.py --post p1          # monta publicar/pacotes/<data>_p1/
phyjs/eq --config cminme/publicar.yaml piloto --status
```

- `pacote_eqpost.py` pega o próximo post da `publicar/fila.json` **só de contas em
  `contas_autorizadas.txt`** e nunca usa o mesmo post duas vezes (`publicar/eqpost_pacotes.json`).
  Sem contas autorizadas ou sem posts, sai com código 3: o piloto não publica nada naquele horário.
  Aqui não existe opção para publicar contas não autorizadas.
- Um post "só Instagram" vira um pacote com `"redes": ["instagram"]`; o publicador não o manda
  para as outras redes.
- `publicar.yaml`: 3 posts por dia (10:00, 14:30, 20:30), legendas em inglês, VPN obrigatória e
  saída pelo Brasil bloqueada. **As contas ainda estão vazias e inativas**: quando existirem no
  celular, preencha `conta` e troque `ativo` para `true`. O timer é o
  `eqpost-marca@cminme.timer` (`deploy/instalar.sh`, na raiz do projeto).

## Publicar pelo celular (ADB)

O `publicar_adb.py` publica os vídeos da fila no TikTok, Kwai, YouTube Shorts e Instagram
usando os **apps de um celular Android** ligado ao computador por cabo USB, como uma pessoa
faria. Para cada item da fila ele:

1. copia o vídeo para o celular (pasta `Movies/cminme`) e avisa a galeria;
2. abre o vídeo no app pelo "Compartilhar" do Android;
3. segue os passos do app, descritos em `apps_adb.py`: avançar, escrever a legenda (ou o título,
   no YouTube) e publicar;
4. anota o resultado em `publicar/publicacoes.json` e na fila.

No Instagram ele publica o vídeo (reel), mesmo nos posts de foto.

### Preparar o celular (uma vez)

- **Depuração USB:** em Configurações > Sobre o telefone, toque 7 vezes em "Número da versão"
  para liberar as Opções do desenvolvedor; lá, ative a **Depuração USB** (em celulares Xiaomi,
  também "Depuração USB (configurações de segurança)"). Conecte o cabo e aceite o aviso
  "Permitir depuração USB?" marcando "Sempre permitir deste computador".
- O `adb` já vem com a biblioteca `uiautomator2` (instalada pelo `requirements.txt`): não precisa
  instalar o android-tools. Na primeira conexão, ela instala no celular um pequeno serviço de
  automação (`com.github.uiautomator`), que lê a tela e escreve os textos.
- **Apps:** TikTok, Kwai, YouTube e Instagram instalados e **logados nas contas certas**. Em cada
  um, permita o acesso a **todas** as fotos e vídeos (não só "fotos selecionadas").
- **YouTube:** defina o público padrão do canal ("não é conteúdo para crianças") no YouTube Studio,
  em Configurações > Padrões de upload. Sem isso, o app pergunta a cada envio.
- **Tela:** enquanto publica, deixe o celular desbloqueado e sem bloqueio por senha, ou ative
  "Permanecer ativo" (tela ligada durante o carregamento) nas Opções do desenvolvedor.
- Os botões são reconhecidos em português, inglês e espanhol.

### Contas autorizadas

O publicador **só publica as contas listadas em `contas_autorizadas.txt`** (veja "Antes de
rodar", acima). Sem esse arquivo, ele não publica nada, a menos que você rode com
`--todas-as-contas`. O diagnóstico, a inspeção e o ensaio funcionam sem o arquivo.

### Primeiro uso: diagnóstico e ensaio

```bash
.venv/bin/python publicar_adb.py --diagnostico            # celular, apps, telas de compartilhar e fila
.venv/bin/python publicar_adb.py --ensaio --redes tiktok   # faz tudo, menos tocar em "Publicar"
```

O ensaio abre o próximo vídeo da fila no app, avança, escreve a legenda, confere que o botão de
publicar está lá, salva a tela em `publicar/.adb/<data>/` e descarta. Faça um ensaio em cada rede
e olhe as imagens salvas antes de publicar de verdade. **Os apps mudam de tela com frequência**: se
um passo falhar, veja a imagem salva com o erro, abra a mesma tela no celular e rode

```bash
.venv/bin/python publicar_adb.py --inspecionar
```

que lista os textos, descrições e ids dos elementos da tela. Ajuste os passos do app em
`apps_adb.py` (cada passo diz que botão tocar ou que campo preencher) e ensaie de novo.

### Publicar

```bash
.venv/bin/python publicar_adb.py                              # 1 vídeo em cada rede
.venv/bin/python publicar_adb.py --redes tiktok,kwai          # só essas redes
.venv/bin/python publicar_adb.py --quantidade 3               # 3 rodadas, com 30 a 60 min entre elas
.venv/bin/python publicar_adb.py --item fulana_2026-12-05_14-00-04   # só este post
```

- A ordem é a da fila (contas intercaladas). Cada rodada publica até 1 vídeo em cada rede, com
  uma pausa de 20 a 60 s entre um app e outro.
- **Limite por dia:** no máximo 4 por rede (`--por-dia`). Contas que publicam muito, ou em
  intervalos sempre iguais, costumam ser limitadas pelas redes; por isso as esperas são sorteadas.
- Para publicar ao longo do dia, agende com o cron (`crontab -e`), por exemplo a cada 3 horas,
  das 9h às 21h:

  ```
  0 9-21/3 * * * cd cminme && .venv/bin/python publicar_adb.py >> publicar/publicacao.log 2>&1
  ```

- Pode rodar enquanto o organizador roda: o estado fica em `publicar/publicacoes.json` e é
  copiado de novo para a fila a cada execução.

### O que acontece com cada item

| Resultado | O que significa | Tenta de novo? |
|---|---|---|
| `publicado` | tocou em publicar e o app saiu da tela de publicação | não |
| `verificar` | tocou em publicar, mas não deu para confirmar | **não**: confira no app se saiu |
| `erro` | algum passo falhou antes de publicar (tela salva em `publicar/.adb/`) | sim, até 3 vezes |

Depois de ajustar o `apps_adb.py`, rode com `--refazer-erros` para zerar as tentativas.
O status vai para a fila (`status`, `publicado_em`, `tentativas`, `ultimo_erro`), e o organizador
mantém esses campos quando refaz a fila.

### Opções

| Opção | Padrão | O que faz |
|---|---|---|
| `--redes a,b` | todas | `tiktok`, `kwai`, `youtube_shorts`, `instagram` |
| `--quantidade N` | 1 | rodadas; cada uma publica até 1 vídeo em cada rede |
| `--intervalo A-B` | 30-60 | minutos entre uma rodada e outra (sorteados) |
| `--por-dia N` | 4 | máximo de publicações por rede por dia |
| `--espera-envio S` | 60 | segundos no app depois de publicar, para o envio terminar |
| `--ensaio` | — | faz tudo, menos tocar no botão de publicar |
| `--item ID` | — | só este item (id da fila ou do post) |
| `--diagnostico` | — | confere celular, apps e fila, sem mexer em nada |
| `--inspecionar` | — | lista os elementos da tela atual (para ajustar o `apps_adb.py`) |
| `--refazer-erros` | — | zera as tentativas dos itens com erro |
| `--autorizadas arquivo` | `contas_autorizadas.txt` | só publica estas contas |
| `--todas-as-contas` | — | publica mesmo sem o arquivo de contas autorizadas |
| `--serial S` | — | qual celular, se houver mais de um |

## Arquivos do projeto

| Arquivo | Conteúdo |
|---|---|
| `baixar_posts.py` | download dos últimos posts |
| `analisar_posts.py` | análise de curtidas e comentários |
| `organizar_publicacao.py` | classificação, vídeos, legendas e fila de publicação |
| `classificador.py` | regras de classificação (NudeNet + legenda) e seus limites |
| `video_curto.py` | geração dos vídeos verticais (ffmpeg), da trilha e das músicas instrumentais |
| `musicas_top.py` | lista e trechos das músicas mais tocadas no mundo (API pública do Deezer) |
| `textos_en.py` | modelos das legendas em inglês e hashtags |
| `insta_comum.py` | login (senha ou navegador), lista de contas seguidas, opções comuns |
| `publicar_adb.py` | publicação pelo celular (ADB) |
| `apps_adb.py` | passos de cada app (botões e campos), para ajustar quando um app mudar |
| `requirements.txt` | dependências |
| `downloads/` | posts baixados |
| `analise_posts.json` | resultado da análise |
| `analise_cache/` | progresso e números de cada post, por conta |
| `contas_autorizadas.txt` | (você cria) contas que combinaram a divulgação |
| `maiores_verificadas.txt` | (você cria, se precisar) contas com maioridade conferida |
| `revisao.json` | (você cria, se precisar) categorias corrigidas à mão |
| `musicas/` | músicas: as mais tocadas em `musicas/top/`, as suas na raiz (para `--musicas-locais`) e as geradas em `musicas/geradas/` |
| `publicar/` | resultado do organizador: `todas_as_redes/`, `so_instagram/`, `nao_vai/`, relatório e fila |
| `publicar/publicacoes.json` | o que já foi publicado (ou deu erro), por item da fila |
| `publicar/.adb/` | telas salvas nos ensaios, erros e inspeções do `publicar_adb.py` |

## Problemas comuns

- **429 Too Many Requests**: o Instagram limitou as consultas por um tempo, e o instaloader
  espera e tenta de novo sozinho. Não rode os dois scripts ao mesmo tempo e evite usar a conta
  no app enquanto eles rodam.
- **Checkpoint / "Fui eu"**: o login por senha foi barrado. Aprove no app ou use `--navegador`.
- **"A sessão expirou"**: entre de novo em instagram.com pelo navegador e rode com `--navegador brave`.
- **Conta privada que você segue sem posts no resultado**: às vezes o Instagram mostra o contador
  de posts, mas não libera nenhum (posts arquivados ou acesso restrito). O script não tem como
  contornar isso.
- **"O codificador VAAPI não funcionou"**: a placa de vídeo não está disponível para o ffmpeg
  (falta o driver `intel-media-driver` ou `libva-intel-driver`). Use `--codificador x264`, que
  funciona sempre, só é mais lento.
- **"Não deu para baixar as músicas mais tocadas"**: sem internet ou a API do Deezer fora do ar.
  O script usa as músicas de `musicas/` e avisa; rodando de novo com internet, esses vídeos são
  refeitos com as mais tocadas.
- **"erro ao preparar"** num post: alguma mídia está corrompida. O post fica fora da fila; os
  outros continuam. Baixe o post de novo se quiser aproveitá-lo.
- **Um post foi para a categoria errada**: corrija com o `revisao.json`.

## Por que não a API oficial do Instagram

A API oficial (Graph API) não lista as contas que você segue e só mostra posts de contas
comerciais ou de criador. Contas pessoais ficariam de fora. Por isso o projeto usa o
instaloader, com duas correções próprias em `insta_comum.py`: a lista de contas seguidas vem
da API do app de celular (a função do instaloader para isso está quebrada) e o login pode
reaproveitar a sessão do navegador.

## Segurança

- O arquivo `~/.config/instaloader/session-<sua_conta>` dá acesso à conta: não compartilhe nem
  envie para repositórios.
- Ao trocar a senha do Instagram, a sessão salva deixa de valer: entre de novo pelo navegador
  e rode com `--navegador`.
