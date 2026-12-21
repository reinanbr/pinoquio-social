# Changelog

O que mudou no Pinóquio Social, do mais novo para o mais velho. Cada entrada diz o que o robô
aprendeu com os posts, os logs, os bloqueios e os erros, e o que passou a fazer diferente.
Datas no horário de Brasília.

## 21/12/2026: busca de sons do TikTok ainda mais lenta

- Às 09:11 a lupa da busca de sons levou 22 s para aparecer (limite de 25 s) e o campo de busca
  levou 29 s (limite de 35 s). O post saiu de primeira, mas perto do limite. Desde 19/12 as medidas
  vêm subindo: campo em 9, 13, 19, 20 e agora 29 s.
- As esperas passaram para 45 s (lupa) e 50 s (campo). Quando o elemento aparece antes, o robô
  segue na hora, sem esperar o resto.

## 20/12/2026: busca de sons lenta no TikTok; rio repetido no gpcvsf

### Novo: 30 roteiros do phyjs
- A geração da madrugada avisou que só restavam 2 roteiros inéditos por post, e `reciclar` está
  desligado: a partir de 24/12 o phyjs ficaria sem vídeo. Pedido do usuário: escrever mais.
- 10 provas (ordem 16 a 25): série harmônica, bisseção para √2, apertos de mão, derivada de x²,
  Arquimedes e o π, ângulos de um polígono, soma dos quadrados, série de Leibniz, subconjuntos e
  soma dos cubos.
- 10 equações: densidade, potência elétrica, Snell, Hooke, queda livre, energia potencial, fator
  de Lorentz, Coulomb, pêndulo e volume da esfera.
- 10 conceitos: Monty Hall, trovão depois do raio, o que é π, estações do ano, água fervendo na
  altitude, infinitos maiores, buraco negro, efeito Doppler, número de ouro e noite escura (Olbers).
- Seguem o aprendizado: mais matemática e vídeos de 35 a 57 s pelo `./eq validar` (acima de 60 s
  rendem menos). Só fatos conhecidos e conferidos, sem números duvidosos.
- Fórmulas largas: a prévia da série harmônica mostrou que uma fórmula de largura 177 (mathtext,
  10 pt) fica pequena demais no vídeo. A maior já publicada tem 165. As três novas acima disso
  viraram duas linhas ou ficaram mais curtas.
- Agora há 44 roteiros inéditos.

### O que aconteceu
- Às 09:10 o TikTok do post da soma dos ímpares falhou com "o campo de busca de sons não
  apareceu", mesmo com a espera de 20 s. O mesmo tinha acontecido em 19/12 às 13:13.
- Nas duas vezes, a tela guardada logo depois do erro mostra o campo "Pesquisar" focado e com o
  teclado aberto. Lendo o arquivo salvo, o robô acha o campo. A leitura ao vivo da tela é que não
  o via durante a espera.

### Corrigido
- **TikTok:** se o campo não aparece e o teclado está aberto, o robô guarda a tela
  (`..._tiktok_som_sem_campo.png`), esconde o teclado com "voltar" e procura o campo mais 10 s.
  Achando, ele toca no campo (o teclado volta) e escreve a busca como sempre.
- **TikTok (09:45):** na 2ª tentativa a busca funcionou, mas "Detach" não estava na biblioteca. Ao
  passar para a reserva S.T.A.Y., o robô deu "a busca de sons não apareceu": a lupa estava na
  tela salva logo depois dos 10 s de espera. Depois de trocar de faixa, a folha de sons demora a
  carregar. A espera pela lupa passou para 25 s, e o log mostra quando a lupa ou o campo demoram
  mais de 8 s, para medir.
- **TikTok (medido):** o campo de busca de sons levou 9, 13, 13 e 19 s para aparecer ao longo do dia.
  A espera passou de 20 para 35 s.
- **TikTok (21:08, Céu da Semana):** o app não abriu o vídeo no 1º compartilhamento. Depois do 2º, o
  robô seguiu direto e esperou só 15 s pelo botão "Adicionar som", e a tela salva mostra o editor
  aberto com o botão logo depois. Agora, depois do 2º compartilhamento, o robô espera o editor de
  novo (45 s), e a espera pelo botão de som passou para 30 s.
