# Relatório de turno: gpcvsf (datapost)

Turno: **13/12/2026, 13h → 14/12/2026, 06h**. O relatório completo das duas marcas, com o
funcionamento do celular, o verificador e a automação, está em `phyjs/relatorio_turno.md`.

---

## Parte 1: o turno

### Publicações do gpcvsf (horário de Brasília)

| Vídeo | Instagram | TikTok | X | Kwai | YouTube |
|---|---|---|---|---|---|
| 10/12 clima (previsão) | 13/12 14:28 | 13:46 | 14:31 | 15:49 | 15:53 |
| 10/12 geo (Encontro das Águas, satélite) | 13/12 17:12 | 17:16 | 17:19 | 17:49 | 17:25 |
| 10/12 dados (comparação de cidades) | 13/12 19:29 | 18:52 | 18:55 | 18:59 | 19:03 |
| 11/12 clima (Floresta Amazônica, satélite) | 13/12 20:51 | 20:55 | 20:58 | 21:03 | 21:06 |
| 11/12 geo (Plano Piloto, satélite) | 13/12 22:32 | 22:36 | 22:38 | 22:43 | 22:46 |

A Amazônia publicada às 20:51 saiu **com um pedaço sem imagem**: cerca de 2,4% da área ficou fora
da faixa que o Sentinel-2 fotografou. Ela foi gerada às 20:45, com o código anterior à checagem
de cobertura. O pacote foi refeito à 00:04 de 14/12, com outra cena e a imagem inteira, mas
trocar o post que já está no ar exige apagar e repostar, e isso precisa do OK do usuário.

### Mudanças

| O quê | Onde |
|---|---|
| Satélite recusa imagem cortada: mede a área mostrada antes de virar vídeo, desliza a caixa para o lado com dados ou troca de cena; camada viva e urbana lado a lado | `datapost/templates/satellite_view.py` (`c79ee23`) |
| **Globo do tempo, 4º post de 14/12** (pedido do usuário): `world-weather` com a chuva no Brasil (NOAA GFS). Instagram 15:01, X 15:06, YouTube 15:11, TikTok 15:23; Kwai: 2 tentativas com erro e a 3ª publicada às 16:39 (legenda corrigida); completo nas 5 redes. O "cortado" do Instagram foi alarme falso (conferido: 20,2 s de 20,2 s) | pacote `saida/2026-12-14_globo` (slot extra "globo", ordem 4) |
| **Uma camada por vídeo, com cortina sobre a cor real** (pedido de 14/12): cidade → só a camada urbana; mata e natureza → só a camada viva; as duas não aparecem mais lado a lado. Agricultura continua com a camada agrícola. Prévias conferidas: Floresta Amazônica (viva) e Plano Piloto (urbana) | `datapost/templates/satellite_view.py` (este commit) |
| Exigência de cobertura subiu de 99,5% para **99,9%** | `satellite_view.py`, `COBERTURA_MIN` (este commit) |
| Verificador do eqpost antes de subir (zona segura "bloquear") | `publicar.yaml` (`ccdfc60`) |
| Layout 9:16 com o conteúdo fora das faixas cortadas e dos botões | `datapost/render/story.py` (`c79ee23`) |
| Trilhas em rodízio e pausas de temperatura no piloto | `b016d1d` |
| **3 vídeos por dia**: vídeo novo só no próprio dia; atrasados só completam redes que faltaram | `datapost/cli.py` (`cmd_piloto`) e `publicar.yaml` `atraso_novos_dias: 0` (este commit) |

Com a regra nova, os posts de 11/12 (dados), 12/12 e 13/12, que nunca foram gerados nem
publicados, **não saem mais**. Hoje (14/12) saem clima às 10:30, geo às 15:30 e dados às 20:00.

---

## Parte 2: o que o datapost faz agora

- **Agenda** (`datapost/agenda.py`): 3 posts por dia, clima, geo e dados, cada um com um
  template e uma alternativa caso a primeira opção falhe.
- **Templates** (`datapost/templates/`):
  - `city-forecast`, `city-compare`, `hot-vs-cold` e `world-weather` para clima e dados;
  - `river-basin` para bacias hidrográficas;
  - `satellite-view` para imagens Sentinel-2 em cor real, infravermelho e bandas urbanas;
  - `gw-catalog` para ondas gravitacionais.
- **Dados**: as APIs OpenDataset e Geo (reinanbr.com/labs), no momento da publicação. Um pacote
  com mais de 3 h é refeito antes de subir.
- **Render** (`datapost/render/`):
  - Cairo, nos formatos 9:16 e na versão para o X;
  - visual em rodízio (jornal, lousa, caderno, planta, café);
  - trilha de `music/` com crédito na legenda.
- **Pacote**: `saida/<data>_<slot>/` com `video.mp4`, capa e `legendas.json`, no formato do
  eqpost.
- **Publicação**: `python3 -m datapost publicar` usa o publicador do phyjs
  (`phyjs/eq publicar --config publicar.yaml`). Isso inclui o mesmo celular, a mesma
  trava, a VPN obrigatória, a conferência de conta, o toque humano e o verificador de vídeo e
  imagens.
- **Piloto**: `python3 -m datapost piloto`, chamado pelo timer a cada 10 min (`datapost-piloto.timer`):
  - horários 10:30, 15:30 e 20:00, dentro da janela das 07:30 às 23:30;
  - pelo menos 20 min entre posts da marca;
  - 3 vídeos por dia.

```bash
python3 -m datapost piloto --status   # o que está na fila
tail -f saida/piloto.log              # o que o piloto fez
```
