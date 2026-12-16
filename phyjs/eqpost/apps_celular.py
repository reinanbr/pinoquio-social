"""Como `./eq publicar` anda dentro de cada app. Edite aqui quando um app mudar de tela.

Os textos dos botões estão em português (o celular está em pt-BR) com alternativas em inglês.
Para descobrir textos e ids de uma tela: abra a tela no celular e rode  ./eq publicar --inspecionar

Cada app tem:
  pacotes        nomes do app no Android; usa o primeiro que estiver instalado
  compartilhar   qual tela do "Compartilhar" usar ("preferir"/"evitar": trechos do nome da tela)
  conta          ver:    passos até a tela que mostra a conta ativa (o app é aberto do zero antes)
                 ativa:  seletores que só aparecem se a conta certa estiver ativa
                 perfil: (opcional) seletores que provam que a tela de "ver" carregou, seja qual
                         for a conta; sem eles, a troca só acontece se essa tela estiver aberta
                 trocar: passos para trocar de conta, a partir da tela de "ver"
  passos         o que fazer depois que o vídeo abre no app, em ordem
  avisos         avisos próprios do app (somam-se a AVISOS)

Nos seletores e nomes, {conta} e {nome} viram a conta e o nome configurados em
config.yaml → publicacao.redes (já escapados para regex).

Passos:
  {"nome": "...", "tocar": [seletores]}                 espera um dos seletores e toca nele
  {"nome": "...", "escrever": "legenda"|"titulo",       toca no campo e escreve o texto
   "campo": [seletores]}
  {"nome": "...", "publicar": [seletores]}              botão final; no --ensaio só confere que existe
   (+ "confirmar": [seletores])                         se aparecer logo depois, toca também
  {"nome": "...", "voltar": True}                       aperta "voltar"
  {"nome": "...", "som": True, "editor": [seletores]}   põe a trilha sorteada (publicacao.trilhas) pela
                                                        biblioteca de sons do app ("som", abaixo); se
                                                        falhar e o editor ficar sem som, segue sem trilha
  opções: "espera": segundos esperando o elemento (padrão 20)
          "opcional": True → se não aparecer, segue para o próximo passo

Seletores: veja eqpost/celular.py (texto, id, classe, area).
"""
from eqpost.celular import botao

# (sem "continuar": é o botão de avisos de permissão, que não devem ser confundidos com o editor)
AVANCAR = botao("avançar", "próximo", "proximo", "próxima", "proxima", "seguinte", "next")
AVANCAR_IG = {"id": r"clips_right_action_button$", "texto": r"^(Avançar|Next)$"}  # só o do editor do Instagram
CAMPO_TEXTO = {"classe": r"(EditText|AutoCompleteTextView)$"}


def aviso(seletor: dict, acao: str = "tocar", alvo: dict | None = None) -> dict:
    return {"seletor": seletor, "acao": acao, **({"alvo": alvo} if alvo else {})}


# Avisos comuns: só são fechados quando o elemento esperado não está na tela. Diálogos de
# permissão do Android são tratados à parte (celular.py): só mídia é permitida, o resto negado.
AVISOS = [
    aviso(botao("agora não", "agora nao", "not now", "mais tarde", "later", "talvez mais tarde")),
    aviso(botao("entendi", "got it", "ok", "okay", "ok, entendi")),
    aviso(botao("pular", "skip", "ignorar", "dispensar", "dismiss", "fechar", "close")),
]

