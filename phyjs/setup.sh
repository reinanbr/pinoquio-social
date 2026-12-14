#!/usr/bin/env bash
# Prepara o ambiente: venv + dependências Python. Não usa sudo.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"

command -v ffmpeg >/dev/null || { echo "✖ instale o ffmpeg (ex.: sudo pacman -S ffmpeg)"; exit 1; }
[ -d .venv ] || python3 -m venv .venv
.venv/bin/pip install -q --upgrade pip
.venv/bin/pip install -q -r requirements.txt
chmod +x eq
echo "✔ ambiente pronto"

if ! command -v latex >/dev/null; then
  cat <<'MSG'

ℹ LaTeX não encontrado: as fórmulas serão desenhadas pelo matplotlib (mathtext).
  Para qualidade tipográfica máxima, instale LaTeX (o sistema detecta sozinho):
    sudo pacman -S texlive-basic texlive-latex texlive-latexrecommended \
                   texlive-latexextra texlive-fontsrecommended texlive-science
  ou, sem sudo, TinyTeX: https://yihui.org/tinytex/
MSG
fi
./eq info