- **Céu da Semana reprovado (21:00):** o pacote tinha sido gerado em 13/12, antes da zona segura e
  do rodízio de visuais, e tinha texto embaixo dos botões da direita. A verificação reprovou, o
  robô refez o pacote (visual lousa, 266 s) e publicou. Não há outros pacotes antigos na fila.
- **gpcvsf, rio repetido:** a bacia do Rio Xingu saiu em 19 e 20/12. Desde 15/12 o template do
  slot "geo" é sorteado por peso, e os dois dias de cada par usavam o mesmo índice de rio. O
  satélite já mudava de lugar no dia ímpar, mas a bacia não. Agora a bacia também muda: no dia
  ímpar, o índice anda meia lista. Conferido no plano de 21 a 29/12: nenhum rio nem lugar repete.

## 19/12/2026: VPN que cai com a tela apagada; faixas que faltam na biblioteca do TikTok

### O que aconteceu
- Em 18/12, quatro rodadas (três do phyjs e uma do gpcvsf) acharam a internet do celular saindo
  pelo Brasil com a VPN "ligada". O robô tentou desconectar e conectar de novo, mas não achou o
  botão do app e registrou "não deu para ligar a VPN: o botão da VPN não apareceu".
- Em seguida a conferência já mostrava saída pelos EUA (Seattle), e os posts saíram por lá.
  Nenhum post saiu pelo Brasil.
- Conferido no celular em 19/12, só lendo a tela: com a tela apagada por muito tempo o túnel cai,
  embora o app continue mostrando "Tap to Disconnect". Ao abrir o app, ele religa sozinho: o
  cronômetro do app voltou a 00:00:04 e a saída passou de Brasil para EUA.
- Com a VPN conectada, o botão redondo do app se chama `btnDisConnectAnimation`, e não
  `btnConnectAnimation`. Por isso o robô não o achava para desconectar.
- No TikTok, várias faixas foram dadas como ausentes da biblioteca, e os posts saíram só na 2ª ou
  3ª tentativa, até 40 min depois. A primeira suspeita foi o nome do som ser lido cedo demais,
  ainda com o som anterior. As telas guardadas às 13:33 desmentiram: a busca por "Tick-Tock Hans
  Zimmer" traz mesmo um cover de "Cornfield Chase", o "Cornfield Chase" original e um som qualquer.
  A leitura estava certa; quem falha é a busca do app.
- Pelo log, contando a faixa que faltou de verdade (e não a principal, que é a que aparece na linha
  "não está na biblioteca"): S.T.A.Y. foi achada 7 vezes em 8; Cornfield Chase 5 em 11; Tick-Tock
  e Detach 2 em 5; Mountains 2 em 6; No Time for Caution 3 em 9; Dust 1 em 4.

### Corrigido
- **VPN:** quando o app mostra a VPN conectada, `vpn_app.reconectar` primeiro confere o país de
  saída de novo, até 3 vezes em 12 s. Se o túnel voltou ao abrir o app, segue sem desconectar.
  Só desconecta e conecta de novo se a saída continua pelo país do celular
  (`publicacao.vpn.pais_local`).
- **VPN:** para desconectar, o robô procura o botão `btnDisConnectAnimation` e, se não achar, o
  antigo.
- **TikTok:** depois de tocar num resultado da busca de sons, o robô espera até 8 s o som escolhido
  mudar antes de comparar título e autor. Não era a causa (ver acima), mas fica como proteção para
  o celular quente.
- **TikTok, faixas reservas:** o robô anota em `saida/.celular/trilhas_no_app.json` cada faixa
  achada ou que faltou, por app, já com o histórico do log. Quando a faixa do vídeo falta, as
  reservas vêm primeiro do mesmo compositor e, entre elas, das que o app mais achou (com 1 acerto e
  1 falta de partida, uma faixa nova vale 0,5). Hoje a primeira reserva para Zimmer é S.T.A.Y.
