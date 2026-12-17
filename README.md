<p align="center">
  <img src="assets/pinoquio-social.png" alt="Pinóquio Social: um boneco de madeira meditando entre celulares e os ícones do X, Instagram, TikTok, Kwai, YouTube e ADB" width="100%">
</p>

# Pinóquio Social

**Um robô de código aberto que cria vídeos curtos de ciência e dados em português e os publica
sozinho nas redes sociais, por um celular Android de verdade.**

O Pinóquio Social não usa API de rede social nenhuma. Ele segura o celular como uma pessoa segura:
- desbloqueia a tela;
- abre o Instagram, o TikTok, o X, o Kwai e o YouTube;
- troca para a conta certa e escolhe o vídeo na galeria;
- cola a legenda e toca em "Publicar";
- depois volta ao perfil para conferir se o post saiu inteiro.

Tudo passa pelo `adb`, com o [uiautomator2](https://github.com/openatx/uiautomator2).

> Está vendo algum fio em mim? É a pergunta do boneco. O objetivo do projeto é justamente esse: um
> boneco que cria, confere e publica sozinho, todo dia, sem ninguém puxar os fios.

## O que ele faz

- **Cria** vídeos verticais (1080×1920) a partir de dados reais e roteiros revisados. Não inventa
  fato nenhum: os dados vêm de fontes abertas (NOAA, Copernicus…), citadas na legenda.
- **Confere** cada vídeo antes de subir:
  - duração completa, sem quadro vazio no fim;
  - nada importante nas bordas que os apps cortam nem embaixo dos botões;
  - imagens de satélite sem pedaço faltando.
- **Publica** em 5 redes por um celular Android:
  - toques e rolagens com jeito humano;
  - VPN obrigatória;
  - pausa quando o celular ou o PC esquentam;
  - uma publicação por vez.
- **Confere de novo** depois de publicar:
  - o perfil ganhou o post?
  - o reel toca inteiro? A conferência compara os quadros com o arquivo e mede a barra de progresso do app.
- **Pilota sozinho** com timers do systemd:
  - horários fixos por marca e limite por rede;
  - pausa depois de uma recusa;
  - posts atrasados só completam as redes que faltaram.

## As marcas (cada pasta é uma)

| Pasta | Marca | Conteúdo |
|---|---|---|
| [`phyjs/`](phyjs/) | phyjs | Física e matemática com animações (Manim): provas, equações, conceitos e o boletim do céu. **Aqui também mora o publicador (`eqpost`), usado por todas as marcas.** |
| [`gpcvsf/`](gpcvsf/) | gpcvsf | Dados: globo do tempo (modelo NOAA GFS), Terra vista do satélite (Sentinel-2: camada viva na mata, camada urbana nas cidades), bacias hidrográficas, comparação de cidades. |
| [`invest/`](invest/) | invest | Mercado financeiro em vídeos curtos. |
| [`ilumitvale/`](ilumitvale/) | ilumitvale | Citações de domínio público com arte, em português. |
| [`cminme/`](cminme/) | cminme | Divulgação de criadoras, **só de quem autorizou** (`contas_autorizadas.txt`). |

## Como funciona

```
 roteiro/dados ──► gerador da marca ──► pacote saida/<data>_<post>/
                                         video.mp4 · capa.jpg · legendas.json · <rede>.txt
                                                │
                       verificador (phyjs/eqpost/verificar.py) ── reprovado? refaz uma vez
                                                │
             publicador (phyjs/eqpost/publicar.py + celular.py + apps_celular.py)
               desbloqueia · VPN · abre o app · confere a conta · galeria · legenda · publicar
                                                │
             conferência no app (conferir.py): o perfil ganhou o post? o reel toca inteiro?
                                                │
                              publicacoes.json  (publicado · verificar · pulado · erro)
```

O piloto de cada marca roda a cada 10 minutos (`phyjs/eq piloto`, `python3 -m datapost piloto`
ou o modelo `eqpost-marca@`). Ele publica o post vencido mais antigo dentro da janela do dia. O
celular é um só: a trava `phyjs/.publicar.lock` garante uma publicação por vez entre todas as
marcas.

## Instalação

Requisitos:
- Linux com systemd;
- Python 3.12 ou mais novo e `ffmpeg`;
- um celular Android com depuração USB ligada, os 5 apps instalados e as contas já logadas;
- um app de VPN no celular, porque a VPN é obrigatória (`publicacao.vpn.exigir`).

```bash
git clone https://github.com/reinanbr/pinoquio-social.git
cd pinoquio-social
cp .env.example .env && chmod 600 .env     # PIN do celular e contas de cada rede
./phyjs/setup.sh                            # venv do phyjs (Manim, uiautomator2, adb)
pip install -r gpcvsf/requirements.txt      # e o das outras marcas que for usar
./phyjs/eq publicar --diagnostico           # celular, VPN, apps e contas: está tudo certo?
./deploy/instalar.sh                        # liga os pilotos (systemd do usuário, sem sudo)
```

### O que é seu e fica fora do git

| O quê | Onde |
|---|---|
| PIN do celular, contas de cada rede, número de série | `.env` (modelo: [`.env.example`](.env.example)) |
| Músicas | `*/music/`. Use só faixas que você pode usar: o crédito vai na legenda. `*/music/cc/`: faixas Creative Commons para o YouTube, com `creditos.json` (o crédito que a licença pede). |
| Recortes da sua tela (nome da conta no YouTube) | `phyjs/assets/celular/youtube_conta_<conta>.png` |
| Seus gestos gravados (rolagem "humana") | `phyjs/assets/celular/rolagens.json`. Sem ele, os gestos são sintéticos. |
| Vídeos gerados, capturas do celular, histórico de posts | `*/saida/`, `*/publicacoes.json` |

Os arquivos de configuração (`phyjs/config.yaml`, `*/publicar.yaml`) citam o `.env` como
`${NOME}`. `${PINOQUIO}` é a raiz do projeto, descoberta sozinha.

## Acompanhar

```bash
python3 painel/servidor.py                                  # painel ao vivo: http://127.0.0.1:8765
./phyjs/eq piloto --status                                  # phyjs: fila e próximos horários
(cd gpcvsf && python3 -m datapost piloto --status)          # gpcvsf
./phyjs/eq --config invest/publicar.yaml piloto --status    # marcas do modelo eqpost-marca@
tail -f phyjs/saida/piloto.log                              # o que o piloto fez
python3 painel/relatorio.py [--data AAAA-MM-DD]             # relatório de logs do dia
./phyjs/eq metricas                                         # visualizações lidas no celular → aprendizado
./phyjs/eq aprender                                         # refaz o aprendizado com o que já foi lido
```

**Aprender com os posts.** `./eq metricas` lê no celular as visualizações de cada post
(YouTube, TikTok, Kwai e Instagram) e o `aprendizado` mostra o que rende mais em cada conta:
visual, template, horário, duração e música. Os pesos aprendidos entram no rodízio de visuais e
na escolha do template, sem tirar nenhuma opção. O timer `pinoquio-metricas` faz isso todo dia às
23:40. O que mudou e por quê fica no [CHANGELOG](CHANGELOG.md).

**Reenvios.** Um post apagado a pedido de uma rede para subir de novo fica com status `reenviar`
no histórico e entra numa fila separada. O piloto reenvia um por vez, nas folgas entre os posts
do dia, até `publicacao.redes.<rede>.reenvios_por_dia` por dia. Essa cota não come o
`max_por_dia` dos vídeos novos. À mão: `./eq publicar --data D --post S --redes youtube --reenvio`.

O **relatório de logs** (`relatorios/AAAA-MM-DD.md`, fora do git) junta o histórico e o
`piloto.log` de todas as marcas: um resumo por marca, a tabela vídeo × rede com a hora de cada
publicação, os pendentes, cada erro e aviso com a tela salva do celular, e a linha do tempo. O
timer `pinoquio-relatorio` o refaz a cada 30 min; no painel, o link "relatório de logs".

O **painel** mostra a linha do tempo do dia: o que cada marca publicou em cada rede e a que
horas, o post em andamento passo a passo, a temperatura do celular e o próximo da fila. Ele
atualiza sozinho a cada 5 s e só lê (não mexe no celular). Com `PAINEL_CHAVE` no `.env`, só abre
com `?chave=<PAINEL_CHAVE>` na URL. Para ver de fora de casa, `painel/tunel.sh` abre um túnel SSH
grátis (localhost.run) e guarda o endereço atual em `painel/.tunel`.

O **site** [pinoquio.reinanbr.com](https://pinoquio.reinanbr.com) mostra o mesmo dia pela internet,
mais as estatísticas de cada marca. O código dele fica num repositório privado; daqui sai só o
agente `painel/enviar.py` (serviço `pinoquio-site-agente`), que manda o estado a cada 30 s já sem
as contas, os caminhos e a cidade da VPN. A tela do celular só vai, a cada ~2 s, enquanto alguém
olha o admin do site. Precisa de `PINOQUIO_SITE_URL` e `PINOQUIO_SITE_TOKEN` no `.env`.

## Regras da casa

- **Nada inventado.** Número sem fonte não entra; a fonte vai na legenda.
- **Vídeo cortado não sobe.** Se subiu cortado, fica marcado como "verificar" e não é repostado
  sozinho.
- **Apagar post só com o OK do dono da conta.**
- **Música:** só faixas que você tem direito de usar, sempre creditadas.
- **cminme:** só divulga quem autorizou.
- Automatizar contas pode contrariar os termos de uso de cada rede. Use nas suas contas, por sua
  conta e risco.

## Licença

[GPL-3.0](LICENSE). Quem distribuir uma versão modificada tem de abrir o código também.
