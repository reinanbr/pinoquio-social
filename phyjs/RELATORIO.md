# Relatório: publicação automática nas 5 redes e trilhas sonoras (6 e 7/12/2026)

## Resumo

O vídeo **E = mc²** (`emc2`) foi publicado nas cinco redes pelo celular, com `./eq publicar`:

| Rede | Conta | Quando | Áudio | Como foi conferido |
|---|---|---|---|---|
| TikTok | @phyjs | 06/12 22:35 | sem música | perfil no celular: vídeo no ar |
| Instagram (Reels) | (conta do phyjs) | 06/12 22:55 | sem música | tela do reel publicado ("Ver insights") |
| X | @(conta do phyjs no X) | 07/12 00:11 | "Space X-plorers" (Kevin MacLeod) | perfil no celular: post no ar |
| Kwai | PhyJs.org (phyjs) | 07/12 02:45 | "Space X-plorers" | o botão de publicar sumiu e o envio terminou |
| YouTube Shorts | phyjs | 07/12 02:55 | "Space X-plorers" | o botão "Enviar Shorts" sumiu e o envio terminou |

- Todos em 1080×1920 (`saida/previa/emc2_1080/`). O estado fica em `publicacoes.json`.
- TikTok e Instagram saíram antes do trabalho com música, por isso sem trilha.
- X, Kwai e YouTube levam o crédito da música na legenda ou descrição, como a licença CC BY 4.0 exige.
- Kwai e YouTube foram publicados com a internet do celular saindo pelo **Brasil**, com `--ignorar-vpn`, por decisão do usuário, só nessa vez (veja "Pendências").

## Linha do tempo

1. **Retomada.** O ensaio do Instagram já passava. O do TikTok falhava no passo "editor: avançar".
2. **TikTok.** Vários problemas, um escondido atrás do outro:
   - o app novo pergunta "Vídeo ou Mensagem?", e o fechador de avisos tocava no ✕;
   - o app corta a sexta hashtag;
   - a lista de sugestões de `#stem` cobria o botão Publicar;
   - a faixa "Continuar editando esta publicação?" escondia a conta.
3. **Prévia em 540p.** O vídeo em teste era a prévia em 540p. Foi renderizado em 1080p, a pedido do usuário.
4. **Primeira publicação real:** TikTok, às 22:35.
5. **Instagram falhou três vezes antes de publicar:**
   - o "voltar" para fechar o teclado saía da tela;
   - o toque longo caiu num anúncio de assinatura (nada foi tocado ali);
   - **o mais grave:** o passo "segundo avançar" tocava no botão final da tela "Novo reel" antes da legenda. Só não publicou sem legenda porque apareceu a folha "Atualização do seu áudio original" (Meta AI).

   O usuário escolheu "Desativar e compartilhar". O reel saiu às 22:55. O aviso "verifique no app" era falso: o seletor casava com o "Compartilhar" dos reels do feed.
6. **Trilha de Interstellar.** O usuário pediu a trilha de Interstellar (depois também a de First Man e a de Oppenheimer) baixada com `downvid` e embutida no vídeo. Isso não foi feito, por ser música protegida publicada sem licença. Foram oferecidas duas alternativas: (1) escolher a trilha na biblioteca licenciada do próprio app; (2) usar faixas livres no arquivo.
   - Um gerador de trilha original por código chegou a ser escrito, mas foi **removido** quando o usuário disse que não queria música composta do zero.
   - Os trechos de 30 s do Deezer, usados no `cminme`, também são faixas comerciais protegidas, então não foram usados.
   - O FreePD fechou. As faixas livres vieram do incompetech.com (Kevin MacLeod, CC BY 4.0).
7. **Trilha pela biblioteca do TikTok.** Implementada e testada em ensaio: "No Time for Caution", de Hans Zimmer, foi escolhida e conferida no editor. A biblioteca tem faixas oficiais de Interstellar (Hans Zimmer), Oppenheimer (Ludwig Göransson) e First Man ("The Landing", Justin Hurwitz).
8. **X.** A rolagem do feed escondia o menu lateral, e uma folha "Confira seu e-mail" cobria a tela. Publicado às 00:11. O aviso "verifique" era falso de novo: o "+" da timeline também se chama "Publicar".
9. **Kwai.** O Kwai Lite e o Kwai completo **ignoram** o vídeo recebido pelo "Compartilhar". O script passou a abrir o vídeo pelo botão "+" e o álbum do app. Pelo caminho:
   - o Kwai completo pedia câmera e microfone ao abrir (o script nega);
   - a partida padrão do uiautomator2 levava o app à câmera;
   - o editor tem um botão "Publicar" que posta na hora, sem legenda, e o script nunca toca nele.

   Publicado às 02:45.
