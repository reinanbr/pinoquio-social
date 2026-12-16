# Changelog

O que mudou no Pinóquio Social, do mais novo para o mais velho. Cada entrada diz o que o robô
aprendeu com os posts, os logs, os bloqueios e os erros, e o que passou a fazer diferente.
Datas no horário de Brasília.

## 16/12/2026 (noite): VPN "ligada" sem túnel

### O que aconteceu
- Entre 16:13 e 18:31 a VPN caiu. O app eEagle VPN voltou a "Tap to Connect", mas o Android
  continuou dizendo "VPN ativa". A checagem do robô só olhava o Android e o país de saída, e o
  Brasil está liberado desde 08/12. Por isso 3 posts saíram pela internet de casa, não pela saída
  escolhida (Estados Unidos, Seattle): phyjs às 18:31 e às 19:10, gpcvsf às 20:07. O log do
  Android só guarda as últimas horas e não mostra por que o app caiu.
- Ao investigar, achei dois defeitos do próprio robô:
  - **Ler o app derrubava a VPN.** O robô abre qualquer app com "force-stop" antes, para não cair
    numa tela pela metade. No app da VPN, isso mata o serviço do túnel: até o `./eq vpn status`
    desconectava.
  - **"Ligada" cedo demais.** Ao conectar, qualquer texto diferente de "Tap to Connect" contava
    como ligada, até o "Securing your connection…". O robô saía do app antes do fim, e a
    conexão não ficava.

### Corrigido
- O app da VPN é aberto sem "force-stop" (`abrir_app(..., parar=False)`). "Ligada" só vale com
  "Tap to Disconnect" na tela, e o país de saída é consultado 3 s depois.
- Novo `publicacao.vpn.pais_local` (BR no phyjs e no gpcvsf). Se a VPN aparece ligada mas a
  internet sai pelo país do próprio celular, o robô sabe que não há túnel. Antes de publicar, ele
  reconecta pelo app, sempre no servidor escolhido nele (`vpn_app.reconectar`). Se continuar sem
  túnel, não publica (`exigir: true`) e tenta de novo na próxima rodada.
- Testado no celular. O robô derrubou a VPN de propósito (o mesmo estado das 18:31), percebeu,
  reconectou em Seattle em 18 s, e a saída continuou pelos EUA 30 s depois. Dois
  `./eq vpn status` seguidos não derrubam mais a conexão.

## 16/12/2026 (madrugada): os 12 Shorts do phyjs que não estavam no ar

### Feito no canal (a pedido)
- Apagados do canal do phyjs no YouTube os 12 Shorts que não estavam no ar:
  - 9 parados em "O limite diário de envios foi alcançado" (Método de Euler, Relação de Euler,
    Paralaxe, Identidade de Euler, Equação da Onda, Céu Azul, Céu da Semana 13–19 dez., Regra dos
    Trapézios, Juros Compostos);
  - 3 bloqueados por direitos autorais (Velocidade de Escape, Kepler, Hubble).
  - Os 10 Shorts que estavam no ar continuam lá. No histórico, as versões apagadas ficam como
    `<pasta>#antigo:youtube` (status `apagado`).

### Novo
- **Fila de reenvios** (`publicar.ST_REENVIAR`, `piloto.reenviar`). Um vídeo apagado a pedido
  para subir de novo fica com status `reenviar` e `reenvio: true`, fora da fila normal:
  - o piloto reenvia um por vez, nas folgas: sem post do dia vencido, longe do próximo horário
    (`automacao.reenvio_folga_min`, 45 min) e com `automacao.reenvio_intervalo_min` (120 min)
    desde o último reenvio da rede;
  - cada rede tem a sua cota (`publicacao.redes.<rede>.reenvios_por_dia`; o YouTube do phyjs, 4),
    separada do `max_por_dia` dos posts normais. Assim os vídeos novos não perdem a vaga do dia;
  - reenvio não respeita `atraso_max_dias` (o vídeo é velho de propósito) e, se não couber hoje,
    espera o dia seguinte (nunca vira "pulado");
  - à mão: `./eq publicar --data D --post S --redes youtube --reenvio`;
  - `./eq piloto --status`, o relatório de logs e o painel mostram os reenvios na fila.