APPS = {
    "instagram": {
        "pacotes": ["com.instagram.android"],
        "compartilhar": {"preferir": ["ReelShareHandlerActivity", "ShareHandlerActivity"],
                         "evitar": ["Story", "Direct", "Basel"]},
        "conta": {
            "ver": [{"nome": "aba Perfil", "tocar": [{"id": r"profile_tab$"}]}],
            "ativa": [{"id": r"action_bar_title$", "texto": r"^{conta}$"}],
            "trocar": [
                {"nome": "lista de contas", "tocar": [{"id": r"action_bar_username_container$"}]},
                {"nome": "escolher {conta}", "tocar": [{"texto": r"^{conta}$"}]},
            ],
        },
        # Meio de abrir o vídeo (14/12/2026, pedido do usuário depois do Wien sair cortado pela 2ª vez):
        # "galeria" = pelo próprio app (＋ → Reel → vídeo mais recente da galeria), sem o "Compartilhar"
        # do Android. O rascunho do Gauss aberto pelo Compartilhar ficou com 0:15, e o Wien de 57 s saiu
        # com 16,7 s (15 s + o resto do bloco entre quadros-chave). A galeria mostra a duração de cada
        # vídeo: ela tem de bater com o arquivo antes de abrir o editor. config.yaml →
        # publicacao.redes.instagram.meio: compartilhar volta ao caminho antigo.
        "meio": "galeria",
        "galeria": [
            {"nome": "aba Perfil", "tocar": [{"id": r"profile_tab$"}], "espera": 15},
            # 14/12/2026 (1º ensaio): o app recém-aberto engoliu o toque na aba Perfil e ficou no feed
            # (o ＋ do feed não aparece para a acessibilidade): toca de novo na aba Perfil
            {"nome": "criar (＋)", "tocar": [{"id": r"profile_header_create_button$"}], "espera": 20,
             "insistir": [{"id": r"profile_tab$"}]},
            {"nome": "Reel", "tocar": [{"texto": r"^(Criar novo reel|Create new reel)$"}], "espera": 10},
            # sobra de uma tentativa anterior: o app pergunta se continua; "Iniciar novo" guarda a velha
            # nos rascunhos e abre a galeria limpa ("Continuar editando" abriria o vídeo antigo)
            {"nome": "rascunho aberto: iniciar novo vídeo (se houver)",
             "tocar": [{"id": r"auxiliary_button$", "texto": r"^(Iniciar novo vídeo|Start new video)$"}],
             "opcional": True, "espera": 5},
            # 1ª miniatura da grade "Recentes" (a 1ª célula é a câmera); a duração no canto tem de bater
            {"nome": "vídeo mais recente da galeria", "espera": 20, "duracao_rotulo": [{"id": r"gallery_grid_item_label$"}],
             "tocar": [{"id": r"gallery_grid_item_thumbnail$", "area": [0.34, 0.2, 0.66, 0.6]}]},
        ],
        # conferência depois de publicar (13/12/2026: um envio deu "publicado" e o reel não existia):
        # o contador de posts do perfil tem de subir 1
        "contador_posts": {"aba": [{"id": r"profile_tab$"}], "campo": [{"id": r"profile_header_post_count"}]},
        # e o reel tem de tocar inteiro (13/12/2026: o Wien de 57 s saiu duas vezes com ~20 s):
        # abre o 1º reel da aba Reels do perfil e assiste comparando com o arquivo (eqpost/conferir.py)
        "assistir_publicado": {"perfil": [{"id": r"profile_tab$"}],
                               "aba": [{"id": r"profile_tab_icon_view$", "texto": r"^Reels$"}],
                               "reel": [{"id": r"preview_clip_thumbnail$"}]},
        "passos": [
            # Só o "Avançar" do editor (clips_right_action_button). O "Avançar" da tela "Novo reel"
            # é o share_button, que publica: um AVANCAR genérico aqui publicaria sem legenda.
            {"nome": "editor: avançar", "tocar": [AVANCAR_IG], "espera": 45},
            {"nome": "segundo avançar (se houver)", "tocar": [AVANCAR_IG],
             "opcional": True, "espera": 6},
            # 14/12/2026: às 06:33 o reel da Amazônia (gpcvsf) subiu SEM legenda depois do "segundo
            # avançar"; por isso os três toques neste id exigem a descrição "Avançar" (AVANCAR_IG).
            # "insistir": o toque no "Avançar" do editor às vezes não pega (13/12/2026, ficou no
            # editor e a legenda deu "não apareceu"): toca de novo só no clips_right_action_button.
            {"nome": "legenda", "escrever": "legenda", "espera": 40,
             "insistir": [AVANCAR_IG],
             "campo": [{"id": r"caption_input_text_view$"}, {"id": r"caption", **CAMPO_TEXTO}, CAMPO_TEXTO]},
            {"nome": "concluir legenda (✓)", "tocar": [{**botao("concluir", "concluído", "done"), "area": [0.7, 0, 1, 0.13]}],
             "opcional": True, "espera": 5},
            # Ocultar o número de curtidas de cada reel (pedido do usuário em 13/12/2026): "Mais
            # opções" fica no fim da tela "Novo reel"; tocar só com ela acima da barra de botões
            # (Salvar rascunho / Compartilhar). Lá dentro, "Ocultar o número de curtidas desse reel".
            {"nome": "mais opções", "rolar": 8, "espera": 6,
             "tocar": [{"texto": r"^(Mais opções|More options)$", "area": [0, 0.1, 1, 0.84]}]},
            {"nome": "ocultar o número de curtidas", "rolar": 6, "espera": 6,
             "ligar": [{"texto": r"^(Ocultar o número de curtidas|Hide (the )?like)", "area": [0, 0.1, 1, 0.9]}]},
            {"nome": "voltar para Novo reel", "voltar": True, "ate": [{"id": r":id/share_button$"}]},
            # O botão final ("share_button") diz "Avançar" e abre a folha "Atualização do seu áudio
            # original" (Meta AI poder usar o áudio dos reels). Decisão do usuário (06/12/2026):
            # "Desativar e compartilhar". Os seletores vêm nessa ordem de preferência.
            # Só o id exato: "share_button$" também casaria com o direct_share_button ("Compartilhar"
            # de cada reel no feed), e aí o botão "continuaria na tela" depois de publicar.
            {"nome": "compartilhar", "publicar": [{"id": r":id/share_button$"}],
             "confirmar": [{"id": r"original_audio_nux_sheet_turn_off_and_share_button$"},
                           botao("desativar e compartilhar", "turn off and share"),
                           # fora da coluna da direita: lá fica o "Compartilhar" (aviãozinho) do reel
                           # já publicado, quando a conta publica direto no "Avançar" (gpcvsf, 13/12/2026)
                           {**botao("compartilhar", "share", "compartilhar reel", "share reel"),
                            "area": [0, 0.3, 0.8, 1]}]},
        ],
        # Instagram pede localização ("Configurar em um novo dispositivo") quando abre do zero:
        # toca em "Continuar" e o diálogo do Android é respondido com "Não permitir" (celular.py
        # nega localização sempre: ela entregaria o país real). "Voltar" aqui cancelaria o envio.
        "avisos": [aviso({"texto": r"^Configurar em um novo dispositivo$|^Set up on a new device$"},
                         alvo=botao("continuar", "continue"))],
    },
    "tiktok": {
        "pacotes": ["com.zhiliaoapp.musically", "com.ss.android.ugc.trill"],
        "compartilhar": {"preferir": ["SystemShareActivity"], "evitar": []},
        "conta": {
            "ver": [{"nome": "aba Perfil", "tocar": [botao("perfil", "profile")]}],
            "ativa": [{"texto": r"^@{conta}$"}],
            "perfil": [botao("menu de perfil", "profile menu")],
            "trocar": [
                # o nome de exibição, no alto do perfil, abre "Mudar de conta"
                {"nome": "lista de contas",
                 "tocar": [{"classe": r"Button$", "texto": r"^[^@]", "area": [0, 0.09, 1, 0.18]}]},
                {"nome": "escolher {conta}", "tocar": [{"classe": r"Button$", "texto": r"^{conta}$"}]},
            ],
        },
        # Trilha pela biblioteca de sons (config.yaml → publicacao.trilhas). A lista de resultados
        # da busca não aparece para a acessibilidade: os botões "✓" vermelhos são achados pela cor
        # na captura da tela, e o som escolhido é conferido (título e autor) na folha de sons.
        "som": {
            "abrir": [{"id": r"tv_top_text$"}, botao("adicionar som", "add sound")],
            "sem_som": botao("adicionar som", "add sound"),
            "pesquisar": [botao("pesquisar", "search")],
            "campo": [{"classe": r"EditText$"}],
            "resultado_cor": ([220, 0, 50], [255, 95, 135]),   # #FE2C55
            "resultado_area": (0.7, 0.1, 1.0, 0.95),
            "escolhido": {"titulo": {"id": r"/title$"}, "autor": {"id": r"/tv_author$"}},
            "confere_editor": {"id": r"tv_top_text$"},
        },
        "passos": [
            {"nome": "trilha", "som": True, "editor": [AVANCAR]},
            {"nome": "editor: avançar", "tocar": [AVANCAR], "espera": 45},
            {"nome": "segundo avançar (se houver)", "tocar": [AVANCAR], "opcional": True, "espera": 6},
            {"nome": "legenda", "escrever": "legenda", "campo": [CAMPO_TEXTO]},
            {"nome": "publicar", "publicar": [botao("publicar", "postar", "post", "publish")]},
        ],
        # O "Compartilhar" abre antes a folha "Compartilhe no TikTok": Vídeo (postar) ou Mensagem
        # (mandar por DM). Fica nos avisos do app (que vêm antes dos AVISOS comuns) para responder
        # "Vídeo" quando ela aparecer; senão o aviso comum "fechar" tocaria no ✕ e cancelaria o envio.
        "avisos": [aviso({"texto": r"^(Compartilhe no TikTok|Share to TikTok)$"},
                         alvo={"classe": r"Button$", **botao("vídeo", "video"), "area": [0, 0.5, 1, 1]}),
                   # depois de uma edição interrompida (ensaio, erro) o TikTok cobre o perfil com
                   # "Continuar editando esta publicação? [Salvar rascunho] [Editar]"
                   aviso({"texto": r"^(Continuar editando esta publicação|Continue editing this post)\?$"},
                         alvo=botao("salvar rascunho", "save draft")),
                   # 14/12/2026: "Siga seus amigos" subiu no meio do aquecimento e cobriu a aba Perfil;
                   # o ✕ não tem rótulo (só um id ofuscado), então fecha com o Voltar
                   aviso({"texto": r"^(Siga seus amigos|Follow your friends)$"}, "voltar"),
                   aviso({"texto": r"^Histórico de visualizações do perfil"}, "voltar")],
    },
    "x": {
        "pacotes": ["com.twitter.android"],
        "aquecimento": [0, 0],  # rolar o feed esconde as barras (menu lateral / aba Você)
        "compartilhar": {"preferir": ["ComposerActivity"], "evitar": ["XChat"]},
        "conta": {
            "ver": [{"nome": "menu lateral",
                     "tocar": [botao("mostrar gaveta de navegação", "show navigation drawer")]}],
            "ativa": [{"texto": r"^@{conta}$"}],
            "trocar": [
                {"nome": "trocar para {nome}", "tocar": [{"texto": r"^(Mudar para|Switch to) {nome}$"}]},
            ],
        },
        "passos": [
            {"nome": "texto do post", "escrever": "legenda", "campo": [CAMPO_TEXTO], "espera": 45},
            # só no topo: o "+" da timeline (embaixo) também se chama "Publicar", e depois de postar
            # ele faria parecer que o botão "continuou na tela"
            {"nome": "postar", "publicar": [{**botao("postar", "post", "publicar", "tweet"), "area": [0.6, 0, 1, 0.15]}],
             "espera": 120},
        ],
        # "Confira seu e-mail": pergunta da conta; só fecha (voltar), sem confirmar nem trocar o e-mail
        "avisos": [aviso({"texto": r"^(Confira seu e-mail|Check your email)$"}, "voltar")],
    },
    "kwai": {
        # o Kwai completo primeiro: o Kwai Lite ignora o vídeo recebido pelo "Compartilhar"
        "pacotes": ["com.kwai.video", "kwai.lite.video"],
        # o campo de descrição do Kwai para em 500 caracteres (13/12/2026: a legenda da Lei de Wien,
        # com 519, foi cortada no meio da última hashtag); publicar.caber() encurta antes de escrever
        "max_legenda": 500,
        "compartilhar": {"preferir": [], "evitar": []},
        "conta": {
            "ver": [{"nome": "aba Perfil", "tocar": [{"id": r"id_home_bottom_tab_me$"}, botao("perfil", "me")]}],
            "ativa": [{"id": r"title_tv$", "texto": r"^{nome}$"}],
            "perfil": [{"id": r"tv_user_id$"}, {"id": r"liked_cnt$"}],
            # 15/12/2026, 18:46–19:48: a sessão do PhyJs.org expirou no app (cinza na lista "Alternar
            # Conta"); tocar nela abre "Bem-vindo ao Kwai · Faça login". O robô nunca faz login.
            "login": [{"texto": r"^(Bem-vindo ao Kwai|Faça login para)"}, {"texto": r"^Continuar com Google$"}],
            "trocar": [
                {"nome": "menu ⋮", "tocar": [{"id": r"more_btn$"}]},
                {"nome": "Configurações", "tocar": [botao("configurações", "settings")], "sem_avisos": True},
                {"nome": "Alternar Conta", "tocar": [botao("alternar conta", "switch account")], "sem_avisos": True},
                {"nome": "escolher {nome}", "tocar": [{"texto": r"^ID:\s*{conta}$"}, {"texto": r"^{nome}$"}]},
            ],
        },
        # O Kwai (completo e Lite) ignora o vídeo recebido pelo "Compartilhar": abre pelo botão "+"
        # e escolhe o 1º vídeo do álbum (o publicar garante que ele é o vídeo do post).
        "abrir": [
            {"nome": "botão +", "tocar": [{"id": r"id_record_layout$"}], "espera": 20},
            # sem câmera (negada), o Kwai pede "Favor liberar as permissões…": Cancelar, e ir ao Álbum
            {"nome": "pedido de câmera: cancelar (se houver)",
             "tocar": [{"id": r"/negative$", **botao("cancelar", "cancel")}], "opcional": True, "espera": 8},
            {"nome": "Álbum (se preciso)", "tocar": [{**botao("álbum", "album"), "area": [0.6, 0.7, 1, 0.9]}],
             "opcional": True, "espera": 5},
            {"nome": "vídeo mais recente do álbum",
             "tocar": [{"id": r"media_preview$", "area": [0, 0.12, 0.34, 0.35]}], "espera": 20},
        ],
        "passos": [
            # "Próximo" (next_button). NUNCA o "Publicar" do editor: ele posta na hora, sem legenda.
            {"nome": "editor: próximo", "tocar": [{"id": r"next_button"}, AVANCAR], "espera": 45},
            # Sem "segundo avançar" (13/12/2026): ele tocava 3 s depois no mesmo lugar, quando a tela
            # da legenda já tinha aberto, e o app ia para o feed (o toque pode ter caído no
            # "Publicar"). A tela da legenda demora a abrir: espera longa pelo campo.
            # "insistir": se o toque no "Próximo" não pegou (editor ainda carregando), toca de novo,
            # só pelo id do Próximo (edit_next_button; o "Publicar" do editor é edit_post_button).
            {"nome": "legenda", "escrever": "legenda", "campo": [CAMPO_TEXTO], "espera": 50,
             "insistir": [{"id": r":id/(edit_next_button|next_button_normal)$"}]},
            # o botão (post_label, embaixo); o título da tela, no topo, também diz "Publicar"
            {"nome": "publicar", "publicar": [{"id": r"post_label$"},
                                              {**botao("publicar", "postar", "post", "publish"), "area": [0, 0.8, 1, 1]}]},
        ],
        # Propagandas de bônus do Kwai ("Aumento dos bonus! … Ver meus bônus", "Divida bilhões de Kwai
        # Golds"): o X delas não aparece para a acessibilidade; "voltar" fecha sem aceitar nada.
        # Na tela do álbum o "voltar" não fecha (13/12/2026: cinco vezes e ele continuou): toca no X,
        # achado pela imagem (assets/celular/kwai_fechar_bonus.png); sem o X, "voltar".
        "avisos": [{**aviso({"texto": r"^Ver meus b[ôo]nus$|Aumento dos b[ôo]nus|Divida bilh[õo]es de Kwai Golds"},
                            "icone"), "icone": "kwai_fechar_bonus.png"},
                   # "Prêmios para cada arremesso… R$ 200 · CLIQUE AGORA": o texto é imagem; o botão
                   # laranja é colored_button_bg e o X é close_button (fecha sem aceitar nada)
                   aviso({"id": r":id/colored_button_bg$"}, "tocar", {"id": r":id/close_button$"})],
    },
    "youtube": {
        # Defina antes o público padrão do canal ("não é conteúdo para crianças") no YouTube
        # Studio → Configurações → Padrões de upload; sem isso o app pergunta a cada envio.
        "pacotes": ["com.google.android.youtube"],
        # Short acima disto com música protegida é bloqueado por direitos autorais (15/12/2026):
        # sobe a versão sem a trilha. Mude em config.yaml → publicacao.redes.youtube.sem_trilha_acima_s
        "sem_trilha_acima_s": 60,
        "aquecimento": [0, 0],  # rolar o feed esconde as barras (menu lateral / aba Você)
        "compartilhar": {"preferir": ["UploadActivity"], "evitar": []},
        "conta": {
            # dez/2026: o menu "Contas" virou uma lista que a acessibilidade não lê; o nome do canal
            # ativo aparece no topo da própria aba Você (descrição de acessibilidade)
            "ver": [{"nome": "aba Você", "tocar": [botao("você", "you")]}],
            "ativa": [{"texto": r"^\s*{conta}\s*$", "area": [0.25, 0.08, 1, 0.22]}],  # vem "gpcvsf " (com espaço)
            "perfil": [botao("ver canal", "view channel")],
            "trocar": [  # se a lista nova não for legível, falha aqui (nada é publicado)
                {"nome": "Contas", "tocar": [botao("contas", "accounts")]},
                # 14/12/2026: a lista "Trocar de conta" não aparece para a acessibilidade (só o
                # contêiner); o nome é achado pela imagem (recortes em assets/celular, tirados da tela)
                {"nome": "escolher {conta}", "tocar_icone": "youtube_conta_{conta}.png", "area": [0, 0.1, 0.8, 0.8],
                 "espera": 10},
            ],
        },
        "passos": [
            {"nome": "corte: concluído (se houver)", "tocar": [botao("concluído", "concluido", "done")],
             "opcional": True, "espera": 10},
            {"nome": "editor: avançar", "tocar": [AVANCAR], "espera": 45},
            {"nome": "título", "escrever": "titulo", "campo": [CAMPO_TEXTO]},
            # As linhas de opções (Visibilidade, Descrição…) não aparecem para a acessibilidade.
            # A linha "Descrição" é achada pelo ícone ≡ dela na captura (assets/celular/), não por
            # posição fixa: em 08/12/2026 a tela mudou e o toque fixo caiu em "Selecionar público".
            # Confere que a tela aberta tem um campo de texto (a de público não tem).
            {"nome": "mostrar mais (se houver)", "tocar": [botao("mostrar mais", "show more")],
             "opcional": True, "espera": 6},
            {"nome": "abrir descrição", "tocar_icone": "youtube_icone_descricao.png", "area": [0, 0.2, 0.25, 0.9],
             "confere": [CAMPO_TEXTO]},
            {"nome": "descrição (com o crédito da música)", "escrever": "legenda", "campo": [CAMPO_TEXTO]},
            {"nome": "voltar aos detalhes", "voltar": True, "ate": [{"id": r"upload_bottom_button$"}]},
            {"nome": "enviar", "publicar": [{"id": r"upload_bottom_button$"},
                                            botao("enviar shorts", "enviar short", "carregar short",
                                                  "fazer upload do short", "publicar short", "upload short",
                                                  "upload shorts", "enviar", "upload")]},
        ],
        # dez/2026: a aba Você mostra o cartão "Vem ver sua Recap 2026!"; o "Fechar" dele abre
        # "Excluir esta recap?", que cobre a tela da conta. Nunca exclui (escolha do usuário):
        # cancela o diálogo. O texto do cartão não aparece para a acessibilidade (só o "Fechar"),
        # então, com a tela da conta à vista (sem nada por cima), não fecha aviso nenhum.
        "avisos": [aviso({**botao("excluir", "delete"), "area": [0, 0.35, 1, 0.7]}, alvo=botao("cancelar", "cancel")),
                   aviso({"texto": r"^\s*(ver canal|view channel|ter acesso premium|get youtube premium)\s*$"},
                         "ignorar")],
    },
}
