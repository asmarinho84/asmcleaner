#!/usr/bin/env bash
set -euo pipefail
BIN_NAME="asmcleaner"
REPO_URL="https://raw.githubusercontent.com/asmarinho84/asmcleaner/main"
INSTALL_DIR="$HOME/.local/share/asmcleaner"
BIN_DIR="$HOME/.local/bin"
DESKTOP_DIR="$HOME/.local/share/applications"
ICON_DIR="$HOME/.local/share/icons/hicolor/scalable/apps"
CREATE_DESKTOP=""
for arg in "$@"; do
  case "$arg" in --desktop) CREATE_DESKTOP="s" ;; --no-desktop) CREATE_DESKTOP="n" ;; esac
done
[[ $EUID -ne 0 ]] || { echo "ERRO: rode sem sudo." >&2; exit 1; }
PKGS=()
python3 -c "import tkinter" >/dev/null 2>&1 || PKGS+=(python3-tk)
command -v pkexec >/dev/null 2>&1 || PKGS+=(policykit-1)
command -v curl >/dev/null 2>&1 || PKGS+=(curl)
[[ ${#PKGS[@]} -eq 0 ]] || { sudo apt-get update -qq && sudo apt-get install -y "${PKGS[@]}"; }
mkdir -p "$INSTALL_DIR" "$BIN_DIR" "$DESKTOP_DIR" "$ICON_DIR"
SRC="$(cd "$(dirname "$(readlink -f "$0")")" && pwd)"
[[ -f "$SRC/asmcleaner.py" ]] && cp "$SRC/asmcleaner.py" "$INSTALL_DIR/asmcleaner.py" || curl -fsSL "$REPO_URL/asmcleaner.py" -o "$INSTALL_DIR/asmcleaner.py"
chmod +x "$INSTALL_DIR/asmcleaner.py"
ICON_PATH="$ICON_DIR/asmcleaner.svg"
cat > "$ICON_PATH" <<'SVG'
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 128 128">
  <rect x="8" y="8" width="112" height="112" rx="26" fill="#1e1e2e" stroke="#45475a" stroke-width="3"/>
  <rect x="33" y="34" width="24" height="5" rx="2.5" fill="#89b4fa"/>
  <rect x="41" y="29" width="8" height="5" rx="2" fill="#89b4fa"/>
  <path d="M26 42 H64 L60 94 A5 5 0 0 1 55 99 H35 A5 5 0 0 1 30 94 Z" fill="#313244" stroke="#89b4fa" stroke-width="4" stroke-linejoin="round"/>
  <line x1="39" y1="53" x2="39" y2="87" stroke="#89b4fa" stroke-width="3.5" stroke-linecap="round"/>
  <line x1="45" y1="53" x2="45" y2="87" stroke="#89b4fa" stroke-width="3.5" stroke-linecap="round"/>
  <line x1="51" y1="53" x2="51" y2="87" stroke="#89b4fa" stroke-width="3.5" stroke-linecap="round"/>
  <g transform="rotate(24 88 64)">
    <rect x="84" y="24" width="7" height="44" rx="3.5" fill="#f9e2af"/>
    <rect x="75" y="66" width="25" height="8" rx="3" fill="#89b4fa"/>
    <path d="M75 74 H100 L105 99 H70 Z" fill="#a6e3a1"/>
    <line x1="80" y1="78" x2="78" y2="97" stroke="#1e1e2e" stroke-width="2.5" stroke-linecap="round"/>
    <line x1="88" y1="78" x2="88" y2="97" stroke="#1e1e2e" stroke-width="2.5" stroke-linecap="round"/>
    <line x1="95" y1="78" x2="97" y2="97" stroke="#1e1e2e" stroke-width="2.5" stroke-linecap="round"/>
  </g>
</svg>
SVG
gtk-update-icon-cache -f -t "$HOME/.local/share/icons/hicolor" >/dev/null 2>&1 || true
printf '#!/usr/bin/env bash\nexec python3 "%s/asmcleaner.py" "$@"\n' "$INSTALL_DIR" > "$BIN_DIR/$BIN_NAME"
chmod +x "$BIN_DIR/$BIN_NAME"
grep -qxF 'export PATH="$HOME/.local/bin:$PATH"' "$HOME/.bashrc" 2>/dev/null || echo 'export PATH="$HOME/.local/bin:$PATH"' >> "$HOME/.bashrc"
printf '[Desktop Entry]\nVersion=1.0\nType=Application\nName=ASM Cleaner\nComment=Gerenciador de programas, limpeza de residuos e reparo APT/DPKG\nExec=%s/%s\nIcon=%s\nTerminal=false\nCategories=System;Utility;\nStartupNotify=true\n' "$BIN_DIR" "$BIN_NAME" "$ICON_PATH" > "$DESKTOP_DIR/asmcleaner.desktop"
chmod +x "$DESKTOP_DIR/asmcleaner.desktop"
command -v update-desktop-database >/dev/null 2>&1 && update-desktop-database "$DESKTOP_DIR" >/dev/null 2>&1 || true
DESK_DIR="$(xdg-user-dir DESKTOP 2>/dev/null || echo "$HOME/Desktop")"
[[ -d "$DESK_DIR" ]] || DESK_DIR="$HOME/Área de Trabalho"
[[ -z "$CREATE_DESKTOP" && -t 0 ]] && read -r -p "Criar atalho na Area de Trabalho? [s/N] " CREATE_DESKTOP
if [[ "$CREATE_DESKTOP" == [sS] && -d "$DESK_DIR" ]]; then
  cp "$DESKTOP_DIR/asmcleaner.desktop" "$DESK_DIR/asmcleaner.desktop"
  chmod +x "$DESK_DIR/asmcleaner.desktop"
  command -v gio >/dev/null 2>&1 && gio set "$DESK_DIR/asmcleaner.desktop" metadata::trusted true >/dev/null 2>&1 || true
fi
echo "OK: use o menu (ASM Cleaner) ou o comando 'asmcleaner'."