- Os 12 Shorts voltam em 3 dias. Os 8 com mais de 60 s vão sem a trilha: com ela, o YouTube
  bloquearia, como bloqueou os 3. Os 4 de até 60 s vão com a trilha.

### Aprendido e corrigido
- **Instagram em "Processando…" (16/12, 09:13).** Depois do "Avançar", o Instagram ficou mais de
  50 s processando o vídeo (0,999… = 1, 29 s). O passo da legenda desistiu e contou erro. Agora,
  enquanto o app mostra "Processando…", a espera de qualquer passo continua, até 3 min a mais.
- **Kwai do phyjs pausado** (`ativo: false`). A sessão da conta expirou em 15/12 e o robô não faz
  login. Cada post gastava 3 tentativas trocando de conta à toa. Volta quando o usuário entrar de
  novo na conta pelo celular.
- **Desbloqueio do celular (16/12, 09:01).** O post das 09:00 do phyjs não saiu: "o celular
  continua na tela de bloqueio". O PIN estava certo. O Android registrou a senha às 09:01:31, sem
  nenhuma tentativa errada. Mas o robô conferia uma única vez, 2 s depois de digitar, e o
  desbloqueio ainda não tinha terminado (no teste, levou ~3 s). Agora ele espera até 10 s. O PIN
  continua sendo digitado só uma vez por rodada.
- **Métricas, perfil vazio logo depois da troca de conta.** Na leitura das 23:40 de 15/12, o
  TikTok do gpcvsf acabou de trocar de conta e ainda não mostrava a grade do perfil: a leitura deu
  0 vídeos. Agora, com a grade vazia, o robô espera e lê de novo (até 3 vezes). Se continuar
  vazia, salva a tela. Uma leitura vazia não apaga as leituras anteriores.
- **Log do YouTube.** O passo se chamava "descrição (com o crédito da música)" até nos envios
  sem trilha (mais de 60 s), cuja descrição não tem a linha "Música:". Agora se chama só
  "descrição".
- **Conferência do Short no canal.** Em 16/12, 2 dos 8 envios ao YouTube (phyjs 09:32, gpcvsf
  16:13) não apareceram na aba Shorts nas 2 olhadas feitas logo depois do envio (~25 s de
  intervalo). Os outros 6 apareceram. Agora são 3 olhadas, a última cerca de 1 min depois. Se
  ainda não achar, o log mostra os títulos que estavam no topo da aba, para separar "o YouTube
  ainda processa" de "o título não bate". As métricas das 23:40 continuam confirmando à noite.

## 15/12/2026 (noite): aprender com os posts

### Novo
- **Métricas** (`./eq metricas`, `phyjs/eqpost/metricas.py`). O robô lê no celular as
  visualizações de cada post no perfil de cada app e grava tudo em `metricas.json`, na pasta da
  marca:
  - **YouTube**: aba Shorts do canal. O vídeo é achado pelo título;
  - **TikTok, Kwai e Instagram** (aba Reels): o vídeo é achado pela ordem dos envios que estão
    no ar. Rascunhos e fixados são pulados.
  - O X fica de fora: a lista do perfil não mostra as visualizações.
- **Aprendizado** (`./eq aprender`, `phyjs/eqpost/aprendizado.py`). Cada leitura vira um índice
  (visualizações ÷ mediana da rede). A nota de cada característica (horário, tipo, categoria,
  template, visual, duração, música) é encolhida para 1 quando há poucos vídeos. O resultado vai
  para `aprendizado.json` (pesos) e `aprendizado.md` (resumo para ler):
  - os vídeos de maior alcance em cada rede;
  - o que pesa a favor e contra;
  - os Shorts que não estão no ar;
  - os erros mais comuns da semana no `piloto.log`.
- **Pesos no rodízio**. Com pesos aprendidos, o visual do phyjs e do gpcvsf é sorteado por peso,
  de 0,5 a 2, sem repetir no mesmo dia. No horário geo do gpcvsf, satélite e bacia deixam de
  alternar dia sim, dia não. Nenhuma opção sai do rodízio. Sem dados, tudo segue como antes, e
  `estilos.aprender: false` desliga os pesos no phyjs.