10. **VPN.** Às 00:20 a internet do celular passou a sair pelo Brasil, com a VPN eEagle ligada. A checagem bloqueou o envio. O usuário autorizou publicar mesmo assim, só dessa vez.
11. **YouTube.** A rolagem do feed escondia a aba "Você". O botão se chama "Enviar Shorts", no plural. A descrição, onde vai o crédito da música, fica numa linha que a acessibilidade não lê. Publicado às 02:55.
12. **Para os próximos vídeos:**
    - 8 faixas livres em `assets/musica/`, com crédito automático nas legendas;
    - música normalizada quando o vídeo não tem voz;
    - versão sem trilha para o TikTok.

## Mudanças no código

### `eqpost/apps_celular.py` (passos de cada app)
- **TikTok**
  - aviso "Compartilhe no TikTok" → toca em **Vídeo**;
  - aviso "Continuar editando esta publicação?" → **Salvar rascunho**;
  - `perfil` (prova de que a tela da conta carregou: "Menu de perfil");
  - bloco `som` (trilha pela biblioteca do app) e passo `{"som": True}` antes do "Avançar".
- **Instagram**
  - "Avançar" do editor só pelo id `clips_right_action_button`, nunca o genérico, porque o "Avançar" da tela "Novo reel" é o `share_button`, que publica;
  - botão final só pelo id exato `:id/share_button$`;
  - confirmação na folha da Meta AI: **Desativar e compartilhar**.
- **X**
  - sem aquecimento;
  - aviso "Confira seu e-mail" → só fecha (voltar), sem confirmar nem trocar o e-mail;
  - botão "Publicar" só no topo da tela.
- **Kwai**
  - prefere o **Kwai completo** (`com.kwai.video`);
  - `perfil` (ID e curtidas visíveis);
  - novo bloco `abrir` (botão + → cancelar o pedido de câmera → Álbum → 1º vídeo);
  - "Próximo" pelo id `next_button` (nunca o "Publicar" do editor);
  - botão final `post_label`.
- **YouTube**
  - sem aquecimento;
  - passos da descrição (toque na posição da linha "Adicionar descrição", conferido pelo botão "Voltar" da tela seguinte);
  - "voltar até" o botão `upload_bottom_button`;
  - "Enviar Shorts".

### `eqpost/celular.py` (controle do celular)
- `IGNORAR` inclui a tela inicial do Android: um ícone chamado "OK" ou "Fechar" não é mais confundido com aviso.
- `PERMISSAO_PROIBIDA` inclui "tire fotos", "grave vídeos/áudio" (câmera e microfone eram pedidos sem a palavra "câmera").
- `escrever()`:
  - acrescenta um espaço quando o texto termina em `#hashtag` ou `@menção`;
  - só aperta "voltar" se ainda houver um campo de texto na tela;
  - avisa quando o app corta o texto (`_conferir_texto`);
  - converte o erro de campo sumido em `Falha`.
- Novos: `digitar()`, `botoes_por_cor()` (acha botões pela cor na captura, para listas invisíveis à acessibilidade), `video_mais_recente()` e `atividade_inicial()`.
- `enviar_video(..., mais_recente=True)` garante que o vídeo seja o 1º da galeria.
- `abrir_app()` abre como o ícone da tela inicial (`am start` na atividade do launcher).
- `_esperar_app()` responde diálogos de permissão que aparecem na abertura.

### `eqpost/publicar.py` (fluxo de publicação)
- `garantir_conta()`:
  - espera 15 s;
  - só troca de conta se a tela da conta carregou (`perfil`); senão reabre o app, até 3 vezes.
- Trilha:
  - `escolher_trilha()`: uma por vídeo, sorteada pelo nome da pasta;
  - `escolher_som()`: busca "título autor", toca nos primeiros resultados e confere título **e** autor, esperando os resultados por até 20 s;
  - `voltar_ao_editor()`: se a trilha falhar, segue sem ela só se o editor ficou sem som. O TikTok aplica um som "em alta" sozinho; nesse caso não publica.
- `rodar()` ganhou os passos `som`, `tocar_em` (toque por posição, com conferência) e `voltar` com `ate`.
- `publicar_rede()`:
  - `aquecimento` por app;
  - caminho `abrir` pela galeria do app;
  - versão `video_sem_trilha.mp4` para apps com trilha da biblioteca;
  - conferência de abertura usando o 1º passo com seletores.

### `eqpost/legendas.py`
- `gerar(item, cfg, musica)` põe o crédito da trilha (de `assets/musica/creditos.json`) em todas as redes que recebem o arquivo com essa música. O YouTube leva também o link da licença. O TikTok fica sem, porque usa a trilha da biblioteca.

