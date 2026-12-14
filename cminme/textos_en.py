"""Textos de apresentação em inglês para a publicação internacional.

Edite à vontade. Em cada modelo, {conta} vira o nome da conta no Instagram, sem o @.
Cada post usa sempre o mesmo modelo (escolhido a partir do id do post), então rodar o
organizador de novo não troca o texto de um post que já está na fila.

O texto original da legenda NÃO é reaproveitado: ele vem em várias línguas e às vezes
traz links ou menções que o TikTok, o Kwai e o YouTube não aceitam.
"""
import hashlib
import re

# Frase de apresentação, a primeira linha da legenda em todas as redes. No próprio Instagram,
# o trecho " on Instagram" / " on IG" é retirado (a menção logo abaixo já marca a conta).
APRESENTACOES = [
    "Meet @{conta} ✨ Go follow her on Instagram for more!",
    "All credits to @{conta} 💫 Show her some love on Instagram.",
    "@{conta} is on another level ✨ Follow her on Instagram.",
    "Your daily dose of @{conta} 💖 Go follow her on Instagram.",
    "Say hi to @{conta} 👋 Check out more of her content on Instagram.",
    "@{conta} just dropped this 📸 Follow her on IG for more.",
    "Spotlight on @{conta} 🌟 Don't forget to follow her on Instagram!",
    "Can't get enough of @{conta} 😍 Follow her on IG.",
    "@{conta} brightening up your feed ☀️ Go follow her on Instagram!",
    "Creator spotlight: @{conta} ✨ Follow her on Instagram for daily posts.",
    "Big love to @{conta} for this one 💕 Follow her on IG!",
    "Who else is a fan of @{conta}? 🙌 Follow her on Instagram.",
]

# Título curto (YouTube Shorts pede um título de até 100 caracteres).
TITULOS = [
    "Meet @{conta} ✨",
    "Spotlight: @{conta} 🌟",
    "@{conta} on another level ✨",
    "Daily dose of @{conta} 💖",
    "Say hi to @{conta} 👋",
    "Creator spotlight: @{conta}",
]

# Linha de crédito. Fora do Instagram, um @nome viraria link para uma conta daquela rede
# (talvez de outra pessoa), por isso a linha deixa claro que a conta é do Instagram.
CREDITO = "📸 IG: @{conta}"
CREDITO_INSTAGRAM = "📸 @{conta}"  # no Instagram, a menção marca a conta dela
# Sem link para o perfil: o @ basta.

# Hashtags neutras. O Instagram aceita no máximo 5 por post, e as outras redes rendem
# melhor com poucas, então cada legenda leva até MAX_HASHTAGS.
HASHTAGS_GERAIS = ["#model", "#beauty", "#style", "#fashion", "#instagood",
                   "#photooftheday", "#ootd", "#aesthetic", "#vibes", "#creator"]
HASHTAGS_PLATAFORMA = {
    "tiktok": ["#fyp", "#foryou"],
    "kwai": ["#kwai", "#viral"],
    "youtube_shorts": ["#shorts"],
    "instagram": ["#reels"],
}
MAX_HASHTAGS = 5


def _escolha(post_id: str, lista: list, sal: str = "") -> int:
    return int(hashlib.sha1((sal + post_id).encode()).hexdigest(), 16) % len(lista)


def _hashtags(post_id: str, plataforma: str) -> list:
    proprias = HASHTAGS_PLATAFORMA.get(plataforma, [])
    inicio = _escolha(post_id, HASHTAGS_GERAIS, "hashtags")
    gerais = [HASHTAGS_GERAIS[(inicio + i) % len(HASHTAGS_GERAIS)] for i in range(len(HASHTAGS_GERAIS))]
    return (proprias + gerais)[:MAX_HASHTAGS]


def textos_do_post(post_id: str, conta: str, plataformas: list) -> dict:
    """Legenda (e título, quando a rede usa) de cada plataforma, em inglês."""
    apresentacao = APRESENTACOES[_escolha(post_id, APRESENTACOES)].format(conta=conta)
    titulo = TITULOS[_escolha(post_id, TITULOS, "titulo")].format(conta=conta)
    credito = CREDITO.format(conta=conta)
    textos = {}
    for p in plataformas:
        tags = " ".join(_hashtags(post_id, p))
        if p == "instagram":
            frase = re.sub(r" on (Instagram|IG)\b", "", apresentacao)
            legenda = f"{frase}\n\n{CREDITO_INSTAGRAM.format(conta=conta)}\n\n{tags}"
            textos[p] = {"legenda": legenda}
        elif p == "youtube_shorts":
            descricao = f"{apresentacao}\n\n{credito}\n\n{tags}"
            textos[p] = {"titulo": f"{titulo} #shorts"[:100], "legenda": descricao}
        else:
            textos[p] = {"legenda": f"{apresentacao}\n\n{credito}\n\n{tags}"}
    return textos