- **Timer `pinoquio-metricas`** (23:40, depois da janela de publicação): lê as métricas das duas
  marcas e refaz o aprendizado.
- **Relatório de logs do dia** (`painel/relatorio.py` → `relatorios/AAAA-MM-DD.md`, timer
  `pinoquio-relatorio` a cada 30 min, link no painel). Traz um resumo por marca, a tabela
  vídeo × rede, os pendentes, cada erro com a tela salva e a linha do tempo.

### Aprendido e corrigido
- **YouTube, bloqueio por direitos autorais.** O YouTube bloqueia ("Bloqueado · Direitos
  autorais") Short com mais de 60 s que tenha música protegida. Aconteceu com o Hubble (76 s), o
  Kepler e a Velocidade de Escape, todos com a trilha do Zimmer. Agora, acima de 60 s, o YouTube
  recebe a versão sem a trilha (`video_sem_trilha.mp4`), e a linha "Música: …" sai da descrição
  (`sem_trilha_acima_s`).
- **YouTube, "O limite diário de envios foi alcançado".** Nove Shorts do phyjs marcados
  "publicado" nunca saíram: a madrugada de 14/12 mandou 7 seguidos, e o limite derrubou os
  outros dois do dia. Agora:
  - depois de cada envio, o robô procura o Short no canal; se ele não saiu ou foi bloqueado, o
    envio vira "verificar" com o motivo;
  - os antigos foram corrigidos no histórico pela leitura das métricas;
  - o YouTube das duas marcas passou a ter `max_por_dia: 4` e `pausa_apos_recusa_h: 24`.
- **Kwai, sessão expirada.** A sessão do PhyJs.org caiu, e escolher a conta abria "Bem-vindo ao
  Kwai · Faça login". O robô agora reconhece a tela de login, volta para a conta que estava ativa
  e avisa; ele não faz login. Uma troca que não pega ganha uma segunda tentativa.
- **Kwai, menu ⋮.** Com o menu aberto, "fechar um aviso" fechava o menu junto. Os passos dentro
  do menu agora não fecham nada (`sem_avisos`).
- **Toque e janelas flutuantes.** O toque desvia da bolinha flutuante "ganhe moedas" do Kwai.
- **Instagram, conferência do reel:**
  - se a fileira de miniaturas sai da tela, o robô rola o perfil antes de desistir;
  - o log guarda o motivo de cada miniatura tentada (antes, uma tentativa vazia apagava o
    motivo real).
- **Instagram, grade de reels.** O deslize "humano" lento, começando em cima de uma miniatura,
  não rola a grade. A leitura de métricas usa um deslize curto e rápido e espera o perfil
  recarregar.

### Na operação (fora do código)
- Foto e bio do Instagram copiadas para TikTok, X, Kwai e YouTube do phyjs e do gpcvsf, menos o
  Kwai do phyjs, que tem a sessão expirada.
- No X, o emoji ♾️ não é aceito na bio; foi trocado por ∞.

## 15/12/2026 (manhã)
- `16152ed` Kwai: nenhum aviso é fechado com o menu ⋮ aberto na troca de conta.
- `67c4645` Instagram: sem miniatura de reel na tela, rola o perfil antes de desistir e guarda a
  tela.
- `ca691ab` Relatório de logs do dia, sessão expirada no Kwai e conferência do reel com o motivo
  certo.
- `c7cc4a8` Relatório de turno de 15/12.

## 14/12/2026
- `baaa225` **Pinóquio Social**: as cinco marcas (phyjs, gpcvsf, invest, ilumitvale, cminme) num
  só projeto aberto (GPL-3.0). Dados pessoais só no `.env`.
- `2e081c5` Imagem de pré-visualização do link (og:image).
- `bf9b946` Legenda do Kwai à prova de tela atrasada; a barra de progresso decide se o reel está
  "cortado"; pilotos rodando pela pasta nova.
- `8175632` Painel ao vivo: a linha do tempo do dia, marca por marca e rede por rede.
- `33e4d04` Painel com chave secreta e túnel para ver de fora de casa.
- `afd8fc5` gpcvsf: o piloto respeita as regras por rede do publicador; o Instagram pausa 24 h
  depois de uma recusa.
- `123399b` Instagram: o toque no reel vai só na parte visível acima da barra do app.