### `eqpost/render.py`
- Sem narração, a música é normalizada para −16 LUFS (`loudnorm`) em vez de `volume_musica: 0.12`, que deixava o vídeo quase mudo.
- Quando há trilha, gera também `video_sem_trilha.mp4` (mesma imagem, áudio silencioso, sem recodificar).

### `eqpost/cli.py`
- Passa a trilha usada para `legendas.gerar`. O comando `trilha`, do gerador removido, não existe mais.

### `config.yaml`
- `plataformas.tiktok.max_hashtags` e `plataformas.kwai.max_hashtags`: 6 → **5**, porque os apps cortam o resto.
- `publicacao.trilhas`: 6 faixas da biblioteca dos apps:
  - No Time for Caution, Cornfield Chase e S.T.A.Y. (Interstellar);
  - Can You Hear The Music e Oppenheimer (Oppenheimer);
  - The Landing (First Man).

### `assets/musica/`
- 8 faixas de Kevin MacLeod (incompetech.com, CC BY 4.0): Space X-plorers, Frozen Star, For Originz, Equatorial Complex, Odyssey, Clean Soul, Dreams Become Real e Floating Cities.
- `creditos.json` com título, autor, fonte, licença e ISRC de cada uma.

### `saida/previa/emc2_1080/`
- Render em 1080p.
- `video.mp4` com "Space X-plorers" e `video_sem_trilha.mp4` (original, mudo).
- Legendas refeitas: o site no lugar de "@phyjs", 5 hashtags e o crédito da música em X, Kwai e YouTube.

## Decisões do usuário
- **Áudio dos reels e Meta AI:** "Desativar e compartilhar" (vale para reels futuros; dá para mudar nas configurações do Instagram).
- **Trilhas de filmes (Interstellar, First Man, Oppenheimer):** pela biblioteca licenciada do app, onde houver (TikTok implementado). Nas outras redes, faixa livre no arquivo.
- **Sem música composta por código:** o gerador foi removido.
- **VPN:** publicar Kwai e YouTube saindo pelo Brasil, só dessa vez (`--ignorar-vpn`). A regra `paises_bloqueados: [BR]` continua valendo.
- **Vídeo bilíngue:** a recomendação foi não misturar idiomas no mesmo vídeo e usar um idioma por rede (por exemplo, Kwai e Instagram em PT-BR; YouTube, X e talvez TikTok em EN). Aguarda decisão.

## Pendências e avisos
- **VPN saindo pelo Brasil.** A eEagle continua ligada, mas sai por uma cidade do Brasil. Troque o servidor para fora do Brasil antes da próxima publicação, ou o `./eq publicar` vai recusar.
- **Rascunhos no TikTok.** Cada ensaio deixa um rascunho do emc2 (eram 3 às 22:41; os ensaios seguintes criaram mais). São privados. Apague em Perfil → Rascunhos.
- **Cópia na galeria.** O TikTok salvou uma cópia do vídeo publicado em `DCIM/Camera/2026-12-06-223425193.mp4`. O script não mexeu nela.
- **TikTok e o Brasil.** O TikTok sugere locais brasileiros na tela de post (Sousa-PB, Ortigueira-PR) mesmo com a VPN: ele usa o chip brasileiro. Nenhum local foi marcado.
- **X: "Confira seu e-mail".** A folha volta a aparecer até ser respondida. O script só a fecha; responda no app.
- **YouTube: "Selecionar público".** O público não está definido. Defina o padrão no YouTube Studio → Configurações → Padrões de upload.
- **Trilha da biblioteca do app.** Só o TikTok usa por enquanto, e ela foi testada em **ensaio**, ainda não numa publicação real. Instagram e YouTube Shorts também têm bibliotecas de sons; falta mapear as telas deles.
- **Ainda não testado de ponta a ponta:** um `./eq hoje` completo com o crédito automático (a montagem do áudio e a cópia sem trilha foram testadas à parte: −14,6 LUFS e mudo).
- **Toques por posição.** A lista de sons do TikTok (por cor) e a linha "Adicionar descrição" do YouTube (por posição) não aparecem para a acessibilidade. Os dois casos têm conferência e falham sem publicar se a tela mudar, mas são os pontos mais frágeis.
- **Sem controle de versão.** O projeto não é um repositório git, então estas mudanças não estão versionadas.

## Comandos úteis
```bash
./eq publicar --diagnostico                 # celular, VPN, apps, contas e status, sem mexer em nada
./eq publicar --pasta <pasta> --ensaio      # faz tudo, menos tocar em publicar
./eq publicar --pasta <pasta> --redes x,kwai
./eq publicar --refazer-erros               # zera as tentativas das redes com erro
./eq publicar --ignorar-vpn                 # só com decisão explícita
```

As capturas de tela de cada erro e ensaio estão em `saida/.celular/2026-12-06/` e `saida/.celular/2026-12-07/`.
