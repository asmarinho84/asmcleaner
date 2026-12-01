#!/usr/bin/env bash
set -euo pipefail
rm -rf "$HOME/.local/share/asmcleaner" "$HOME/.local/bin/asmcleaner" "$HOME/.local/share/applications/asmcleaner.desktop" "$HOME/.local/share/icons/hicolor/scalable/apps/asmcleaner.svg"
for d in "$(xdg-user-dir DESKTOP 2>/dev/null || true)" "$HOME/Desktop" "$HOME/Área de Trabalho"; do
  [[ -f "$d/asmcleaner.desktop" ]] && rm -f "$d/asmcleaner.desktop"
done
gtk-update-icon-cache -f -t "$HOME/.local/share/icons/hicolor" >/dev/null 2>&1 || true
echo "ASM Cleaner removido."
