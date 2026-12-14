"""Como o publicar_adb.py anda dentro de cada app. Edite aqui quando um app mudar de tela.

O vídeo é aberto em cada app pelo "Compartilhar" do Android (o mesmo de quando você
compartilha um vídeo da galeria). Daí em diante, o script segue os PASSOS do app.

Cada app tem:
  pacotes     nomes do app no Android; usa o primeiro que estiver instalado
  atividade   qual tela de compartilhamento usar, se o app tiver várias (ex.: o Instagram tem
              Feed, Stories, Direct): "preferir" e "evitar" são trechos do nome da tela
  passos      o que fazer depois que o vídeo abre no app, em ordem
  popups      botões que fecham avisos no caminho (somam-se aos POPUPS de todos os apps)

Cada passo é um dicionário:
  {"nome": "...", "tocar": [seletores]}       espera aparecer um dos seletores e toca nele
  {"nome": "...", "escrever": "legenda",      toca no campo e escreve a legenda
   "campo": [seletores]}                      ("titulo" escreve o título, no YouTube)
  {"nome": "...", "publicar": [seletores]}    o botão final. No --ensaio só confere que ele
                                              existe, sem tocar
  opções: "espera": segundos esperando o elemento aparecer (padrão 20)
          "opcional": True -> se não aparecer no tempo de espera, segue para o próximo passo

Seletor: {"texto": regex} procura no texto e na descrição (acessibilidade) do elemento;
         {"id": regex} no resource-id; {"classe": regex} na classe (ex.: "EditText").
         Pode combinar chaves (todas precisam casar). Maiúsculas e minúsculas tanto faz.

Para descobrir os textos e ids de uma tela, abra a tela no celular e rode
    .venv/bin/python publicar_adb.py --inspecionar
"""


def botao(*palavras: str) -> dict:
    """Seletor de um botão cujo texto (ou descrição) é exatamente uma das palavras."""
    return {"texto": r"^\s*(" + "|".join(palavras) + r")\s*$"}


AVANCAR = botao("avançar", "próximo", "proximo", "próxima", "proxima", "seguinte", "next", "siguiente")
CAMPO_TEXTO = {"classe": r"EditText$"}

# Avisos comuns aos apps: só são tocados quando o elemento esperado não está na tela.
POPUPS = [
    botao("agora não", "agora nao", "not now", "ahora no", "mais tarde", "later", "más tarde"),
    botao("entendi", "got it", "ok", "okay", "entendido"),
    botao("pular", "skip", "omitir", "ignorar", "dispensar", "dismiss"),
    botao("permitir", "allow", "permitir sempre", "while using the app", "durante o uso do app"),
]

APPS = {
    "tiktok": {
        "pacotes": ["com.zhiliaoapp.musically", "com.ss.android.ugc.trill"],
        "atividade": {"preferir": ["SystemShareActivity"], "evitar": []},
        "passos": [
            {"nome": "editor: avançar", "tocar": [AVANCAR], "espera": 40},
            {"nome": "segundo avançar (se houver)", "tocar": [AVANCAR], "opcional": True, "espera": 5},
            {"nome": "legenda", "escrever": "legenda", "campo": [CAMPO_TEXTO]},
            {"nome": "publicar", "publicar": [botao("publicar", "postar", "post", "publish")]},
        ],
        "popups": [],
    },
    "kwai": {
        "pacotes": ["com.kwai.video", "com.kwai.bulldog"],
        "atividade": {"preferir": [], "evitar": []},
        "passos": [
            {"nome": "editor: avançar", "tocar": [AVANCAR], "espera": 40},
            {"nome": "segundo avançar (se houver)", "tocar": [AVANCAR], "opcional": True, "espera": 5},
            {"nome": "legenda", "escrever": "legenda", "campo": [CAMPO_TEXTO]},
            {"nome": "publicar", "publicar": [botao("publicar", "postar", "post", "publish")]},
        ],
        "popups": [],
    },
    "youtube_shorts": {
        # Defina antes o público padrão do canal ("não é conteúdo para crianças") no YouTube
        # Studio, em Configurações > Padrões de upload; sem isso o app pede a cada envio.
        "pacotes": ["com.google.android.youtube"],
        "atividade": {"preferir": ["Upload", "Shorts"], "evitar": []},
        "passos": [
            {"nome": "corte: concluído (se houver)", "tocar": [botao("concluído", "concluido", "done", "listo")],
             "opcional": True, "espera": 8},
            {"nome": "editor: avançar", "tocar": [AVANCAR], "espera": 40},
            {"nome": "título", "escrever": "titulo", "campo": [CAMPO_TEXTO]},
            {"nome": "enviar", "publicar": [botao("enviar short", "carregar short", "fazer upload do short",
                                                  "publicar short", "upload short", "subir short",
                                                  "enviar", "upload")]},
        ],
        "popups": [],
    },
    "instagram": {
        "pacotes": ["com.instagram.android"],
        "atividade": {"preferir": ["Reel", "ShareHandlerActivity"],
                      "evitar": ["Story", "Direct", "Custom", "Thread", "Broadcast"]},
        "passos": [
            {"nome": "editor: avançar", "tocar": [AVANCAR], "espera": 40},
            {"nome": "segundo avançar (se houver)", "tocar": [AVANCAR], "opcional": True, "espera": 5},
            {"nome": "legenda", "escrever": "legenda",
             "campo": [{"id": "caption", "classe": r"EditText$"}, CAMPO_TEXTO]},
            {"nome": "compartilhar", "publicar": [botao("compartilhar", "share", "publicar", "compartir")]},
        ],
        "popups": [],
    },
}
