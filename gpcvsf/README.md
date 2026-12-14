# datapost

Gera vídeos curtos de *infodata* em inglês para **Instagram Reels, TikTok, Kwai, YouTube Shorts e X**
a partir das APIs públicas de [OpenDataset](https://reinanbr.com/labs/opendataset) (tempo GFS, ondas
gravitacionais) e [Geo](https://reinanbr.com/labs/geo) (Sentinel-2, bacias hidrográficas, geocoding).

Marca: os vídeos não usam @perfil. O canto superior de cada quadro mostra **data.reinanbr.com**,
e todas as legendas apontam para o site (`brand.site` no `datapost.yaml` ou `--site`). A linha de fonte dos
dados continua, porque as licenças (NOAA, Copernicus, OSM, GWOSC) pedem atribuição.

Cada post sai numa pasta com:

| arquivo | uso |
|---|---|
| `<slug>_9x16.mp4` | 1080×1920, H.264/AAC, ~20 s: Reels, TikTok, Kwai, Shorts |
| `<slug>_1x1.mp4` | 1080×1080: X (ou `x_format: 9x16`) |
| `cover_*.jpg` | capa/thumbnail |
| `captions/<plataforma>.txt` | legenda pronta: tamanho, hashtags e fonte ajustados a cada rede |
| `UPLOAD.md` | checklist de publicação |
| `post.json` | manifesto: template, parâmetros, dados usados, arquivos |

## Instalação

```bash
pip install -r requirements.txt     # + ffmpeg no PATH
python3 -m datapost check           # testa todas as APIs
```

Fonte: usa Inter se encontrar (em `datapost/assets/fonts/` ou no sistema), senão Adwaita/DejaVu.

## Uso

```bash
python3 -m datapost list                                   # templates e parâmetros
python3 -m datapost preview hot-vs-cold                    # folha de contato (rápido, sem vídeo)
python3 -m datapost make city-compare -p preset=europe -p metric=feels
python3 -m datapost make river-basin -p river=Danube --site data.reinanbr.com
python3 -m datapost batch plans/example-week.yaml          # vários posts de um plano YAML
python3 -m datapost auto --count 2                         # posts do dia pela rotação semanal
```

Opções úteis: `--theme paper` (claro), `--units imperial`, `--platforms tiktok,x`, `--audio silent`
ou `--audio faixa.mp3`, `--formats 4x5,16x9` (masters extras), `--refresh` (ignora cache),
`--offline` (só cache). Configuração persistente: copie `datapost.example.yaml` para `datapost.yaml`.

## Agenda diária, visual e piloto automático (gpcvsf)

Os posts do dia (clima, geo, dados) saem em pt-BR pelo publicador do phyjs:
`python3 -m datapost agenda`, `python3 -m datapost hoje`, `python3 -m datapost publicar`.

**Rodízio de visuais** (`agenda.ROTACAO`, temas em `render/theme.py`): cada post sai com um estilo
diferente do anterior: `jornal` (papel-jornal, fios de coluna, serifa), `lousa` (quadro-negro, giz),
`caderno` (pauta azul, serifa), `planta` (planta técnica milimetrada) e `cafe` (marrom com curvas de
nível). Sem halo, sem degradê roxo e sem azul-escuro com brilho, que é o visual típico de vídeo feito
por IA. O antigo `midnight` saiu do rodízio. Fixar um só: `--theme` ou `ROTACAO = []`.

**Piloto automático**: `python3 -m datapost piloto` publica o post vencido mais antigo (horários
10:30, 15:30, 20:00, em `automacao` no `publicar.yaml`), dividindo o celular com o phyjs. São 3
vídeos por dia (14/12/2026): vídeo novo só no próprio dia (`atraso_novos_dias: 0`); de dias
anteriores, só completa as redes que faltaram num vídeo que já saiu. Cada post é renderizado na
hora de publicar, com dados de agora, e passa pelo verificador do phyjs antes de subir. Os timers
ficam em `deploy/`, na raiz do projeto; o `deploy/instalar.sh` liga os de todas as marcas.
`python3 -m datapost piloto --status` mostra a fila; o log vai para `saida/piloto.log`.

## Templates

| id | categoria | conteúdo | parâmetros |
|---|---|---|---|
| `city-forecast` | Weather | condições atuais, curva de 24 h, vento/chuva, hora a hora | `city` |
| `city-compare` | Compare | ranking de 3–8 cidades agora + corrida na previsão | `preset`, `cities`, `metric` |
| `hot-vs-cold` | Extremes | lugar mais quente e mais frio da Terra agora (grade 0,5°) | `var`, `where` |
| `world-weather` | Weather map | globo girando com 24 h de um campo global, pico e cobertura | `var` (13 campos), `hours` |
| `gw-catalog` | Space | 361 detecções confiáveis de ondas gravitacionais, massa × tempo, fusão em destaque, recordes | `focus` |
| `satellite-view` | Earth from above | imagem Sentinel-2 recente, cortina cor real/infravermelho, NDVI | `spot`, `size`, `mode` |
| `river-basin` | Geography | bacia delineada pelo relevo, rede de drenagem animada, área comparada a países | `river`, `style` |

Rotação do `auto` (seg→dom): hot-vs-cold · city-compare · world-weather · city-forecast ·
satellite-view · gw-catalog/river-basin (alternando) · world-weather + city-compare.

## Notas sobre os dados (importante)

- **Temperatura a 2 m da API está inconsistente.** O campo `temp` em cache se comporta como temperatura
  de superfície (até +26 °C acima do real; 55 °C em Lima, 61 °C no Brasil) e o `feels` chega a 128 °C.
  O datapost detecta isso comparando com ponto de orvalho + umidade e, quando a diferença passa de
  2,5 °C, recalcula a temperatura pela fórmula de Magnus e a sensação térmica (heat index / wind chill
  da NWS). `datapost check` mostra o estado atual. Corrigido upstream, o reparo se desliga sozinho.
- **GW**: o recorde "farthest" de `/stats` é um candidato externo; os recordes são calculados só com
  eventos confiáveis. O `limit` da API vai até 1000; o cliente pagina.
- **Bacias**: a área vem de um modelo de elevação (~400–4600 m de resolução) e pode diferir da oficial.
  Alguns rios encaixam num córrego homônimo (Nile, Congo, Amazon, São Francisco, Po → Virginia) ou dão
  área exagerada (Niger, Ob); o template recusa áreas < 2000 km². `RIVERS` em `places.py` lista os
  conferidos.
- **Satélite**: `/satellite/composite` devolve 502 sempre que a caixa contém uma borda de tile do
  Sentinel-2 (tiles MGRS de 109,8 km na grade UTM de 100 km, que se sobrepõem 9,8 km). Isso aconteceu com
  Lençóis, São Paulo e Belo Horizonte. O datapost calcula as bordas localmente (`s2_safe_bbox` em
  `api/geo.py`) e desliza a caixa o mínimo possível, mantendo o ponto no quadro quando dá. Em Lençóis
  o deslocamento é 0,55× a caixa. O fallback GIBS devolve imagem preta, por isso não é usado.

## Novo template

Crie `datapost/templates/<nome>.py` com uma subclasse de `Template` (`params`, `fetch`, `story`,
`caption`, `slug`) e registre em `templates/__init__.py`. `story()` devolve cenas
`Scene(duração, draw(cv, lay, t, a))`; use `lay.body`/`lay.u`/`lay.tall` para funcionar em 9:16 e 1:1
e respeitar a área segura das interfaces. Chaves de dados começando com `_` não vão para o `post.json`.
