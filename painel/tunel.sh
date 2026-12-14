#!/usr/bin/env bash
# Painel pela internet, com o túnel SSH grátis do localhost.run (nada para instalar).
#   painel/tunel.sh            (com o painel já rodando: python3 painel/servidor.py)
# A página continua exigindo a chave (PAINEL_CHAVE no .env): abra <endereço>/?chave=<PAINEL_CHAVE>.
# O endereço https://….lhr.life muda quando o túnel reconecta; o atual fica em painel/.tunel
# (fora do git). Não manda a sua chave SSH ao serviço (PubkeyAuthentication=no).
set -uo pipefail
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PORTA="${1:-8765}"
exec 3< <(sleep infinity)   # entrada aberta e muda: sem ela o ssh fecha a sessão e o endereço some

while true; do
  ssh -o StrictHostKeyChecking=accept-new -o ServerAliveInterval=30 -o ServerAliveCountMax=3 \
      -o ExitOnForwardFailure=yes -o PubkeyAuthentication=no -o IdentitiesOnly=yes \
      -R 80:127.0.0.1:"$PORTA" nokey@localhost.run <&3 2>&1 |
    while IFS= read -r linha; do
      if [[ "$linha" =~ (https://[a-z0-9]+\.app\.lhr\.life) ]]; then
        echo "${BASH_REMATCH[1]}" > "$DIR/.tunel"
        echo "$(date '+%F %T') painel em ${BASH_REMATCH[1]}/?chave=…"
      fi
    done
  rm -f "$DIR/.tunel"
  echo "$(date '+%F %T') o túnel caiu; reconectando em 10 s"
  sleep 10
done