- **TikTok (12:33):** o aviso "Continuar editando esta publicação?" desceu no fim dos 10 s de
  espera e cobriu o campo de busca de sons, e o post da Lei de Ohm falhou na 1ª tentativa. Nas
  outras vezes o aviso veio antes e o robô tocou em "Salvar rascunho" e seguiu. Agora, se o campo
  não aparece e o aviso está na tela, o robô fecha o aviso e espera o campo mais uma vez. Testado
  com a tela salva do erro.
- **TikTok (13:13):** na 2ª tentativa do mesmo post, os resultados 1 e 2 da busca por "Tick-Tock"
  foram lidos como 'Cornfield Chase' (Dorian Marko), e o campo de busca apareceu logo depois dos
  10 s de espera.
  - A espera pelo campo passou para 20 s.
  - Quando um resultado não é a faixa, o log mostra quantos botões vermelhos foram achados e onde
    foi o toque, e a tela é guardada em `saida/.celular/<data>/..._tiktok_som_resultadoN.png`.
    Foram essas telas que mostraram, às 13:33, que a busca do app é que trazia outros sons.
  - Na 3ª tentativa (13:31) o post saiu com a reserva Cornfield Chase.
  - Descartado: o texto vermelho "Procurar" não é confundido com um botão de resultado (conferido
    nas telas salvas).
- **VPN, na prática (12:31):** a saída estava pelo Brasil, o robô abriu o app, o túnel voltou
  sozinho e o post seguiu sem desconectar.

## 17/12/2026 (meio-dia): gpcvsf sem memória para o satélite; site com máquinas ao vivo

### O que aconteceu
- O post das 10:30 do gpcvsf (satélite da Chapada dos Veadeiros em falsa cor, com a Serra dos
  Órgãos como reserva) foi morto por falta de memória 9 vezes, das 10:35 às 11:55. O render de
  satélite chega a ~2,2 GB de RAM mais ~700 MB de swap, e o notebook tem 3,6 GB. As quatro
  primeiras falhas foram durante a minha compilação do site. As outras vieram com o swap ainda
  ocupado e com arquivos temporários antigos no `/tmp`, que é tmpfs.
- Seis renders de satélite tinham dado certo entre 08/12 e 15/12: o que faltou foi folga.
- Pulado às 12h a pedido do usuário (`status: pulado` nas cinco redes).

### Corrigido
- **Render que não termina não repete para sempre.** Uma falha de render não contava como
  tentativa, e o piloto do gpcvsf repetia o mesmo post a cada 10 min.
  - Agora `datapost publicar` conta cada render começado em `saida/.render_falhas.json`, antes de
    começar, porque o systemd mata o piloto junto com o render. A conta zera quando o render
    termina.
  - Na 4ª vez (`datapost.max_falhas_render`, padrão 3), o post é marcado como pulado nas redes
    que ainda não o receberam, e o piloto segue para o próximo.

### Novo (agente do site, `painel/enviar.py`)
- **Máquinas ao vivo.** O agente lê o celular por `adb shell` (só leitura: `/proc`, `dumpsys`,
  `df`): CPU, RAM, tempo ligado, bateria, temperaturas, nível térmico, tela, bloqueio, app na
  frente e armazenamento. O tempo de tela do dia é somado pelo próprio agente.
  - Do notebook: CPU (%), carga, temperatura, RAM, swap, disco, tempo ligado e os pilotos rodando
    ou congelados.
  - Com alguém olhando o site, lê o notebook a cada 10 s e o celular a cada 30 s; sem ninguém,
    60 s e 120 s.
- **Linha do tempo do dia** tirada do `piloto.log`: as rodadas, rede a rede, com início, fim e
  resultado, e as pausas por calor. Uma rodada morta de fora fecha como "interrompida".
- **Vídeos e planejados.** Os vídeos feitos dos últimos 14 dias levam tipo, assunto, visual,
  trilhas, duração e visualizações por rede. Os planejados vêm do `agenda` de cada marca, com
  `nice`, a cada 30 min. Os projetos, com descrição e totais.
- **Capas:** miniaturas de 270 px, enviadas uma vez cada.

## 17/12/2026 (manhã): site pinoquio.reinanbr.com

