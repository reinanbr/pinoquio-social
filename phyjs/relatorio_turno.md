# Relatório de turno: phyjs (eqpost) e gpcvsf (datapost)

Turno: **13/12/2026, 13h → 14/12/2026, 06h**. O relatório do gpcvsf está em
`gpcvsf/relatorio_turno.md`. A parte 2 deste arquivo descreve o sistema inteiro como ele
funciona agora.

---

## Parte 1: o turno

### Resumo

- Os atrasados do phyjs de 10 a 13/12 foram publicados no TikTok, no X, no Kwai e no YouTube.
  Ficaram de fora o boletim do céu de 13/12 (na fila deste turno) e o Kwai do blue_sky
  (1 tentativa com erro, refazendo).
- O Instagram do phyjs recusou todo envio de 23:32 de 13/12 até a madrugada de 14/12 ("Não
  postado"). Às 07:37 de 14/12 uma tentativa única, pelo IP dos EUA, **saiu**: perfil de 60 para
  61 posts, reel inteiro (55,2 s medidos pela barra de progresso no app) e com legenda. O
  Instagram voltou ao piloto às ~10h de 14/12 (pedido do usuário): 1 por dia, só vídeos novos,
  a partir de 15/12. **Não dá
  para dizer que a VPN resolveu**: as recusas da madrugada aconteceram com a VPN já ligada (saída
  pelo Brasil). Veja "Instagram do phyjs e a VPN", abaixo.
- Amazônia do gpcvsf trocada nas 5 redes: a nova (Sentinel-2C, 03/09, cena inteira) saiu entre
  06:33 e 07:24 de 14/12, e a antiga (Sentinel-2A, 28/10, ~2,4% sem imagem) foi apagada entre
  07:59 e 08:11, conferindo na tela, em cada rede, que era a versão antiga.
- Tudo é conferido antes de subir. Um verificador barra vídeo incompleto, conteúdo cortado pelo
  celular e imagem com falha. Ele foi revisado neste turno e passou a ser obrigatório para as
  duas marcas.
- **A partir de agora: 3 vídeos por dia por marca, sozinho.** Um vídeo novo só sai no próprio
  dia. De dias anteriores, o piloto só completa as redes que faltaram.
- O toque no celular ficou mais humano. Ele usa a rolagem gravada do próprio usuário, mira e
  duração variam em cada toque, e nenhum toque vira toque longo.

### Publicações do phyjs no turno (horário de Brasília)

| Vídeo | Instagram | TikTok | X | Kwai | YouTube |
|---|---|---|---|---|---|
| 10/12 gauss_sum | 13/12 21:33 | 21:37 | 21:39 | 21:42 | 21:45 |
| 10/12 eq_area_circulo | 13/12 21:48 | 21:53 | 21:55 | 21:58 | 22:01 |
| 10/12 wien_law | cortado (ver pendências) | 13/12 20:31 | 20:34 | 20:37 | 20:40 |
| 11/12 monte_carlo_pi | 13/12 22:18 | 22:06 | 22:08 | 22:12 | 22:15 |
| 11/12 eq_energia_cinetica | 13/12 22:54 | 22:58 | 23:01 | 23:06 | 23:09 |
| 11/12 escape_velocity | recusado | 14/12 02:21 | 01:56 | 02:26 | 02:31 |
| 12/12 euler_method | pausado | 14/12 02:45 | 02:50 | 02:54 | 02:59 |
| 12/12 eq_euler_poliedros | recusado | 14/12 05:44 | 03:21 | 03:25 | 03:29 |
| 12/12 parallax | pausado | 14/12 03:42 | 03:47 | 03:52 | 03:57 |
| 13/12 euler_identity | pausado | 14/12 04:10 | 04:14 | 04:19 | 04:23 |
| 13/12 eq_onda | pausado | 14/12 04:35 | 04:39 | 04:43 | 04:47 |
| 13/12 blue_sky | pausado | 14/12 05:01 | 05:05 | erro 1/3, refazendo | 05:14 |
| 13/12 Céu da Semana (13–19 dez.) | pausado | na fila (≈06:05) | na fila | na fila | na fila |

### Problemas encontrados e correções (commits)

| Problema | Correção |
|---|---|
| Wien saiu cortada no Instagram (~16 s de 57 s) | Instagram passou a abrir pela galeria do app e a conferir a duração da miniatura, o contador de posts e o reel assistido (`b3b49f2`, `b7f5da0`, `99d6897`) |
| Instagram responde "Não postado · Tentaremos novamente" | Toca em "Tentar novamente" até 3 vezes (`7ef3dc4`); como a conta seguiu recusando, Instagram **pausado** (`67c5e2e`) |
| O ensaio verificou a Wien enquanto o render ainda escrevia o vídeo | Marca `.gerando`: publicar/verificar espera o render terminar (`8a0762a`) |
| Toque com tremor durava mais de 0,5 s e virava toque longo (abria a troca de contas) | Toque com tempo contado no relógio, 120–270 ms (`6e486b0`) |
| Robô com cara de robô | Rolagem gravada do usuário (61 gestos), mistura de dois gestos, escala/inclinação/tremor aleatórios, pausas do próprio usuário; aquecimento de 3 a 11 deslizes (`8a0762a`) |
| TikTok: pop-up "Siga seus amigos" cobria a aba Perfil | Fecha com Voltar (`49bed43`) |
| TikTok: banner "Continuar editando esta publicação?" cobria a busca de sons | Fecha o banner também na busca de sons (`7369861`); validado às 05:44 |
| Boletim do céu: rótulo "Lua · quarto crescente" saía da carta (reprovado 2×) | Rótulos sempre dentro da moldura e desviando dos astros (`869b3b0`) |
| Kepler (14/12) reprovado por engano: a moldura fina do visual, com contraste no limite, "piscava" | Verificador mede a decoração com metade do contraste e 1 px de folga; os 5 vídeos com corte de verdade continuam reprovados (`4f64ade`) |
| Piloto ia soltar ~10 vídeos num dia para zerar atrasados | 3 por dia por marca: `atraso_novos_dias: 0` (`4f64ade`) |
| Instagram do phyjs: bloqueio de envios depois de uma rajada | Limite por rede: `instagram.max_por_dia: 1`. Quando reativado, só o 1º vídeo do dia vai para o Instagram; os outros ficam como "pulado" (não acumulam) |
| Limite de 1/dia contava as recusas da madrugada ("verificar") e barrou a tentativa pedida | Conta só o que saiu de verdade (status "publicado") |
| VPN: ligar/desligar à mão | `./eq vpn [status\|ligar\|desligar]` pelo app eEagle VPN, gravado com o usuário; o publicador liga a VPN sozinho se estiver desligada |
| Instagram (gpcvsf, 06:33): o robô deu "legenda não apareceu", mas o reel tinha subido **sem legenda**; o piloto ia mandar de novo | Legenda colada pelo "Editar" do próprio reel (07:55). Os toques no "Avançar" do editor exigem a descrição "Avançar"; e, se um envio der erro mas o perfil ganhar post, vira "verificar" (não repete) |
| YouTube: a lista "Trocar de conta" sumiu da acessibilidade e a troca para o gpcvsf falhava | O nome da conta é achado pela imagem (`assets/celular/youtube_conta_*.png`), testado no ensaio e no envio de 07:22 |
| Se o Instagram fosse religado, o piloto mandaria primeiro os atrasados (simulado: o 1º seria o euler_method de 12/12), não o vídeo novo do dia | Regra por rede `atraso_max_dias: 0` no Instagram do phyjs: só recebe vídeos do próprio dia; os de dias anteriores ficam "pulado" |
| Depois da 1ª recusa da madrugada vieram mais 3 tentativas em 2 h, todas recusadas | `pausa_apos_recusa_h: 24` no Instagram do phyjs: uma recusa ("Não postado" ou perfil sem o post a mais) faz a rede descansar 24 h; o 1º post que sair encerra a pausa |
| O limite de 1 por dia só era aplicado com o celular já acordado (o piloto acordaria o celular só para anotar "pulado") | Atraso, limite por dia e pausa viraram uma regra só (`fora_da_rede`), que o piloto também consulta antes de escolher o post |
| Não dava para saber por qual país a internet saía em cada envio antigo | Cada registro em `publicacoes.json` guarda `saida_internet` (país, cidade e VPN ligada ou não) |
| A conferência no app gravava o perfil em vez do reel: o toque seco (`d.click`) na miniatura parou de abrir o reel ("o vídeo na tela não foi reconhecido": gpcvsf 10:43 de 14/12, e provavelmente o phyjs das 07:39) | Toque humano na parte de cima da miniatura, com uma 2ª tentativa; se não abrir, o aviso diz isso. Testado no próprio código do robô às 14:38 (gpcvsf: inteiro, 20,6 s pela barra) e às 14:41 (phyjs: inteiro, 55,0 s pelos quadros) |
| Globo do tempo do gpcvsf (14/12, 15:01): a conferência no app disse "cortado, recomeça em ~15 s", mas o reel estava inteiro (conferido à mão: 20,2 s pela barra, quadros até 20,0 s). O globo quase igual em várias cenas fez um quadro do meio parecer o começo | A barra de progresso também arbitra o "cortado" dos quadros (`conferir.pela_barra_se_preciso`): se ela mede a duração do arquivo, vale "completo"; num corte de verdade ela confirma o corte |
| TikTok e Kwai do globo (14/12, 15:03 e 15:07): no "olhar o feed" antes de publicar, o TikTok abriu o menu de um vídeo e o Kwai entrou numa live; a aba Perfil ficou escondida e o post não saiu | `garantir_conta`: se a aba Perfil não aparece, volta duas vezes e tenta de novo; se nem assim, fecha o app e abre de novo, sem rolar o feed |
| Kwai do globo (14/12, 15:36): a tela da legenda abriu atrasada, o robô tocou de novo no "Próximo" e o campo ficou com um "g" solto; nem colar nem escrever entraram | `Celular.escrever`: campo com texto que não é o nosso é limpo antes; colar/escrever ganham uma 2ª rodada com o campo limpo; e o texto tem de começar pela legenda (nada de letra solta antes), senão o post não sai |
| Conferência no app "inconclusiva" no reel do eq_onda (fundo de papel liso, quadros parecidos) | Reserva pela barra de progresso do app (`conferir.pela_barra`): duração = largura da tela ÷ velocidade da barra. Testada nas capturas de 14/12: 55,3 s medidos, 55,3 s no arquivo; nas capturas sem reel tocando, não acha nada. Só diz "cortado" abaixo de 85% do arquivo |

Além disso, o Kwai do blue_sky falhou às 05:08. Não foi o robô: o celular recebeu toques de fora
(6 toques rápidos no botão Início e um toque duplo na tela inicial, que apaga a tela). Ainda
restam 2 tentativas, e ele foi posto na fila de novo.

### Instagram do phyjs e a VPN (revisão de 14/12, 09:48)

Situação no app às 09:48:
- O reel das 07:37 ("O seu Wi-Fi e a sua rádio FM obedecem à mesma equação") continua no ar. O
  perfil tem 61 posts e 877 seguidores.
- Esse reel tem **7 visualizações** em ~2 h 10 min. O anterior (13/12, 22:54) tem 37. É cedo
  para dizer se o alcance caiu.
- Depois dele o robô não mandou mais nada ao Instagram. A rede foi religada às ~10h (o 1º envio
  pelo piloto será em 15/12, 09:00).

As tentativas e por onde a internet saía:

| Hora (14/12) | Saída da internet | Resultado |
|---|---|---|
| 01:32 | Brasil, VPN ligada | recusado ("Tentar novamente") |
| 01:50 | Brasil, VPN ligada | recusado (perfil continuou com 60) |
| 03:15 | Brasil, VPN ligada | recusado (perfil continuou com 60) |
| 06:24 | saída trocada para EUA (Seattle), escolha do usuário | — |
| 06:26 | cache do Instagram limpo (a conta continuou logada) | — |
| 07:32 | EUA (Seattle), VPN ligada | **saiu** (60 → 61, inteiro, com legenda) |

Conclusão:
- Só ligar a VPN não evitou o bloqueio: as 3 recusas foram com ela ligada.
- O envio que passou veio depois de 3 mudanças juntas: saída pelos EUA, cache limpo e ~4 h sem
  tentar. Com uma tentativa só depois disso, não dá para separar o efeito de cada uma.
- Palpite, sem prova: foi o tempo. O bloqueio veio depois de muita atividade numa noite
  (4 posts apagados e 7 envios em 9 h, o mesmo vídeo da Wien 3 vezes), o que parece um bloqueio
  temporário contra spam.
- Não se sabe se sair pelos EUA muda para quem o Instagram mostra os reels de uma conta
  brasileira.
- Para descobrir: voltar devagar (1 por dia) e comparar `saida_internet` com o resultado de cada
  envio, que agora fica registrado.

### Dia 14/12, pelos pilotos (até 14:45)

- phyjs: trapezoidal_rule (09:05–09:20) e eq_juros_compostos (12:35–12:53) no TikTok, X, Kwai e
  YouTube; Instagram fora por limite (o eq_onda já tinha saído às 07:37). Falta o kepler_third_law
  (18:30).
- gpcvsf: clima de 14/12 (Pantanal) nas 5 redes, 10:44–11:00. O Instagram foi conferido à mão às
  14:38: inteiro (20,6 s de 20,6 s) e com legenda. Faltam 15:30 e 20:00.
- Tudo saiu pela VPN, saída EUA (Seattle). O celular esquentou duas vezes (status térmico 3) e
  descansou de tela apagada, como previsto.
- gpcvsf, 4º post pedido pelo usuário: globo do tempo (chuva no Brasil). Instagram 15:01 (inteiro,
  conferido à mão), X 15:06, YouTube 15:11, TikTok 15:23 (2ª tentativa). Kwai: 2 tentativas com
  erro (aba Perfil escondida por uma live; depois a legenda não entrou); falta 1, com o código
  corrigido.

### Pinóquio Social: um só projeto (14/12, 15:40)

- As cinco marcas viraram um só projeto aberto, o **Pinóquio Social** (GPL-3.0, pt-BR, público
  no GitHub como `reinanbr/pinoquio-social`). Cada marca é uma pasta: `phyjs/`, `gpcvsf/`,
  `invest/`, `ilumitvale/`, `cminme/`.
- PIN do celular, contas de cada rede e número de série saíram do código e foram para o `.env`
  da raiz, que fica fora do git (modelo em `.env.example`).
- Às 15:41 os pilotos antigos foram parados, sem nenhum post em andamento.
- Às 15:43 os pilotos voltaram pela pasta nova (`deploy/instalar.sh`), com o histórico de
  publicações, os vídeos gerados e as músicas copiados. As cinco marcas leram o histórico certo:
  - phyjs: último post às 12:53;
  - gpcvsf: próximo, o post das 15:30.
- As pastas antigas ficam como backup e não são mais usadas.

### Tarde de 14/12, pela pasta nova (15:45–16:45)

- **Rio Doce (gpcvsf, 15:30)**: 1º post feito pela pasta nova, saiu nas 5 redes entre 15:52 e
  16:25. O celular chegou ao nível térmico 3 duas vezes e descansou de tela apagada.
- **Kwai com a correção da legenda**: no Rio Doce (16:11), legenda colada de primeira. No globo
  (3ª e última tentativa, 16:39) a tela da legenda demorou de novo; o robô percebeu, tocou outra
  vez e colou a legenda certa. **O globo ficou completo nas 5 redes.**
- **Conferência do reel no Instagram**: às 15:52 nenhum dos 3 toques abriu o reel. Causa provável:
  as miniaturas ficam no pé do perfil (y≈1578 numa tela de 2340) e a barra flutuante do app começa
  em y≈2047; quando o topo do perfil cresce, a fileira desce para trás da barra. Agora o toque vai
  só na parte visível acima da barra, e o perfil rola para cima se sobrar pouco. Testado às 16:42
  no reel do Rio Doce: inteiro (14,5 s de 15,8 s).
- **Pausa depois de recusa no gpcvsf**: ligada (Instagram, 24 h), com o piloto do datapost usando
  as mesmas regras por rede do publicador.
- **Painel ao vivo** (`painel/`): linha do tempo do dia por marca e rede, com chave secreta;
  `painel/tunel.sh` abre um túnel para ver de fora de casa.

### 15/12: o 1º dia inteiro pela pasta nova

O relatório de logs automático deste dia (e de cada dia daqui para a frente) fica em
`relatorios/AAAA-MM-DD.md`, fora do git. Ele é refeito a cada 30 min e está no painel, no link
"relatório de logs".

- **phyjs**:
  - Bhaskara (09:00): 5 redes. O Instagram voltou com o reel conferido inteiro (55,5 s de 55,7 s);
    o Kwai saiu na 2ª tentativa.
  - Calorimetria (12:30): 4 redes; o Instagram ficou fora pelo limite de 1 por dia.
  - Hubble (18:30): TikTok, X e YouTube. O **Kwai falhou 3 vezes**.
- **gpcvsf**: o globo de tempestades (10:30) e a geo (15:30) saíram nas 5 redes. O post das 20:00
  é o próximo.
- **Kwai, troca de conta às 09:24**: com o menu ⋮ aberto, o robô "fechou um aviso" (o X de uma
  propaganda) e o toque fechou o menu. Agora os passos dentro do menu não fecham nada
  (`sem_avisos`).
- **Kwai, sessão do PhyJs.org expirada (desde a tarde)**: na lista "Alternar Conta" ela aparece em
  cinza. Escolhê-la abre "Bem-vindo ao Kwai · Faça login", e por isso o Hubble falhou 3 vezes em "a
  troca não deu certo". Agora o robô reconhece a tela de login, volta para a conta que estava
  ativa e avisa no log. **O robô não faz login: é preciso entrar de novo na conta PhyJs.org no
  Kwai pelo celular.** Até lá, o Kwai do phyjs falha com essa mensagem e o gpcvsf segue normal.
- **Instagram, conferência do reel**:
  - às 10:42 a fileira de miniaturas saiu da tela; agora o perfil rola antes de desistir;
  - às 15:44 o motivo real da 1ª miniatura era apagado pela tentativa numa 3ª que não existia;
    agora o log guarda o motivo de cada miniatura.
  - Conferido à mão às 10:59: o globo toca inteiro (20,2 s de 20,2 s).
- **Memória do PC**: às 15:38 a renderização do gpcvsf (Python 1,4 GB + ffmpeg 0,6 GB, num PC de
  3,6 GB) deixou só ~220 MB livres. Os pilotos seguiram, mas o Claude Code encerrou uma espera em
  segundo plano.

### Pendências e decisões do usuário

1. **Instagram do phyjs.** Resolvido: **religado no piloto em 14/12, ~10h**, a pedido do usuário.
   Volta só com os vídeos novos: 1 por dia, só vídeos do próprio dia e pausa de 24 h depois de
   uma recusa. Como o eq_onda já saiu hoje (07:37), os vídeos de 14/12 ficam fora do Instagram e o
   1º a ir é o das 09:00 de 15/12 (quadratic_formula). Os atrasados não vão (para mandar, tirar
   `atraso_max_dias`). Seguem "verificar" (o robô não tenta de novo): wien_law, escape_velocity e
   eq_euler_poliedros.
2. **Reels cortados da Wien** no Instagram (13/12, 20:27 e 23:22). Seguem no ar. Apagar precisa
   do OK do usuário.
3. **Amazônia (gpcvsf).** Resolvido: nova nas 5 redes, antiga apagada nas 5 (pedido do usuário).
4. **Domingo.** O boletim do céu é um 4º vídeo do phyjs, às 21:00. Para ficar só em 3, basta
   tirá-lo da agenda.
5. **Pausa depois de recusa no gpcvsf.** Resolvido em 14/12, 16:40: Instagram com 24 h, e o piloto
   do datapost usa as regras por rede do publicador.
6. **Kwai do phyjs: entrar de novo na conta PhyJs.org** (a sessão expirou em 15/12). Depois disso,
   o Hubble pode ir para o Kwai à mão:
   `./eq publicar --data 2026-12-15 --post conceito --redes kwai --refazer-erros`.

---

## Parte 2: relatório total, o que o projeto faz agora

### Visão geral

Dois projetos produzem vídeos curtos verticais (9:16, 1080×1920) em pt-BR. Um único celular
Android, ligado ao PC por cabo, publica tudo sozinho.

| | phyjs (`phyjs`, eqpost) | gpcvsf (`gpcvsf`, datapost) |
|---|---|---|
| O que é | ciência e matemática animadas com Manim: dedução passo a passo, equação, conceito e, aos domingos, o boletim do céu | dados do planeta: clima, geografia/satélite e comparações de dados (APIs OpenDataset e Geo) |
| Posts por dia | 3, às 09:00, 12:30 e 18:30 (+ domingo 21:00, boletim) | 3, às 10:30, 15:30 e 20:00 (clima, geo, dados) |
| Quando renderiza | com antecedência: hoje + amanhã (timer das 04:00 e piloto) | na hora de publicar, com dados de agora |
| Redes | Instagram (1 por dia, só vídeos novos, desde 14/12), TikTok, X, Kwai, YouTube | Instagram, TikTok, X, Kwai, YouTube |

### Do roteiro ao vídeo (phyjs)

- **Roteiros** em `conteudo/<categoria>/<id>.yaml` com tradução `*.pt.yaml`. A agenda
  (`eqpost/agenda.py`) faz o rodízio de assuntos e formatos.
- **Cenas Manim** em `eqpost/cenas/`. O conteúdo fica numa coluna segura (`LARGURA_UTIL` 6.4,
  câmera deslocada), longe das bordas que os apps cortam e dos botões da direita. Mais curiosidades
  por vídeo, com blocos de texto que não se sobrepõem na troca.
- **Fórmulas** em mathtext, sem LaTeX instalado.
- **Visual** em rodízio de estilos de impressão (papel, lousa, jornal, café…), evitando a cara de
  vídeo de IA.
- **Trilha**: trechos das faixas de `music/`, em rodízio. No TikTok, a mesma faixa é escolhida
  pela biblioteca do app.
- **Boletim do céu**: carta do céu (`eqpost/carta_ceu.py`) com eventos reais da semana, horários
  locais. Os rótulos ficam sempre dentro da carta.

### Verificação de integridade (as duas marcas)

1. **Vídeo** (`eqpost/verificar.py`, critério versão 3), antes de o celular ser usado:
   - abre, tem a duração completa e o último quadro não é vazio;
   - não há conteúdo nas faixas laterais que os apps cortam (7%) nem embaixo dos botões;
   - imagens do pacote não estão truncadas, transparentes nem com faixa vazia;
   - reprovado vai para `saida/.reprovados/`, é refeito uma vez e checado de novo; se falhar de
     novo, não sobe (código 4);
   - um pacote que ainda está sendo renderizado (`.gerando`) é esperado, nunca verificado pela
     metade.
2. **Imagem de satélite** (gpcvsf): a área mostrada precisa ter ≥ 99,9% de imagem real. Senão a
   caixa desliza para o lado com dados ou outra cena é tentada; se nada servir, o tema é trocado.
3. **Gráficos e cartas**: o verificador de vídeo enxerga os pixels finais, então rótulo ou eixo
   que sai da área segura reprova o vídeo. Foi assim que pegou o boletim do céu.
4. **Post** (no celular):
   - a conta certa é conferida antes de publicar e a legenda colada é checada (um texto errado
     não é publicado);
   - a duração na galeria precisa bater com o arquivo;
   - o robô espera o envio terminar com o app aberto;
   - no Instagram, também confere o contador de posts e assiste ao reel publicado
     (`eqpost/conferir.py`), comparando quadro a quadro com o arquivo; se os quadros não decidem,
     mede a duração pela barra de progresso do app; o que não bate fica como "verificar" e não é
     repostado sozinho.

### Publicação pelo celular

- `eqpost/publicar.py`, `eqpost/apps_celular.py` e `eqpost/celular.py`, com uiautomator2 por adb.
- O robô:
  - desbloqueia o celular com o PIN guardado fora do git (`PIN_CELULAR` no `.env`);
  - confere a VPN, que é obrigatória, e liga pelo app eEagle VPN se estiver desligada (`./eq vpn`). Desde 14/12, 06:24, a saída é pelos EUA (Seattle), servidor escolhido pelo usuário;
  - abre cada app, confere a conta e trata os avisos e anúncios conhecidos;
  - publica e registra em `publicacoes.json`, com o país por onde a internet saía;
  - respeita as regras de cada rede (`publicacao.redes.<rede>`): `max_por_dia`,
    `atraso_max_dias` (só vídeos recentes) e `pausa_apos_recusa_h` (descanso depois de uma recusa);
  - em falha, salva a tela em `saida/.celular/<data>/` e tenta até 3 vezes ao todo.
- **Toque humano** (`assets/celular/rolagens.json`, `eqpost/gestos.py`):
  - antes de publicar, olha o feed com a rolagem gravada do usuário;
  - a mira, a duração e o tremor de cada toque variam;
  - toque curto nunca passa de ~0,3 s.
- **Uma publicação por vez**: a trava `.publicar.lock` é dividida entre as marcas.

### Automação

- **Timers do systemd** (usuário), instalados por `deploy/instalar.sh` (na raiz do projeto):
  - `eqpost-piloto.timer` e `datapost-piloto.timer` (a cada 10 min);
  - `eqpost.timer` (gera hoje e amanhã às 04:00);
  - `eqpost-termico.service` (temperatura).
- **Regra do dia**:
  - publica só dentro da janela das 07:30 às 23:30;
  - pelo menos 20 min entre posts da mesma marca;
  - 3 vídeos novos por dia por marca;
  - atrasados só completam redes que falharam.
- **Temperatura** (`eqpost/termico.py`):
  - CPU quente congela os pilotos;
  - celular quente fica de tela apagada até esfriar;
  - entre publicações, o celular descansa 8 min de tela apagada.

### Como acompanhar

```bash
./eq piloto --status                          # phyjs: o que está na fila
python3 -m datapost piloto --status           # gpcvsf (em gpcvsf)
tail -f saida/piloto.log                      # o que o piloto fez (cada projeto tem o seu)
./eq verificar --data AAAA-MM-DD              # rodar o verificador à mão
systemctl --user list-timers                  # próximas rodadas
```
