#!/usr/bin/env bash
# Pinóquio Social: liga o piloto automático de todas as marcas (systemd do usuário, sem sudo).
#   phyjs  → eqpost (gera às 04:00) + eqpost-piloto (publica) + eqpost-termico (temperatura)
#   gpcvsf → datapost-piloto
#   todas  → pinoquio-relatorio (relatório de logs do dia em relatorios/, a cada 30 min)
#            pinoquio-metricas (23:40: visualizações lidas no celular → aprendizado)
#            pinoquio-site-agente (manda o estado ao site pinoquio.reinanbr.com; só com
#            PINOQUIO_SITE_TOKEN no .env)
#   toda pasta da raiz com um publicar.yaml que tenha o bloco "marca:" (invest, ilumitvale, cminme…)
#            → uma instância do modelo eqpost-marca@<pasta>
# Os arquivos de deploy/ trazem @RAIZ@ no lugar do caminho: aqui ele vira a pasta onde o projeto está.
# Desligar uma marca: systemctl --user disable --now eqpost-marca@<pasta>.timer
set -euo pipefail
RAIZ="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DEST="$HOME/.config/systemd/user"
mkdir -p "$DEST"
[ -f "$RAIZ/.env" ] || echo "⚠ falta o $RAIZ/.env (copie o .env.example e preencha: PIN do celular e contas)"

for u in eqpost.service eqpost.timer eqpost-piloto.service eqpost-piloto.timer eqpost-termico.service \
         eqpost-marca@.service eqpost-marca@.timer datapost-piloto.service datapost-piloto.timer \
         pinoquio-relatorio.service pinoquio-relatorio.timer \
         pinoquio-metricas.service pinoquio-metricas.timer pinoquio-site-agente.service; do
  sed "s|@RAIZ@|$RAIZ|g" "$RAIZ/deploy/$u" > "$DEST/$u"
done
mkdir -p "$RAIZ/phyjs/saida" "$RAIZ/gpcvsf/saida"
systemctl --user daemon-reload
systemctl --user enable --now eqpost.timer eqpost-piloto.timer datapost-piloto.timer eqpost-termico.service \
  pinoquio-relatorio.timer pinoquio-metricas.timer
if grep -q '^PINOQUIO_SITE_TOKEN=.' "$RAIZ/.env" 2>/dev/null; then
  systemctl --user enable --now pinoquio-site-agente.service
fi

for cfg in "$RAIZ"/*/publicar.yaml; do
  pasta="$(basename "$(dirname "$cfg")")"
  grep -q '^marca:' "$cfg" || continue
  mkdir -p "$RAIZ/$pasta/saida"
  systemctl --user enable --now "eqpost-marca@$pasta.timer"
done

# roda mesmo sem sessão aberta (depois de um reinício, sem login). Pode pedir senha.
loginctl enable-linger "$USER" 2>/dev/null || echo "⚠ rode: loginctl enable-linger $USER  (para funcionar sem login depois de reiniciar)"
systemctl --user list-timers --no-pager