### Novo
- **Site:** [pinoquio.reinanbr.com](https://pinoquio.reinanbr.com), em Rust, num repositório
  privado à parte (deploy na VPS com `deploy_site` e `autopull`, como os outros sites).
  - **Página pública:** o que o robô faz agora, os vídeos do dia rede a rede, a linha do tempo,
    a VPN e as temperaturas, e as estatísticas de cada marca: visualizações por rede e por dia,
    os mais vistos e os pesos do aprendizado.
  - **`/memame`:** com login, a tela do celular ao vivo, o log de cada marca e os erros da semana.
- **`painel/enviar.py`, serviço `pinoquio-site-agente`:** manda o estado ao site a cada 30 s.
  Antes de sair do notebook, tira as contas e nomes do `.env`, os caminhos de arquivo e a cidade
  da VPN. O nome da marca fica, porque é público. No público, o log só mostra as linhas do robô,
  sem o ruído do render.
  - A tela do celular (`adb screencap`, 480 px) só vai enquanto alguém olha o admin. Ela não
    toca em nada e não usa a trava de publicação.
  - Precisa de `PINOQUIO_SITE_URL` e `PINOQUIO_SITE_TOKEN` no `.env`. O `deploy/instalar.sh`
    só liga o serviço se o token estiver lá.

### Aprendido
- **O notebook tem 3,6 GB de RAM.** Às 10:30 o post do gpcvsf não saiu: a renderização (~2 GB) foi
  morta 4 vezes por falta de memória (`oom-kill`) enquanto eu compilava o site em Rust (com LTO)
  e abria um navegador headless no mesmo notebook.
  - Agora nada pesado roda nele: o site é montado na VPS.
  - O agente é leve: consulta a fila só das marcas ativas, a cada 5 min e com `nice`, e roda com
    `Nice=15` e `MemoryMax=300M`.

## 17/12/2026: trilha Creative Commons no YouTube

### Por quê
- O YouTube bloqueou Shorts com a trilha do Zimmer acima de 60 s (Hubble, Kepler e Velocidade de
  Escape, 15/12). Desde então, os vídeos longos subiam mudos. A pedido do usuário, o YouTube das
  duas marcas passa a usar faixas Creative Commons.

### Novo
- **Faixas:** as 20 faixas CC BY 3.0 da playlist "Space Music (Royalty Free)" do
  BreakingCopyright, em MP3, em `phyjs/music/cc` e `gpcvsf/music/cc`. Foram baixadas com o
  downvid 0.5.0, que passou a baixar playlists em MP3. As outras 7 faixas da playlist ficaram de
  fora: 4 com "YouTube Free" (não é CC), 1 BY-SA (obrigaria o vídeo a ter a mesma licença), 1
  BY-NC (sem uso comercial) e 1 BY-ND (sem obra derivada; pôr música em vídeo conta como
  derivada). Os arquivos ficam fora do git, como as outras músicas.
- **Créditos:** `creditos.json` em cada pasta, com título, autor, licença, link da licença,
  vídeo de origem e o bloco de crédito que o canal pede para copiar na descrição.
- **`eqpost/trilha_cc.py`:** nas redes com `publicacao.redes.<rede>.trilha_cc` (hoje só o
  YouTube), o robô monta `video_cc.mp4`: a imagem do pacote sem recodificar, com um trecho da
  faixa (mesmo corte e fade da trilha normal). O vídeo sobe em qualquer duração, então os de mais
  de 60 s voltam a ter música. A descrição troca o parágrafo "Música: …" pelo crédito da faixa CC.
  - A faixa é a menos usada entre os pacotes da marca e fica anotada em `trilha_cc.json` do
    pacote. Novas tentativas e reenvios usam a mesma.
  - Se faltar a faixa ou o crédito, ou se o vídeo sair com duração errada ou mudo, vale a regra de
    antes (acima de 60 s, sem trilha).
  - TikTok, Instagram, X e Kwai seguem com a trilha de antes.
- O modo "sem trilha" agora também tira o crédito "🎵 Música: …" do gpcvsf. Antes, só
  reconhecia "Música: …" sem o símbolo na frente.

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
