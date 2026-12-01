#!/usr/bin/env python3
import glob
import os
import re
import shutil
import subprocess
import threading
import tkinter as tk
from tkinter import ttk, messagebox

CRITICAL_PACKAGES = {
    "cinnamon", "cinnamon-core", "cinnamon-desktop-environment",
    "mint-meta-cinnamon", "mint-meta-core", "mintdesktop", "mintsystem",
    "xorg", "xserver-xorg", "systemd", "dbus", "network-manager",
    "apt", "dpkg", "sudo", "bash", "coreutils", "libc6", "python3",
    "grub-common", "grub-pc", "grub-efi-amd64", "linux-generic",
    "lightdm", "slick-greeter", "nemo", "pulseaudio", "pipewire"
}

PROTECTED_USER_DIRS = {
    "cinnamon", "nemo", "gtk-3.0", "gtk-4.0", "dconf", "pulse", "pipewire",
    "systemd", "autostart", "applications", "icons", "themes", "fonts",
    "mime", "keyrings", "gvfs-metadata", "xorg", "mintinstall", "glib-2.0",
    "flatpak", "Trash", "recently-used.xbel", "session", "fontconfig", "menus",
    "google-chrome", "chromium", "firefox", "thunderbird", "code", "vscodium",
    "blender", "freecad", "obs-studio", "audacity", "steam", "wine",
    "tailscale", "remmina", "virt-manager", "docker", "libreoffice", "vlc"
}

KNOWN_APP_INFO = {
    "unityhub": ("Unity Hub", "Engine / Jogos 3D"),
    "com.unity.hub": ("Unity Hub", "Engine / Jogos 3D"),
    "makehuman-community": ("MakeHuman (Personagens 3D)", "Modelagem 3D / CAD"),
    "blender": ("Blender", "Modelagem 3D / CAD"),
    "org.blender.blender": ("Blender", "Modelagem 3D / CAD"),
    "freecad": ("FreeCAD", "Modelagem 3D / CAD"),
    "org.freecadweb.freecad": ("FreeCAD", "Modelagem 3D / CAD"),
    "org.freecad.freecad": ("FreeCAD", "Modelagem 3D / CAD"),
    "com.orcaslicer.orcaslicer": ("OrcaSlicer", "Fatiador 3D"),
    "orca": ("Orca (Leitor de Tela)", "Acessibilidade"),
    "audacity": ("Audacity", "Áudio / Música"),
    "org.audacityteam.audacity": ("Audacity", "Áudio / Música"),
    "obs-studio": ("OBS Studio", "Vídeo / Multimídia"),
    "com.obsproject.studio": ("OBS Studio", "Vídeo / Multimídia"),
    "vlc": ("VLC Media Player", "Vídeo / Multimídia"),
    "org.videolan.vlc": ("VLC Media Player", "Vídeo / Multimídia"),
    "gimp": ("GIMP", "Editor de Imagem / Desenho"),
    "org.gimp.gimp": ("GIMP", "Editor de Imagem / Desenho"),
    "inkscape": ("Inkscape", "Editor de Imagem / Desenho"),
    "org.inkscape.inkscape": ("Inkscape", "Editor de Imagem / Desenho"),
    "krita": ("Krita", "Editor de Imagem / Desenho"),
    "org.kde.krita": ("Krita", "Editor de Imagem / Desenho"),
    "code": ("Visual Studio Code", "Desenvolvimento / Código"),
}

UPDATER_LOCK_PATHS = [
    "/var/lib/dpkg/lock",
    "/var/lib/dpkg/lock-frontend",
    "/var/cache/apt/archives/lock",
    "/var/lib/apt/lists/lock",
]


def run_cmd(cmd, shell=False):
    try:
        res = subprocess.run(
            cmd,
            shell=shell,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True
        )
        return res.returncode, res.stdout.strip(), res.stderr.strip()
    except Exception as e:
        return 1, "", str(e)


def get_active_package_managers():
    rc, out, _ = run_cmd(["ps", "-eo", "pid,args", "--no-headers"])
    if rc != 0 or not out:
        return []

    my_pid = os.getpid()
    patterns = (
        r"(^|/)apt(-get|-cache|-mark|-config)?(\s|$)",
        r"(^|/)dpkg(\s|$)",
        r"mintupdate",
        r"unattended-upgrades",
        r"synaptic",
        r"packagekitd",
    )
    found = []
    for line in out.splitlines():
        parts = line.strip().split(None, 1)
        if len(parts) < 2:
            continue
        try:
            pid = int(parts[0])
        except ValueError:
            continue
        cmd = parts[1].strip()
        if pid == my_pid or "asmcleaner.py" in cmd:
            continue
        if any(re.search(pat, cmd) for pat in patterns):
            found.append({"pid": pid, "cmd": cmd})
    return found


def is_package_manager_running():
    return len(get_active_package_managers()) > 0


def get_item_kind(pkg_name="", origin="", has_desktop=False):
    low = pkg_name.lower()
    if origin in ("Flatpak", "Snap") or has_desktop:
        return "Aplicativo"
    if re.match(r"^lib[a-z0-9]", low) or low.startswith(("gir1.2-", "python3-", "perl-", "ruby-")):
        return "Biblioteca / Lib"
    if "-theme" in low or "-icon" in low or low.startswith(("fonts-", "yaru-", "papirus-")):
        return "Tema / Ícone"
    return "Pacote / Ferramenta"


def classify_app(pkg_name="", app_title="", desc="", raw_cats=""):
    low = pkg_name.lower()
    if low in KNOWN_APP_INFO:
        return KNOWN_APP_INFO[low][1]
    last_part = low.split(".")[-1]
    if last_part in KNOWN_APP_INFO:
        return KNOWN_APP_INFO[last_part][1]

    blob = f"{pkg_name} {app_title} {desc} {raw_cats}".lower()

    if any(k in blob for k in ("unity", "unreal", "godot", "game engine")):
        return "Engine / Jogos 3D"
    if any(k in blob for k in ("slicer", "orcaslicer", "prusaslicer", "cura", "bambustudio")):
        return "Fatiador 3D"
    if any(k in blob for k in ("blender", "freecad", "openscad", "makehuman", "3dgraphics", "cad", "mesh", "sculpt")):
        return "Modelagem 3D / CAD"
    if any(k in blob for k in ("gimp", "inkscape", "krita", "rastergraphics", "vectorgraphics", "imagem", "photo", "paint", "desenho", "draw", "pixel")):
        return "Editor de Imagem / Desenho"
    if any(k in blob for k in ("audacity", "lmms", "ardour", "audio", "music", "sound", "karaoke", "organ", "synth", "mixer")):
        return "Áudio / Música"
    if any(k in blob for k in ("vlc", "obs", "kdenlive", "shotcut", "video", "multimedia", "audiovideo", "media", "cinema", "stream")):
        return "Vídeo / Multimídia"
    if any(k in blob for k in ("libreoffice", "gedit", "xed", "mousepad", "texteditor", "wordprocessor", "office", "pdf", "document", "texto")):
        return "Editor de Texto / Office"
    if any(k in blob for k in ("git", "python", "node", "gcc", "clang", "code", "ide", "terminal", "ssh", "docker", "development", "compilador")):
        return "Desenvolvimento / Código"
    if any(k in blob for k in ("chrome", "firefox", "chromium", "browser", "network", "vpn", "tailscale", "curl", "wget", "ftp", "rede")):
        return "Navegador / Rede"
    if any(k in blob for k in ("game", "steam", "lutris", "emulador", "emulator", "retroarch")):
        return "Jogos / Emulação"
    if any(k in blob for k in ("screen reader", "acessibilidade", "accessibility")):
        return "Acessibilidade"
    return "Utilitário / Sistema"


def build_desktop_metadata_map():
    meta_map = {}
    desktop_dirs = [
        "/usr/share/applications",
        "/usr/local/share/applications",
        os.path.expanduser("~/.local/share/applications"),
        "/var/lib/flatpak/exports/share/applications",
        os.path.expanduser("~/.local/share/flatpak/exports/share/applications"),
    ]
    for d in desktop_dirs:
        if not os.path.isdir(d):
            continue
        for fp in glob.glob(os.path.join(d, "*.desktop")):
            base = os.path.basename(fp)[:-8].lower()
            app_name = ""
            cats = ""
            try:
                with open(fp, "r", encoding="utf-8", errors="ignore") as f:
                    for line in f:
                        if line.startswith("Name=") and not app_name:
                            app_name = line.split("=", 1)[1].strip()
                        elif line.startswith("Categories=") and not cats:
                            cats = line.split("=", 1)[1].strip()
            except OSError:
                pass
            entry = {"name": app_name, "cats": cats, "has_desktop": True}
            meta_map[base] = entry
            last_token = base.split(".")[-1]
            meta_map.setdefault(last_token, entry)
    return meta_map


def dpkg_ver_compare(v1, v2):
    if not v1 or not v2 or v1 == "-" or v2 == "-":
        return 0
    if subprocess.run(["dpkg", "--compare-versions", v1, "gt", v2]).returncode == 0:
        return 1
    if subprocess.run(["dpkg", "--compare-versions", v1, "lt", v2]).returncode == 0:
        return -1
    return 0


def format_size(size_bytes):
    if size_bytes <= 0:
        return "0 B"
    units = ["B", "KB", "MB", "GB", "TB"]
    idx = 0
    val = float(size_bytes)
    while val >= 1024 and idx < len(units) - 1:
        val /= 1024.0
        idx += 1
    return f"{val:.2f} {units[idx]}"


def get_dir_size(path):
    total = 0
    if not os.path.exists(path):
        return 0
    if os.path.isfile(path) or os.path.islink(path):
        try:
            return os.path.getsize(path)
        except OSError:
            return 0
    for root, dirs, files in os.walk(path, followlinks=False):
        for f in files:
            fp = os.path.join(root, f)
            try:
                if not os.path.islink(fp):
                    total += os.path.getsize(fp)
            except OSError:
                pass
    return total


def is_safe_user_path(path):
    home = os.path.realpath(os.path.expanduser("~"))
    real_p = os.path.realpath(path)
    if real_p == home:
        return False
    return real_p.startswith(home + os.sep)


class MintCleanerApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Mint Cleaner & App Manager")
        self.geometry("1400x720")
        self.minsize(1150, 620)
        self.configure(bg="#1e1e2e")

        self.apps_data = []
        self.junk_items = []
        self.filtered_junk_items = []
        self.junk_vars = {}
        self.repair_items = []
        self.repair_vars = {}
        self.is_busy = False

        self._setup_styles()
        self._build_ui()
        self.load_apps_async()

    def _setup_styles(self):
        style = ttk.Style(self)
        style.theme_use("clam")

        style.configure("TFrame", background="#1e1e2e")
        style.configure("Sidebar.TFrame", background="#181825")
        style.configure("Header.TLabel", background="#1e1e2e", foreground="#cdd6f4", font=("Sans", 15, "bold"))
        style.configure("SubHeader.TLabel", background="#1e1e2e", foreground="#a6adc8", font=("Sans", 10))
        style.configure("Status.TLabel", background="#181825", foreground="#a6e3a1", font=("Sans", 9))

        style.configure(
            "Custom.Horizontal.TProgressbar",
            troughcolor="#313244",
            background="#89b4fa",
            bordercolor="#181825",
            lightcolor="#89b4fa",
            darkcolor="#89b4fa",
            thickness=12
        )

        style.configure(
            "Treeview",
            background="#313244",
            foreground="#cdd6f4",
            fieldbackground="#313244",
            rowheight=28,
            font=("Sans", 10)
        )
        style.configure(
            "Treeview.Heading",
            background="#45475a",
            foreground="#ffffff",
            font=("Sans", 10, "bold")
        )
        style.map("Treeview", background=[("selected", "#585b70")])

    def _build_ui(self):
        sidebar = ttk.Frame(self, style="Sidebar.TFrame", width=230)
        sidebar.pack(side=tk.LEFT, fill=tk.Y)
        sidebar.pack_propagate(False)

        title_lbl = tk.Label(
            sidebar,
            text="Mint Cleaner\n& Gerenciador",
            bg="#181825",
            fg="#89b4fa",
            font=("Sans", 14, "bold"),
            justify=tk.LEFT,
            pady=20,
            padx=18
        )
        title_lbl.pack(anchor="w")

        self.nav_buttons = {}
        nav_defs = [
            ("apps", "📦  Programas Instalados"),
            ("junk", "🧹  Limpeza & Resíduos"),
            ("repair", "🛠️  Reparo & Atualizadores"),
        ]
        for tab_key, label_txt in nav_defs:
            btn = tk.Button(
                sidebar,
                text=label_txt,
                bg="#181825",
                fg="#cdd6f4",
                activebackground="#45475a",
                activeforeground="#ffffff",
                relief=tk.FLAT,
                font=("Sans", 10, "bold"),
                anchor="w",
                padx=18,
                pady=12,
                command=lambda k=tab_key: self.switch_tab(k)
            )
            btn.pack(fill=tk.X, pady=2)
            self.nav_buttons[tab_key] = btn

        info_box = tk.Label(
            sidebar,
            text="Segurança Ativa:\n• Simulação --dry-run\n• Bloqueio de pacotes\n  vitais do Cinnamon\n• Sem tocar no banco\n  dpkg/status ou chaves\n• Avisos de repo exibidos\n  sem apagar fontes",
            bg="#181825",
            fg="#9399b2",
            font=("Sans", 9),
            justify=tk.LEFT,
            padx=18,
            pady=20
        )
        info_box.pack(side=tk.BOTTOM, anchor="w")

        self.main_area = ttk.Frame(self)
        self.main_area.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True)

        status_bar = ttk.Frame(self.main_area, style="Sidebar.TFrame")
        status_bar.pack(side=tk.BOTTOM, fill=tk.X)

        self.status_var = tk.StringVar(value="Pronto.")
        ttk.Label(status_bar, textvariable=self.status_var, style="Status.TLabel", padding=(12, 8)).pack(side=tk.LEFT)

        self.progress_bar = ttk.Progressbar(
            status_bar,
            style="Custom.Horizontal.TProgressbar",
            mode="indeterminate",
            length=240
        )
        self.progress_pct_var = tk.StringVar(value="")
        self.progress_pct_lbl = tk.Label(
            status_bar,
            textvariable=self.progress_pct_var,
            bg="#181825",
            fg="#89b4fa",
            font=("Sans", 9, "bold"),
            padx=8
        )

        self.tabs = {
            "apps": ttk.Frame(self.main_area),
            "junk": ttk.Frame(self.main_area),
            "repair": ttk.Frame(self.main_area),
        }

        self._build_apps_tab()
        self._build_junk_tab()
        self._build_repair_tab()

        self.tabs["apps"].pack(fill=tk.BOTH, expand=True)
        self.nav_buttons["apps"].configure(bg="#313244", fg="#ffffff")

    def start_progress(self, status_text, determinate=False, maximum=100):
        self.is_busy = True
        self.status_var.set(status_text)
        self._set_action_buttons_state(tk.DISABLED)

        self.progress_bar.stop()
        if determinate:
            self.progress_bar.configure(mode="determinate", maximum=max(1, maximum), value=0)
            self.progress_pct_var.set("0%")
        else:
            self.progress_bar.configure(mode="indeterminate")
            self.progress_pct_var.set("Processando...")
            self.progress_bar.start(12)

        self.progress_pct_lbl.pack(side=tk.RIGHT, padx=(0, 12))
        self.progress_bar.pack(side=tk.RIGHT, padx=(10, 4), pady=8)

    def update_progress(self, current, total, status_text=None):
        if status_text:
            self.status_var.set(status_text)
        if total > 0:
            pct = min(100, int((current / total) * 100))
            self.progress_bar.configure(value=current, maximum=total)
            self.progress_pct_var.set(f"{pct}%")

    def stop_progress(self, status_text=None):
        self.is_busy = False
        self.progress_bar.stop()
        self.progress_bar.pack_forget()
        self.progress_pct_lbl.pack_forget()
        self.progress_pct_var.set("")
        if status_text:
            self.status_var.set(status_text)
        self._set_action_buttons_state(tk.NORMAL)

    def _set_action_buttons_state(self, state):
        for btn_name in (
            "btn_remove_app", "btn_refresh_apps", "btn_check_versions",
            "btn_scan_junk", "btn_clean_junk",
            "btn_scan_repair", "btn_inspect_repos", "btn_run_repair"
        ):
            btn = getattr(self, btn_name, None)
            if btn and btn.winfo_exists():
                btn.configure(state=state)

    def switch_tab(self, tab_name):
        for key, frame in self.tabs.items():
            frame.pack_forget()
            self.nav_buttons[key].configure(bg="#181825", fg="#cdd6f4")

        self.tabs[tab_name].pack(fill=tk.BOTH, expand=True)
        self.nav_buttons[tab_name].configure(bg="#313244", fg="#ffffff")

        if tab_name == "junk" and not self.junk_items and not self.is_busy:
            self.scan_junk_async()
        elif tab_name == "repair" and not self.repair_items and not self.is_busy:
            self.scan_repair_async()

    # ==========================================================
    # ABA 1: PROGRAMAS INSTALADOS
    # ==========================================================
    def _build_apps_tab(self):
        tab = self.tabs["apps"]
        header = ttk.Frame(tab, padding=(20, 15, 20, 10))
        header.pack(fill=tk.X)

        ttk.Label(header, text="Gerenciador de Aplicativos Instalados", style="Header.TLabel").pack(anchor="w")
        ttk.Label(
            header,
            text="Mostra o nome real do aplicativo, tipo (App vs. Biblioteca/Tema), função, versão e trava remoções arriscadas.",
            style="SubHeader.TLabel"
        ).pack(anchor="w")

        controls = ttk.Frame(tab, padding=(20, 5, 20, 10))
        controls.pack(fill=tk.X)

        tk.Label(controls, text="Buscar:", bg="#1e1e2e", fg="#cdd6f4").pack(side=tk.LEFT)
        self.search_var = tk.StringVar()
        self.search_var.trace_add("write", lambda *_: self.filter_apps())
        search_entry = tk.Entry(
            controls, textvariable=self.search_var, bg="#313244", fg="#ffffff",
            insertbackground="white", relief=tk.FLAT, width=20
        )
        search_entry.pack(side=tk.LEFT, padx=(6, 8), ipady=4)

        tk.Label(controls, text="Exibir:", bg="#1e1e2e", fg="#cdd6f4").pack(side=tk.LEFT)
        self.kind_filter = ttk.Combobox(
            controls,
            values=["Apenas Aplicativos", "Todos", "Pacote / Ferramenta", "Biblioteca / Lib", "Tema / Ícone"],
            state="readonly",
            width=18
        )
        self.kind_filter.set("Apenas Aplicativos")
        self.kind_filter.bind("<<ComboboxSelected>>", lambda *_: self.filter_apps())
        self.kind_filter.pack(side=tk.LEFT, padx=(6, 8))

        tk.Label(controls, text="Tipo/Uso:", bg="#1e1e2e", fg="#cdd6f4").pack(side=tk.LEFT)
        self.category_filter = ttk.Combobox(
            controls,
            values=[
                "Todos",
                "Engine / Jogos 3D",
                "Modelagem 3D / CAD",
                "Fatiador 3D",
                "Editor de Imagem / Desenho",
                "Áudio / Música",
                "Vídeo / Multimídia",
                "Editor de Texto / Office",
                "Desenvolvimento / Código",
                "Navegador / Rede",
                "Jogos / Emulação",
                "Acessibilidade",
                "Utilitário / Sistema"
            ],
            state="readonly",
            width=20
        )
        self.category_filter.set("Todos")
        self.category_filter.bind("<<ComboboxSelected>>", lambda *_: self.filter_apps())
        self.category_filter.pack(side=tk.LEFT, padx=(6, 8))

        tk.Label(controls, text="Origem:", bg="#1e1e2e", fg="#cdd6f4").pack(side=tk.LEFT)
        self.origin_filter = ttk.Combobox(
            controls, values=["Todos", "APT (Manual)", "Flatpak", "Snap"], state="readonly", width=13
        )
        self.origin_filter.set("Todos")
        self.origin_filter.bind("<<ComboboxSelected>>", lambda *_: self.filter_apps())
        self.origin_filter.pack(side=tk.LEFT, padx=(6, 8))

        self.btn_refresh_apps = tk.Button(
            controls,
            text="🔄 Atualizar",
            bg="#45475a",
            fg="#ffffff",
            relief=tk.FLAT,
            padx=8,
            pady=4,
            command=self.load_apps_async
        )
        self.btn_refresh_apps.pack(side=tk.LEFT, padx=(0, 6))

        self.btn_check_versions = tk.Button(
            controls,
            text="🔎 Checar Versões",
            bg="#89b4fa",
            fg="#11111b",
            font=("Sans", 9, "bold"),
            relief=tk.FLAT,
            padx=8,
            pady=4,
            command=self.check_latest_versions_async
        )
        self.btn_check_versions.pack(side=tk.LEFT)

        self.btn_remove_app = tk.Button(
            controls,
            text="🗑️ Remover Selecionado",
            bg="#f38ba8",
            fg="#11111b",
            font=("Sans", 10, "bold"),
            relief=tk.FLAT,
            padx=10,
            pady=4,
            command=self.remove_selected_app
        )
        self.btn_remove_app.pack(side=tk.RIGHT)

        tree_frame = ttk.Frame(tab, padding=(20, 0, 20, 15))
        tree_frame.pack(fill=tk.BOTH, expand=True)

        columns = ("app_name", "name", "kind", "category", "version", "origin", "size", "risk")
        self.apps_tree = ttk.Treeview(tree_frame, columns=columns, show="headings", selectmode="browse")
        self.apps_tree.heading("app_name", text="Aplicativo / Identidade")
        self.apps_tree.heading("name", text="Pacote / ID Técnico")
        self.apps_tree.heading("kind", text="Tipo de Item")
        self.apps_tree.heading("category", text="Para que Serve")
        self.apps_tree.heading("version", text="Versão")
        self.apps_tree.heading("origin", text="Origem")
        self.apps_tree.heading("size", text="Tamanho")
        self.apps_tree.heading("risk", text="Segurança")

        self.apps_tree.column("app_name", width=220)
        self.apps_tree.column("name", width=190)
        self.apps_tree.column("kind", width=130, anchor="center")
        self.apps_tree.column("category", width=175)
        self.apps_tree.column("version", width=135)
        self.apps_tree.column("origin", width=115, anchor="center")
        self.apps_tree.column("size", width=85, anchor="e")
        self.apps_tree.column("risk", width=165, anchor="center")

        scrollbar = ttk.Scrollbar(tree_frame, orient=tk.VERTICAL, command=self.apps_tree.yview)
        self.apps_tree.configure(yscrollcommand=scrollbar.set)

        self.apps_tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

    def load_apps_async(self):
        self.start_progress("Mapeando aplicativos reais, bibliotecas e categorias...", determinate=False)
        threading.Thread(target=self._fetch_apps, daemon=True).start()

    def _fetch_apps(self):
        items = []
        meta_map = build_desktop_metadata_map()

        rc, manual_out, _ = run_cmd(["apt-mark", "showmanual"])
        manual_set = set(manual_out.splitlines()) if rc == 0 else set()

        rc, dpkg_out, _ = run_cmd(
            ["dpkg-query", "-Wf", "${Package}\t${Version}\t${Installed-Size}\t${binary:Summary}\n"]
        )
        if rc == 0:
            for line in dpkg_out.splitlines():
                parts = line.split("\t", 3)
                if len(parts) < 3:
                    continue
                pkg = parts[0].strip()
                if pkg not in manual_set:
                    continue
                version = parts[1].strip() or "-"
                try:
                    size_kb = int(parts[2].strip())
                except ValueError:
                    size_kb = 0
                desc = parts[3].strip() if len(parts) > 3 else ""

                low = pkg.lower()
                meta = meta_map.get(low) or meta_map.get(low.split(".")[-1], {})
                has_desktop = bool(meta.get("has_desktop"))
                raw_cats = meta.get("cats", "")

                if low in KNOWN_APP_INFO:
                    app_title = KNOWN_APP_INFO[low][0]
                    kind = "Aplicativo"
                else:
                    app_title = meta.get("name") or desc or pkg
                    kind = get_item_kind(pkg, "APT (Manual)", has_desktop=has_desktop)

                category = classify_app(pkg, app_title, desc, raw_cats)

                if pkg in CRITICAL_PACKAGES or pkg.startswith(("linux-image-", "linux-headers-", "mint-meta-")):
                    risk = "🔒 Sistema (Não remover)"
                elif kind != "Aplicativo":
                    risk = "⚠️ Não é App direto"
                else:
                    risk = "✅ Seguro para avaliar"

                items.append({
                    "app_name": app_title,
                    "name": pkg,
                    "kind": kind,
                    "category": category,
                    "version": version,
                    "raw_version": version,
                    "latest_status": "Clique em Checar",
                    "origin": "APT (Manual)",
                    "size_bytes": size_kb * 1024,
                    "size_str": format_size(size_kb * 1024),
                    "risk": risk,
                    "desc": desc
                })

        rc, fp_out, _ = run_cmd(["flatpak", "list", "--app", "--columns=application,name,version,size"])
        if rc == 0 and fp_out:
            raw_fp = []
            id_counts = {}
            for line in fp_out.splitlines():
                parts = line.split("\t")
                if len(parts) >= 2:
                    app_id = parts[0].strip()
                    app_name = parts[1].strip()
                    app_ver = parts[2].strip() if len(parts) > 2 and parts[2].strip() else "-"
                    app_size = parts[3].strip() if len(parts) > 3 and parts[3].strip() else "-"
                    id_counts[app_id] = id_counts.get(app_id, 0) + 1
                    raw_fp.append((app_id, app_name, app_ver, app_size))

            for app_id, app_name, app_ver, app_size in raw_fp:
                ver_label = f"{app_ver} ({id_counts[app_id]}x)" if id_counts[app_id] > 1 else app_ver
                low = app_id.lower()
                meta = meta_map.get(low) or meta_map.get(low.split(".")[-1], {})
                raw_cats = meta.get("cats", "")
                friendly_name = (
                    KNOWN_APP_INFO.get(low, (None, None))[0]
                    or KNOWN_APP_INFO.get(low.split(".")[-1], (None, None))[0]
                    or app_name
                )
                category = classify_app(app_id, friendly_name, app_name, raw_cats)
                items.append({
                    "app_name": friendly_name,
                    "name": app_id,
                    "kind": "Aplicativo",
                    "category": category,
                    "version": ver_label,
                    "raw_version": app_ver,
                    "latest_status": "Clique em Checar",
                    "origin": "Flatpak",
                    "size_bytes": 0,
                    "size_str": app_size,
                    "risk": "✅ App Usuário (Seguro)",
                    "desc": app_name
                })

        rc, snap_out, _ = run_cmd(["snap", "list"])
        if rc == 0 and snap_out:
            rc_all, snap_all_out, _ = run_cmd(["snap", "list", "--all"])
            rev_counts = {}
            if rc_all == 0 and snap_all_out:
                for line in snap_all_out.splitlines()[1:]:
                    cols = line.split()
                    if cols:
                        rev_counts[cols[0]] = rev_counts.get(cols[0], 0) + 1

            for line in snap_out.splitlines()[1:]:
                cols = line.split()
                if cols:
                    snap_name = cols[0]
                    snap_ver = cols[1] if len(cols) > 1 else "-"
                    revs = rev_counts.get(snap_name, 1)
                    ver_label = f"{snap_ver} ({revs} rev)" if revs > 1 else snap_ver
                    low = snap_name.lower()
                    meta = meta_map.get(low, {})
                    raw_cats = meta.get("cats", "")
                    friendly_name = KNOWN_APP_INFO.get(low, (None, None))[0] or meta.get("name") or snap_name
                    category = classify_app(snap_name, friendly_name, f"Snap {snap_ver}", raw_cats)
                    is_base = snap_name in ("core", "core20", "core22", "core24", "snapd", "bare")
                    risk = "🔒 Base Snap" if is_base else "✅ App Usuário (Seguro)"
                    kind = "Pacote / Ferramenta" if is_base else "Aplicativo"
                    items.append({
                        "app_name": friendly_name,
                        "name": snap_name,
                        "kind": kind,
                        "category": category,
                        "version": ver_label,
                        "raw_version": snap_ver,
                        "latest_status": "Versão ativa",
                        "origin": "Snap",
                        "size_bytes": 0,
                        "size_str": "-",
                        "risk": risk,
                        "desc": f"Snap ({snap_ver})"
                    })

        items.sort(key=lambda x: (0 if x["kind"] == "Aplicativo" else 1, x["app_name"].lower()))
        self.apps_data = items
        self.after(0, self.filter_apps)
        self.after(0, lambda: self.stop_progress(f"Total mapeado: {len(items)} itens."))

    def check_latest_versions_async(self):
        if not self.apps_data or self.is_busy:
            return
        self.start_progress("Comparando versões instaladas com repositórios APT e Flatpak...", determinate=False)
        threading.Thread(target=self._check_latest_versions_worker, daemon=True).start()

    def _check_latest_versions_worker(self):
        apt_items = [a for a in self.apps_data if a["origin"] == "APT (Manual)"]
        if apt_items:
            pkg_names = [a["name"] for a in apt_items]
            candidate_map = {}
            for i in range(0, len(pkg_names), 50):
                batch = pkg_names[i:i + 50]
                rc, out, _ = run_cmd(["apt-cache", "policy"] + batch)
                if rc == 0 and out:
                    current_pkg = None
                    for line in out.splitlines():
                        if not line.startswith(" ") and line.endswith(":"):
                            current_pkg = line[:-1].strip()
                        elif current_pkg and "Candidate:" in line:
                            cand = line.split("Candidate:", 1)[1].strip()
                            candidate_map[current_pkg] = cand

            for item in apt_items:
                cand = candidate_map.get(item["name"], "")
                if not cand or cand == "(none)":
                    item["latest_status"] = "Sem candidato"
                else:
                    cmp = dpkg_ver_compare(cand, item["raw_version"])
                    if cmp > 0:
                        item["latest_status"] = f"⬆️ Mais nova: {cand}"
                    else:
                        item["latest_status"] = "✅ Mais recente"

        fp_items = [a for a in self.apps_data if a["origin"] == "Flatpak"]
        if fp_items:
            rc, rem_out, _ = run_cmd(["flatpak", "remote-ls", "--app", "--columns=application,version"])
            remote_ver_map = {}
            if rc == 0 and rem_out:
                for line in rem_out.splitlines():
                    parts = line.split("\t")
                    if parts:
                        app_id = parts[0].strip()
                        r_ver = parts[1].strip() if len(parts) > 1 and parts[1].strip() else ""
                        if r_ver and (app_id not in remote_ver_map or r_ver > remote_ver_map[app_id]):
                            remote_ver_map[app_id] = r_ver

            for item in fp_items:
                r_ver = remote_ver_map.get(item["name"], "")
                if not r_ver:
                    item["latest_status"] = "ℹ️ Sem versão remota"
                elif r_ver != item["raw_version"] and item["raw_version"] != "-":
                    item["latest_status"] = f"🔄 Remoto: {r_ver}"
                else:
                    item["latest_status"] = "✅ Mais recente"

        self.after(0, self.filter_apps)
        self.after(0, lambda: self.stop_progress("Verificação de versões concluída."))

    def filter_apps(self):
        query = self.search_var.get().lower().strip()
        origin = self.origin_filter.get()
        category = self.category_filter.get()
        kind = self.kind_filter.get()

        for row in self.apps_tree.get_children():
            self.apps_tree.delete(row)

        for item in self.apps_data:
            if kind != "Todos" and item["kind"] != kind:
                continue
            if origin != "Todos" and item["origin"] != origin:
                continue
            if category != "Todos" and item["category"] != category:
                continue
            if (
                query
                and query not in item["app_name"].lower()
                and query not in item["name"].lower()
                and query not in item["kind"].lower()
                and query not in item["category"].lower()
                and query not in item["version"].lower()
                and query not in item["desc"].lower()
            ):
                continue
            self.apps_tree.insert(
                "",
                tk.END,
                values=(
                    item["app_name"],
                    item["name"],
                    item["kind"],
                    item["category"],
                    item["version"],
                    item["origin"],
                    item["size_str"],
                    item["risk"]
                )
            )

    def remove_selected_app(self):
        if self.is_busy:
            return
        selected = self.apps_tree.selection()
        if not selected:
            messagebox.showinfo("Aviso", "Selecione um aplicativo na lista primeiro.")
            return

        vals = self.apps_tree.item(selected[0], "values")
        app_title, pkg_name, kind, category, version, origin, _, risk = vals

        if "🔒" in risk:
            messagebox.showerror(
                "Bloqueio de Segurança",
                f"'{app_title}' ({pkg_name}) faz parte da estrutura crítica do sistema/Cinnamon e foi bloqueado."
            )
            return

        if kind != "Aplicativo":
            proceed_non_app = messagebox.askyesno(
                "Atenção: Não é um Aplicativo Principal",
                f"O item selecionado é '{pkg_name}' ({kind} — {app_title}).\n\n"
                "Remover bibliotecas ou temas pode afetar outros programas.\n"
                "Tem certeza de que deseja continuar mesmo assim?"
            )
            if not proceed_non_app:
                return

        if origin == "APT (Manual)":
            self.status_var.set(f"Simulando remoção segura de {pkg_name}...")
            rc, out, _ = run_cmd(["apt-get", "remove", "--dry-run", pkg_name])
            removed_pkgs = [line.split()[1] for line in out.splitlines() if line.startswith("Remv ")]

            danger = [p for p in removed_pkgs if p in CRITICAL_PACKAGES or p.startswith("mint-meta-")]
            if danger:
                messagebox.showerror(
                    "Remoção Cancelada (Risco Crítico)",
                    f"Remover '{pkg_name}' também removeria pacotes essenciais do sistema:\n\n{', '.join(danger)}\n\nOperação bloqueada!"
                )
                self.status_var.set("Operação bloqueada por segurança.")
                return

            sim_summary = "\n".join(removed_pkgs[:15])
            if len(removed_pkgs) > 15:
                sim_summary += f"\n... e mais {len(removed_pkgs) - 15} dependências."

            confirm = messagebox.askyesno(
                "Confirmar Desinstalação (APT)",
                f"Aplicativo: {app_title}\nPacote: {pkg_name} [{category}]\nVersão: {version}\n\n"
                f"Pacotes que serão removidos na simulação:\n{sim_summary or pkg_name}\n\n"
                "Deseja desinstalar e limpar arquivos de configuração (--purge)?"
            )
            if confirm:
                self._execute_privileged(
                    ["apt-get", "purge", "-y", pkg_name],
                    f"Removendo {app_title} ({pkg_name})...",
                    callback=self.load_apps_async
                )

        elif origin == "Flatpak":
            confirm = messagebox.askyesno(
                "Confirmar Desinstalação (Flatpak)",
                f"Deseja remover o aplicativo Flatpak:\n{app_title} ({pkg_name}) [{category}] — Versão: {version}?"
            )
            if confirm:
                self.start_progress(f"Removendo Flatpak {app_title}...", determinate=False)
                threading.Thread(
                    target=self._run_user_uninstall,
                    args=(["flatpak", "uninstall", "-y", pkg_name], app_title),
                    daemon=True
                ).start()

        elif origin == "Snap":
            confirm = messagebox.askyesno(
                "Confirmar Desinstalação (Snap)",
                f"Deseja remover o pacote Snap '{app_title}' ({pkg_name}) [{category}] (Versão: {version})?"
            )
            if confirm:
                self._execute_privileged(
                    ["snap", "remove", pkg_name],
                    f"Removendo Snap {app_title}...",
                    callback=self.load_apps_async
                )

    def _run_user_uninstall(self, cmd, name):
        rc, _, err = run_cmd(cmd)
        if rc == 0:
            self.after(0, lambda: self.stop_progress(f"'{name}' removido com sucesso."))
            self.after(0, lambda: messagebox.showinfo("Concluído", f"'{name}' removido com sucesso!"))
            self.after(0, self.load_apps_async)
        else:
            self.after(0, lambda: self.stop_progress("Erro na remoção."))
            self.after(0, lambda: messagebox.showerror("Erro", f"Falha ao remover '{name}':\n{err}"))

    def _execute_privileged(self, cmd_list, status_msg, callback=None):
        self.start_progress(status_msg, determinate=False)
        full_cmd = ["pkexec"] + cmd_list

        def worker():
            rc, out, err = run_cmd(full_cmd)
            if rc == 0:
                self.after(0, lambda: self.stop_progress("Operação concluída com sucesso."))
                self.after(0, lambda: messagebox.showinfo("Sucesso", "Operação concluída com sucesso!"))
                if callback:
                    self.after(0, callback)
            else:
                self.after(0, lambda: self.stop_progress("Operação interrompida."))
                self.after(0, lambda: messagebox.showerror("Aviso / Erro", f"A operação não foi concluída:\n{err or out}"))

        threading.Thread(target=worker, daemon=True).start()

    # ==========================================================
    # ABA 2: LIMPEZA DE LIXO E RESTOS DE SOFTWARES
    # ==========================================================
    def _build_junk_tab(self):
        tab = self.tabs["junk"]
        header = ttk.Frame(tab, padding=(20, 15, 20, 8))
        header.pack(fill=tk.X)

        ttk.Label(header, text="Limpeza de Sistema & Resíduos de Programas", style="Header.TLabel").pack(anchor="w")
        ttk.Label(
            header,
            text="Analisa caches, lixeira, miniaturas, pacotes órfãos e sobras de softwares sem apagar arquivos críticos.",
            style="SubHeader.TLabel"
        ).pack(anchor="w")

        actions = ttk.Frame(tab, padding=(20, 5, 20, 6))
        actions.pack(fill=tk.X)

        self.btn_scan_junk = tk.Button(
            actions,
            text="🔍 Analisar Agora",
            bg="#89b4fa",
            fg="#11111b",
            font=("Sans", 10, "bold"),
            relief=tk.FLAT,
            padx=12,
            pady=5,
            command=self.scan_junk_async
        )
        self.btn_scan_junk.pack(side=tk.LEFT, padx=(0, 8))

        tk.Button(
            actions,
            text="☑️ Marcar/Desmarcar Linha",
            bg="#45475a",
            fg="#ffffff",
            relief=tk.FLAT,
            padx=10,
            pady=5,
            command=self.toggle_selected_junk_rows
        ).pack(side=tk.LEFT, padx=(0, 6))

        tk.Button(
            actions,
            text="✅ Marcar Filtrados",
            bg="#45475a",
            fg="#ffffff",
            relief=tk.FLAT,
            padx=10,
            pady=5,
            command=lambda: self.toggle_filtered_junk(True)
        ).pack(side=tk.LEFT, padx=(0, 6))

        tk.Button(
            actions,
            text="⬜ Desmarcar Filtrados",
            bg="#45475a",
            fg="#ffffff",
            relief=tk.FLAT,
            padx=10,
            pady=5,
            command=lambda: self.toggle_filtered_junk(False)
        ).pack(side=tk.LEFT, padx=(0, 8))

        tk.Button(
            actions,
            text="📋 Copiar Lista (Texto)",
            bg="#cba6f7",
            fg="#11111b",
            font=("Sans", 10, "bold"),
            relief=tk.FLAT,
            padx=12,
            pady=5,
            command=self.copy_junk_list_to_clipboard
        ).pack(side=tk.LEFT)

        self.btn_clean_junk = tk.Button(
            actions,
            text="🧹 Limpar Marcados",
            bg="#a6e3a1",
            fg="#11111b",
            font=("Sans", 10, "bold"),
            relief=tk.FLAT,
            padx=14,
            pady=5,
            command=self.clean_selected_junk
        )
        self.btn_clean_junk.pack(side=tk.RIGHT)

        search_bar = ttk.Frame(tab, padding=(20, 4, 20, 6))
        search_bar.pack(fill=tk.X)

        tk.Label(search_bar, text="Buscar na lista encontrada:", bg="#1e1e2e", fg="#cdd6f4", font=("Sans", 10)).pack(side=tk.LEFT)
        self.junk_search_var = tk.StringVar()
        self.junk_search_var.trace_add("write", lambda *_: self._render_junk_list())
        junk_search_entry = tk.Entry(
            search_bar, textvariable=self.junk_search_var, bg="#313244", fg="#ffffff",
            insertbackground="white", relief=tk.FLAT, width=36
        )
        junk_search_entry.pack(side=tk.LEFT, padx=(8, 10), ipady=4)

        tk.Button(
            search_bar,
            text="Limpar Busca",
            bg="#45475a",
            fg="#ffffff",
            relief=tk.FLAT,
            padx=8,
            pady=3,
            command=lambda: self.junk_search_var.set("")
        ).pack(side=tk.LEFT)

        self.total_junk_lbl = tk.Label(
            tab,
            text="Espaço total recuperável identificado: 0 B",
            bg="#1e1e2e",
            fg="#f9e2af",
            font=("Sans", 11, "bold"),
            padx=20,
            pady=4
        )
        self.total_junk_lbl.pack(anchor="w")

        tree_frame = ttk.Frame(tab, padding=(20, 4, 20, 15))
        tree_frame.pack(fill=tk.BOTH, expand=True)

        columns = ("checked", "category", "size", "detail")
        self.junk_tree = ttk.Treeview(tree_frame, columns=columns, show="headings", selectmode="extended")
        self.junk_tree.heading("checked", text="Marcado")
        self.junk_tree.heading("category", text="Categoria / Resíduo")
        self.junk_tree.heading("size", text="Tamanho / Qtd")
        self.junk_tree.heading("detail", text="Caminho / Detalhes")

        self.junk_tree.column("checked", width=95, anchor="center")
        self.junk_tree.column("category", width=340)
        self.junk_tree.column("size", width=130, anchor="e")
        self.junk_tree.column("detail", width=550)

        self.junk_tree.bind("<Double-1>", lambda e: self.toggle_selected_junk_rows())
        self.junk_tree.bind("<space>", lambda e: self.toggle_selected_junk_rows())

        scrollbar = ttk.Scrollbar(tree_frame, orient=tk.VERTICAL, command=self.junk_tree.yview)
        self.junk_tree.configure(yscrollcommand=scrollbar.set)

        self.junk_tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

    def scan_junk_async(self):
        if self.is_busy:
            return
        self.start_progress("Analisando arquivos temporários, caches e restos de softwares...", determinate=True, maximum=9)
        threading.Thread(target=self._scan_junk_worker, daemon=True).start()

    def _scan_junk_worker(self):
        home = os.path.expanduser("~")
        found = []

        self.after(0, lambda: self.update_progress(1, 9, "Verificando restos de configurações APT ('rc')..."))
        rc, dpkg_out, _ = run_cmd("dpkg -l | awk '/^rc/ {print $2 \"=\" $3}'", shell=True)
        rc_entries = [
            e for e in (dpkg_out.splitlines() if rc == 0 and dpkg_out else [])
            if e.split("=", 1)[0] not in CRITICAL_PACKAGES and not e.split("=", 1)[0].startswith("mint-meta-")
        ]
        rc_pkgs = [e.split("=", 1)[0] for e in rc_entries]
        if rc_pkgs:
            found.append({
                "id": "apt_rc",
                "category": "Restos de Softwares Removidos (Configurações APT 'rc')",
                "detail": f"{len(rc_entries)} pacotes: {', '.join(rc_entries)}",
                "size": 0,
                "size_str": f"{len(rc_entries)} itens",
                "action_type": "apt_rc",
                "target": rc_pkgs,
                "default": True
            })

        self.after(0, lambda: self.update_progress(2, 9, "Verificando dependências órfãs..."))
        rc, auto_out, _ = run_cmd(["apt-get", "autoremove", "--dry-run"])
        orphans = [
            line.split()[1] for line in auto_out.splitlines()
            if line.startswith("Remv ") and line.split()[1] not in CRITICAL_PACKAGES
        ]
        if orphans:
            found.append({
                "id": "apt_orphans",
                "category": "Dependências Órfãs (Sobras de bibliotecas sem uso)",
                "detail": f"{len(orphans)} pacotes: {', '.join(orphans)}",
                "size": 0,
                "size_str": f"{len(orphans)} pacotes",
                "action_type": "apt_orphans",
                "target": orphans,
                "default": True
            })

        self.after(0, lambda: self.update_progress(3, 9, "Calculando cache de instaladores APT..."))
        apt_cache_dir = "/var/cache/apt/archives"
        apt_cache_size = get_dir_size(apt_cache_dir)
        if apt_cache_size > 1024 * 1024:
            found.append({
                "id": "apt_cache",
                "category": "Cache de Instaladores APT (.deb antigos)",
                "detail": apt_cache_dir,
                "size": apt_cache_size,
                "size_str": format_size(apt_cache_size),
                "action_type": "apt_clean",
                "target": apt_cache_dir,
                "default": True
            })

        self.after(0, lambda: self.update_progress(4, 9, "Calculando tamanho da Lixeira..."))
        trash_dir = os.path.join(home, ".local/share/Trash")
        trash_size = get_dir_size(trash_dir)
        if trash_size > 0:
            found.append({
                "id": "user_trash",
                "category": "Lixeira do Usuário",
                "detail": trash_dir,
                "size": trash_size,
                "size_str": format_size(trash_size),
                "action_type": "clear_dir",
                "target": [os.path.join(trash_dir, "files"), os.path.join(trash_dir, "info")],
                "default": True
            })

        self.after(0, lambda: self.update_progress(5, 9, "Verificando miniaturas (thumbnails)..."))
        thumb_dir = os.path.join(home, ".cache/thumbnails")
        thumb_size = get_dir_size(thumb_dir)
        if thumb_size > 0:
            found.append({
                "id": "thumbnails",
                "category": "Cache de Miniaturas (Imagens e Vídeos)",
                "detail": thumb_dir,
                "size": thumb_size,
                "size_str": format_size(thumb_size),
                "action_type": "clear_dir",
                "target": [thumb_dir],
                "default": True
            })

        self.after(0, lambda: self.update_progress(6, 9, "Analisando caches de aplicativos em ~/.cache..."))
        user_cache = os.path.join(home, ".cache")
        if os.path.isdir(user_cache):
            for entry in sorted(os.listdir(user_cache)):
                full_p = os.path.join(user_cache, entry)
                if entry == "thumbnails" or entry in PROTECTED_USER_DIRS:
                    continue
                sz = get_dir_size(full_p)
                if sz >= 5 * 1024 * 1024:
                    found.append({
                        "id": f"cache_{entry}",
                        "category": f"Cache de Aplicativo: {entry}",
                        "detail": full_p,
                        "size": sz,
                        "size_str": format_size(sz),
                        "action_type": "clear_dir",
                        "target": [full_p],
                        "default": False
                    })

        self.after(0, lambda: self.update_progress(7, 9, "Buscando pastas residuais de programas antigos..."))
        installed_names = {a["name"].lower() for a in self.apps_data}
        rc, all_dpkg, _ = run_cmd(["dpkg-query", "-Wf", "${Package}\n"])
        if rc == 0:
            installed_names.update(p.lower() for p in all_dpkg.splitlines())

        for base_dir, label in [(os.path.join(home, ".config"), "~/.config"), (os.path.join(home, ".local/share"), "~/.local/share")]:
            if not os.path.isdir(base_dir):
                continue
            for entry in sorted(os.listdir(base_dir)):
                if entry in PROTECTED_USER_DIRS or entry.startswith("."):
                    continue
                norm = re.sub(r"[-_]", "", entry.lower())
                if len(norm) < 4:
                    continue
                matched = any(norm in pkg.replace("-", "") or pkg.replace("-", "") in norm for pkg in installed_names)
                if not matched:
                    full_p = os.path.join(base_dir, entry)
                    sz = get_dir_size(full_p)
                    found.append({
                        "id": f"residual_{label}_{entry}",
                        "category": f"Possível Sobra de Software ({label}/{entry})",
                        "detail": full_p,
                        "size": sz,
                        "size_str": format_size(sz),
                        "action_type": "remove_path",
                        "target": full_p,
                        "default": False
                    })

        self.after(0, lambda: self.update_progress(8, 9, "Verificando runtimes Flatpak sem uso..."))
        rc, fp_unused, _ = run_cmd(["flatpak", "uninstall", "--unused", "--assumeyes", "--dry-run"])
        if rc == 0 and fp_unused and "Nothing unused" not in fp_unused:
            found.append({
                "id": "flatpak_unused",
                "category": "Runtimes Flatpak sem uso (Sobras de apps Flatpak)",
                "detail": "Bibliotecas Flatpak antigas não usadas por nenhum aplicativo instalado.",
                "size": 0,
                "size_str": "Runtimes",
                "action_type": "flatpak_unused",
                "target": None,
                "default": True
            })

        self.after(0, lambda: self.update_progress(9, 9, "Verificando logs antigos do systemd journal..."))
        rc, j_out, _ = run_cmd(["journalctl", "--disk-usage"])
        if rc == 0 and j_out:
            found.append({
                "id": "journal_logs",
                "category": "Logs Antigos do Sistema (Systemd Journal - manter 7 dias)",
                "detail": j_out,
                "size": 0,
                "size_str": "Logs",
                "action_type": "journal_vacuum",
                "target": None,
                "default": False
            })

        self.junk_items = found
        self.after(0, self._render_junk_list)
        self.after(0, lambda: self.stop_progress(
            "Lista pronta. Duplo clique ou Espaço marca/desmarca linhas; clique em 'Limpar Marcados' para limpar."
        ))

    def _get_filtered_junk_items(self):
        q = self.junk_search_var.get().lower().strip() if hasattr(self, "junk_search_var") else ""
        if not q:
            return list(self.junk_items)
        return [
            item for item in self.junk_items
            if q in item["category"].lower() or q in item["detail"].lower() or q in item["size_str"].lower()
        ]

    def _render_junk_list(self):
        if not hasattr(self, "junk_tree") or not self.junk_tree.winfo_exists():
            return

        for row in self.junk_tree.get_children():
            self.junk_tree.delete(row)

        filtered = self._get_filtered_junk_items()
        self.filtered_junk_items = filtered

        total_bytes = sum(item["size"] for item in filtered)
        self.total_junk_lbl.configure(
            text=f"Espaço mensurável nos itens exibidos: {format_size(total_bytes)}  ({len(filtered)} de {len(self.junk_items)} itens)"
        )

        for item in filtered:
            if item["id"] not in self.junk_vars:
                self.junk_vars[item["id"]] = bool(item["default"])
            mark = "☑️ Sim" if self.junk_vars[item["id"]] else "⬜ Não"
            self.junk_tree.insert(
                "",
                tk.END,
                iid=item["id"],
                values=(mark, item["category"], item["size_str"], item["detail"])
            )

    def toggle_selected_junk_rows(self):
        selected = self.junk_tree.selection()
        if not selected:
            return
        for item_id in selected:
            current = self.junk_vars.get(item_id, False)
            new_val = not current
            self.junk_vars[item_id] = new_val
            if self.junk_tree.exists(item_id):
                vals = list(self.junk_tree.item(item_id, "values"))
                vals[0] = "☑️ Sim" if new_val else "⬜ Não"
                self.junk_tree.item(item_id, values=vals)

    def toggle_filtered_junk(self, state):
        for item in self.filtered_junk_items:
            item_id = item["id"]
            self.junk_vars[item_id] = bool(state)
            if self.junk_tree.exists(item_id):
                vals = list(self.junk_tree.item(item_id, "values"))
                vals[0] = "☑️ Sim" if state else "⬜ Não"
                self.junk_tree.item(item_id, values=vals)

    def copy_junk_list_to_clipboard(self):
        items_to_copy = self._get_filtered_junk_items()
        if not items_to_copy:
            messagebox.showinfo("Aviso", "Não há itens na lista para copiar.")
            return

        lines = ["=== LISTA DE LIMPEZA E RESÍDUOS (LINUX MINT) ==="]
        for idx, item in enumerate(items_to_copy, start=1):
            checked = "[X]" if self.junk_vars.get(item["id"], False) else "[ ]"
            lines.append(f"{idx}. {checked} {item['category']} ({item['size_str']})")
            lines.append(f"    Detalhe: {item['detail']}")

        text_blob = "\n".join(lines)
        self.clipboard_clear()
        self.clipboard_append(text_blob)
        self.update()
        self.status_var.set(f"{len(items_to_copy)} item(ns) copiado(s) para a área de transferência.")
        messagebox.showinfo("Copiado", "A lista foi copiada como texto para a área de transferência. Agora você pode colá-la aqui!")

    def clean_selected_junk(self):
        if self.is_busy:
            return
        selected_items = [item for item in self.junk_items if self.junk_vars.get(item["id"], False)]
        if not selected_items:
            messagebox.showinfo("Aviso", "Nenhum item marcado para limpeza.")
            return

        confirm = messagebox.askyesno(
            "Confirmar Limpeza Segura",
            f"Você marcou {len(selected_items)} categoria(s) para limpeza.\n\n"
            "Nenhum arquivo crítico do sistema ou programa protegido será apagado.\n"
            "Deseja prosseguir?"
        )
        if not confirm:
            return

        total_steps = len(selected_items) + 1
        self.start_progress("Iniciando limpeza selecionada...", determinate=True, maximum=total_steps)
        threading.Thread(target=self._execute_cleanup_worker, args=(selected_items,), daemon=True).start()

    def _execute_cleanup_worker(self, selected_items):
        root_cmds = []
        total_steps = len(selected_items) + 1

        for idx, item in enumerate(selected_items, start=1):
            atype = item["action_type"]
            target = item["target"]
            cat_label = item["category"]
            self.after(0, lambda i=idx, c=cat_label: self.update_progress(i, total_steps, f"Limpando: {c}..."))

            if atype == "clear_dir":
                for d in target:
                    if not is_safe_user_path(d):
                        continue
                    if os.path.isdir(d):
                        for child in os.listdir(d):
                            cp = os.path.join(d, child)
                            if not is_safe_user_path(cp):
                                continue
                            try:
                                if os.path.isdir(cp) and not os.path.islink(cp):
                                    shutil.rmtree(cp, ignore_errors=True)
                                else:
                                    os.remove(cp)
                            except OSError:
                                pass

            elif atype == "remove_path":
                if not target or not is_safe_user_path(target):
                    continue
                base_name = os.path.basename(target)
                if base_name in PROTECTED_USER_DIRS:
                    continue
                try:
                    if os.path.isdir(target) and not os.path.islink(target):
                        shutil.rmtree(target, ignore_errors=True)
                    elif os.path.exists(target):
                        os.remove(target)
                except OSError:
                    pass

            elif atype == "flatpak_unused":
                run_cmd(["flatpak", "uninstall", "--unused", "-y"])

            elif atype == "apt_rc":
                safe_rc = [p for p in (target or []) if p not in CRITICAL_PACKAGES and not p.startswith("mint-meta-")]
                if safe_rc:
                    root_cmds.append(f"dpkg --purge {' '.join(safe_rc)}")

            elif atype == "apt_orphans":
                root_cmds.append("apt-get autoremove --purge -y")

            elif atype == "apt_clean":
                root_cmds.append("apt-get clean")

            elif atype == "journal_vacuum":
                root_cmds.append("journalctl --vacuum-time=7d")

        if root_cmds:
            self.after(0, lambda: self.update_progress(total_steps, total_steps, "Executando limpeza administrativa (pkexec)..."))
            combined = " && ".join(root_cmds)
            run_cmd(["pkexec", "bash", "-c", combined])
        else:
            self.after(0, lambda: self.update_progress(total_steps, total_steps, "Finalizando limpeza..."))

        self.after(0, lambda: self.stop_progress("Limpeza concluída!"))
        self.after(0, lambda: messagebox.showinfo("Limpeza Concluída", "Os itens marcados foram limpos com segurança!"))
        self.after(0, self.scan_junk_async)

    # ==========================================================
    # ABA 3: REPARO & ATUALIZADORES (QUANDO DÁ ERRO)
    # ==========================================================
    def _build_repair_tab(self):
        tab = self.tabs["repair"]
        header = ttk.Frame(tab, padding=(20, 15, 20, 8))
        header.pack(fill=tk.X)

        ttk.Label(header, text="Reparo de Erros e Travas nos Atualizadores", style="Header.TLabel").pack(anchor="w")
        ttk.Label(
            header,
            text="Limpa travas órfãs, conclui pacotes pendentes e corrige listas/dependências sem mexer no dpkg/status nem apagar chaves.",
            style="SubHeader.TLabel"
        ).pack(anchor="w")

        actions = ttk.Frame(tab, padding=(20, 5, 20, 8))
        actions.pack(fill=tk.X)

        self.btn_scan_repair = tk.Button(
            actions,
            text="🩺 Diagnosticar Erros",
            bg="#89b4fa",
            fg="#11111b",
            font=("Sans", 10, "bold"),
            relief=tk.FLAT,
            padx=12,
            pady=5,
            command=self.scan_repair_async
        )
        self.btn_scan_repair.pack(side=tk.LEFT, padx=(0, 8))

        self.btn_inspect_repos = tk.Button(
            actions,
            text="📋 Ver Pacotes Retidos / Repositórios",
            bg="#cba6f7",
            fg="#11111b",
            font=("Sans", 10, "bold"),
            relief=tk.FLAT,
            padx=12,
            pady=5,
            command=self.inspect_held_and_repos_async
        )
        self.btn_inspect_repos.pack(side=tk.LEFT, padx=(0, 8))

        tk.Button(
            actions,
            text="☑️ Marcar/Desmarcar",
            bg="#45475a",
            fg="#ffffff",
            relief=tk.FLAT,
            padx=10,
            pady=5,
            command=self.toggle_selected_repair_rows
        ).pack(side=tk.LEFT, padx=(0, 8))

        self.btn_run_repair = tk.Button(
            actions,
            text="🛠️ Executar Correções Marcadas",
            bg="#a6e3a1",
            fg="#11111b",
            font=("Sans", 10, "bold"),
            relief=tk.FLAT,
            padx=14,
            pady=5,
            command=self.run_selected_repairs
        )
        self.btn_run_repair.pack(side=tk.RIGHT)

        tree_frame = ttk.Frame(tab, padding=(20, 4, 20, 15))
        tree_frame.pack(fill=tk.BOTH, expand=True)

        columns = ("checked", "problem", "status", "detail")
        self.repair_tree = ttk.Treeview(tree_frame, columns=columns, show="headings", selectmode="extended")
        self.repair_tree.heading("checked", text="Marcado")
        self.repair_tree.heading("problem", text="Etapa / Diagnóstico")
        self.repair_tree.heading("status", text="Situação")
        self.repair_tree.heading("detail", text="Detalhes Técnicos")

        self.repair_tree.column("checked", width=95, anchor="center")
        self.repair_tree.column("problem", width=320)
        self.repair_tree.column("status", width=165, anchor="center")
        self.repair_tree.column("detail", width=560)

        self.repair_tree.bind("<Double-1>", lambda e: self.toggle_selected_repair_rows())
        self.repair_tree.bind("<space>", lambda e: self.toggle_selected_repair_rows())

        scrollbar = ttk.Scrollbar(tree_frame, orient=tk.VERTICAL, command=self.repair_tree.yview)
        self.repair_tree.configure(yscrollcommand=scrollbar.set)

        self.repair_tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

    def inspect_held_and_repos_async(self):
        if self.is_busy:
            return
        self.start_progress("Consultando pacotes retidos e arquivos de repositórios APT...", determinate=False)
        threading.Thread(target=self._inspect_held_and_repos_worker, daemon=True).start()

    def _collect_apt_source_files(self):
        entries = []
        source_files = []
        if os.path.isfile("/etc/apt/sources.list"):
            source_files.append("/etc/apt/sources.list")
        for pat in ("/etc/apt/sources.list.d/*.list", "/etc/apt/sources.list.d/*.sources"):
            source_files.extend(sorted(glob.glob(pat)))

        for fp in source_files:
            try:
                with open(fp, "r", encoding="utf-8", errors="ignore") as f:
                    for idx, raw in enumerate(f, start=1):
                        line = raw.strip()
                        if not line or line.startswith("#"):
                            continue
                        if line.startswith(("deb ", "deb-src ")):
                            entries.append(f"[{fp}:{idx}] {line}")
                        elif line.startswith("URIs:"):
                            entries.append(f"[{fp}:{idx}] {line}")
            except OSError:
                entries.append(f"[{fp}] (não foi possível ler)")
        return entries

    def _inspect_held_and_repos_worker(self):
        _, upg_out, _ = run_cmd(["apt-get", "-s", "upgrade"])
        held_lines = []
        capturing_held = False
        for ln in upg_out.splitlines():
            s = ln.strip()
            if "kept back" in s.lower() or "retidos" in s.lower() or "não atualizados" in s.lower():
                capturing_held = True
                held_lines.append(s)
                continue
            if capturing_held:
                if s and not s.startswith(("0 ", "Inst ", "Conf ", "Remv ")):
                    held_lines.append("  " + s)
                else:
                    capturing_held = False

        _, list_out, _ = run_cmd(["apt", "list", "--upgradable"])
        upgradable_items = [ln.strip() for ln in list_out.splitlines() if ln.strip() and not ln.startswith("Listing...")]

        source_entries = self._collect_apt_source_files()

        parts = ["=== PACOTES RETIDOS (KEPT BACK / NÃO ATUALIZADOS) ==="]
        if held_lines:
            parts.extend(held_lines)
        else:
            parts.append("Nenhum bloco de pacotes retidos detectado na simulação do upgrade.")

        parts.append("\n=== PACOTES LISTADOS EM 'apt list --upgradable' ===")
        if upgradable_items:
            parts.extend(upgradable_items[:40])
            if len(upgradable_items) > 40:
                parts.append(f"... e mais {len(upgradable_items) - 40} pacote(s).")
        else:
            parts.append("Nenhum pacote atualizável listado no momento.")

        parts.append("\n=== ARQUIVOS DE REPOSITÓRIO (/etc/apt) ===")
        if source_entries:
            parts.extend(source_entries)
        else:
            parts.append("Nenhuma entrada ativa encontrada em /etc/apt.")

        report = "\n".join(parts)
        self.after(0, lambda: self.stop_progress("Diagnóstico de pacotes retidos e repositórios concluído."))
        self.after(0, lambda r=report: self._show_log_dialog(
            "Pacotes Retidos e Arquivos de Repositório (Somente Leitura)",
            "Consulta apenas informativa: nenhum arquivo de repositório ou chave foi alterado.",
            r,
            is_error=False
        ))

    def scan_repair_async(self):
        if self.is_busy:
            return
        self.start_progress("Verificando travas, pacotes quebrados e listas dos atualizadores...", determinate=True, maximum=4)
        threading.Thread(target=self._scan_repair_worker, daemon=True).start()

    def _scan_repair_worker(self):
        items = []
        busy_pm = is_package_manager_running()

        self.after(0, lambda: self.update_progress(1, 4, "Verificando arquivos de bloqueio (lock) do APT/DPKG..."))
        existing_locks = [p for p in UPDATER_LOCK_PATHS if os.path.exists(p)]
        if existing_locks and not busy_pm:
            items.append({
                "id": "clear_locks",
                "problem": "Remover arquivos de trava (lock) do APT/DPKG",
                "status": "⚠️ Trava detectada",
                "detail": f"Encontrados: {', '.join(existing_locks)} (nenhum atualizador ativo agora)",
                "action": "clear_locks",
                "target": existing_locks,
                "default": True
            })
        else:
            items.append({
                "id": "clear_locks",
                "problem": "Limpar travas (lock) órfãs se houver erro de bloqueio",
                "status": "⏳ Atualizador ativo" if busy_pm else "✅ Sem trava pendente",
                "detail": "Você poderá escolher quais processos encerrar ao executar." if busy_pm else "Nenhum arquivo lock bloqueando o sistema.",
                "action": "clear_locks",
                "target": existing_locks,
                "default": False
            })

        self.after(0, lambda: self.update_progress(2, 4, "Verificando pacotes interrompidos ou com erro no dpkg..."))
        rc, broken_out, _ = run_cmd("dpkg -l | awk '/^(iF|iU|hF|rF|wF)/ {print $1 \" \" $2}'", shell=True)
        broken_list = broken_out.splitlines() if rc == 0 and broken_out else []
        items.append({
            "id": "dpkg_configure",
            "problem": "Finalizar configurações/remoções interrompidas (dpkg --configure -a)",
            "status": f"⚠️ {len(broken_list)} pendente(s)" if broken_list else "✅ Preventivo",
            "detail": ", ".join(broken_list) if broken_list else "Conclui instalações ou remoções que travaram no meio.",
            "action": "dpkg_configure",
            "target": None,
            "default": bool(broken_list)
        })

        self.after(0, lambda: self.update_progress(3, 4, "Simulando correção de dependências quebradas..."))
        _, fix_out, _ = run_cmd(["apt-get", "install", "-f", "--dry-run"])
        needs_fix = "0 upgraded, 0 newly installed, 0 to remove" not in fix_out
        items.append({
            "id": "apt_fix_broken",
            "problem": "Corrigir dependências quebradas (apt-get install -f)",
            "status": "⚠️ Ajuste necessário" if needs_fix else "✅ Íntegro",
            "detail": "Repara pacotes com dependências faltando ou conflitos após erro de atualização.",
            "action": "apt_fix_broken",
            "target": None,
            "default": needs_fix
        })

        self.after(0, lambda: self.update_progress(4, 4, "Preparando limpeza e atualização das listas de pacotes..."))
        items.append({
            "id": "apt_refresh_lists",
            "problem": "Limpar listas antigas e atualizar repositórios (apt-get clean && apt-get update)",
            "status": "🔄 Disponível",
            "detail": "Atualiza índices sem alterar /etc/apt/sources.list.d nem chaves GPG.",
            "action": "apt_refresh_lists",
            "target": None,
            "default": True
        })

        self.repair_items = items
        self.after(0, self._render_repair_list)
        self.after(0, lambda: self.stop_progress("Diagnóstico dos atualizadores concluído."))

    def _render_repair_list(self):
        if not hasattr(self, "repair_tree") or not self.repair_tree.winfo_exists():
            return
        for row in self.repair_tree.get_children():
            self.repair_tree.delete(row)

        for item in self.repair_items:
            if item["id"] not in self.repair_vars:
                self.repair_vars[item["id"]] = bool(item["default"])
            mark = "☑️ Sim" if self.repair_vars[item["id"]] else "⬜ Não"
            self.repair_tree.insert(
                "",
                tk.END,
                iid=item["id"],
                values=(mark, item["problem"], item["status"], item["detail"])
            )

    def toggle_selected_repair_rows(self):
        selected = self.repair_tree.selection()
        for item_id in selected:
            new_val = not self.repair_vars.get(item_id, False)
            self.repair_vars[item_id] = new_val
            if self.repair_tree.exists(item_id):
                vals = list(self.repair_tree.item(item_id, "values"))
                vals[0] = "☑️ Sim" if new_val else "⬜ Não"
                self.repair_tree.item(item_id, values=vals)

    def _prompt_close_package_managers(self, procs):
        chosen_pids = []
        win = tk.Toplevel(self)
        win.title("Processos de Atualização / Pacotes em Uso")
        win.geometry("760x360")
        win.configure(bg="#1e1e2e")
        win.transient(self)
        win.grab_set()

        tk.Label(
            win,
            text="Foram encontrados processos de pacotes/atualização em execução:",
            bg="#1e1e2e",
            fg="#cdd6f4",
            font=("Sans", 11, "bold"),
            padx=16,
            pady=12
        ).pack(anchor="w")

        tk.Label(
            win,
            text="Marque apenas os processos que deseja encerrar antes de executar o reparo:",
            bg="#1e1e2e",
            fg="#a6adc8",
            font=("Sans", 9),
            padx=16
        ).pack(anchor="w")

        list_frame = tk.Frame(win, bg="#1e1e2e", padx=16, pady=10)
        list_frame.pack(fill=tk.BOTH, expand=True)

        proc_vars = []
        for p in procs:
            var = tk.BooleanVar(value=True)
            proc_vars.append((p["pid"], p["cmd"], var))
            chk = tk.Checkbutton(
                list_frame,
                text=f"PID {p['pid']}  —  {p['cmd']}",
                variable=var,
                bg="#313244",
                fg="#ffffff",
                selectcolor="#181825",
                activebackground="#45475a",
                activeforeground="#ffffff",
                font=("Monospace", 9),
                anchor="w",
                padx=10,
                pady=6
            )
            chk.pack(fill=tk.X, pady=3)

        btn_bar = tk.Frame(win, bg="#181825", padx=16, pady=10)
        btn_bar.pack(side=tk.BOTTOM, fill=tk.X)

        proceed_flag = {"ok": False}

        def on_close_selected():
            nonlocal chosen_pids
            chosen_pids = [pid for pid, _, v in proc_vars if v.get()]
            proceed_flag["ok"] = True
            win.destroy()

        def on_cancel():
            proceed_flag["ok"] = False
            win.destroy()

        tk.Button(
            btn_bar,
            text="Cancelar",
            bg="#45475a",
            fg="#ffffff",
            relief=tk.FLAT,
            padx=12,
            pady=6,
            command=on_cancel
        ).pack(side=tk.RIGHT, padx=(8, 0))

        tk.Button(
            btn_bar,
            text="🛑 Encerrar Marcados e Continuar",
            bg="#f38ba8",
            fg="#11111b",
            font=("Sans", 10, "bold"),
            relief=tk.FLAT,
            padx=14,
            pady=6,
            command=on_close_selected
        ).pack(side=tk.RIGHT)

        self.wait_window(win)
        return proceed_flag["ok"], chosen_pids

    def _kill_selected_pids_worker(self, pids, selected_repairs):
        if pids:
            pid_str = " ".join(str(int(p)) for p in pids)
            self.after(0, lambda: self.update_progress(1, max(2, len(selected_repairs) + 1), "Encerrando processos selecionados..."))
            cmd = f"kill -TERM {pid_str} 2>/dev/null || true; sleep 1; kill -KILL {pid_str} 2>/dev/null || true"
            run_cmd(["pkexec", "bash", "-c", cmd])

        self.after(0, lambda: self._run_repairs_worker(selected_repairs))

    def run_selected_repairs(self):
        if self.is_busy:
            return
        selected = [item for item in self.repair_items if self.repair_vars.get(item["id"], False)]
        if not selected:
            messagebox.showinfo("Aviso", "Marque ao menos uma etapa de reparo para executar.")
            return

        active_procs = get_active_package_managers()
        pids_to_kill = []
        if active_procs:
            ok, pids_to_kill = self._prompt_close_package_managers(active_procs)
            if not ok:
                return
        else:
            confirm = messagebox.askyesno(
                "Confirmar Reparo dos Atualizadores",
                f"Executar {len(selected)} ação(ões) de reparo/limpeza do sistema de atualização?\n\n"
                "Será solicitada permissão administrativa (pkexec)."
            )
            if not confirm:
                return

        self.start_progress(
            "Executando reparo dos atualizadores...",
            determinate=True,
            maximum=max(2, len(selected) + (1 if pids_to_kill else 0))
        )
        threading.Thread(
            target=self._kill_selected_pids_worker,
            args=(pids_to_kill, selected),
            daemon=True
        ).start()

    def _show_log_dialog(self, title, header_text, log_text, is_error=False):
        win = tk.Toplevel(self)
        win.title(title)
        win.geometry("820x480")
        win.minsize(640, 340)
        win.configure(bg="#1e1e2e")
        win.transient(self)
        win.grab_set()

        fg_title = "#f38ba8" if is_error else "#a6e3a1"
        tk.Label(
            win,
            text=header_text,
            bg="#1e1e2e",
            fg=fg_title,
            font=("Sans", 11, "bold"),
            wraplength=780,
            justify=tk.LEFT,
            padx=16,
            pady=12
        ).pack(anchor="w")

        txt_frame = tk.Frame(win, bg="#1e1e2e", padx=16, pady=4)
        txt_frame.pack(fill=tk.BOTH, expand=True)

        txt = tk.Text(
            txt_frame,
            bg="#181825",
            fg="#cdd6f4",
            font=("Monospace", 9),
            wrap=tk.WORD,
            relief=tk.FLAT,
            padx=10,
            pady=10
        )
        sb = tk.Scrollbar(txt_frame, orient=tk.VERTICAL, command=txt.yview)
        txt.configure(yscrollcommand=sb.set)
        txt.insert("1.0", log_text)
        txt.configure(state=tk.DISABLED)

        txt.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        sb.pack(side=tk.RIGHT, fill=tk.Y)

        bar = tk.Frame(win, bg="#181825", padx=16, pady=10)
        bar.pack(side=tk.BOTTOM, fill=tk.X)

        def copy_log():
            self.clipboard_clear()
            self.clipboard_append(log_text)
            self.update()

        tk.Button(
            bar,
            text="📋 Copiar Log",
            bg="#89b4fa",
            fg="#11111b",
            font=("Sans", 9, "bold"),
            relief=tk.FLAT,
            padx=12,
            pady=6,
            command=copy_log
        ).pack(side=tk.LEFT)

        tk.Button(
            bar,
            text="Fechar",
            bg="#45475a",
            fg="#ffffff",
            relief=tk.FLAT,
            padx=14,
            pady=6,
            command=win.destroy
        ).pack(side=tk.RIGHT)

        self.wait_window(win)

    def _run_repairs_worker(self, selected):
        cmds = []
        for item in selected:
            act = item["action"]
            if act == "clear_locks":
                locks = [p for p in UPDATER_LOCK_PATHS if p in (item.get("target") or UPDATER_LOCK_PATHS)]
                if locks:
                    joined = " ".join(f'"{p}"' for p in locks)
                    cmds.append(f"rm -f {joined}")
            elif act == "dpkg_configure":
                cmds.append("dpkg --configure -a")
            elif act == "apt_fix_broken":
                cmds.append("apt-get install -f -y")
            elif act == "apt_refresh_lists":
                cmds.append("rm -rf /var/lib/apt/lists/partial/* && apt-get clean && apt-get update")

        if not cmds:
            self.after(0, lambda: self.stop_progress("Nenhuma ação administrativa necessária."))
            return

        self.after(0, lambda: self.update_progress(1, len(cmds), "Aplicando correções no sistema (pkexec)..."))
        full_cmd = " && ".join(cmds)
        rc, out, err = run_cmd(["pkexec", "bash", "-c", full_cmd])

        all_lines = (out + "\n" + err).splitlines()
        important = [
            ln.strip() for ln in all_lines
            if re.match(r"^(E:|W:|Err:|N:|dpkg:\s*(erro|aviso|warning))", ln.strip(), re.IGNORECASE)
            or "não atualizados" in ln.lower()
            or "kept back" in ln.lower()
            or "não puderam ser verificadas" in ln.lower()
            or "não está assinado" in ln.lower()
        ]
        hit_count = sum(1 for ln in all_lines if ln.strip().startswith(("Atingido:", "Obter:")))

        summary_parts = []
        if important:
            summary_parts.append("=== PONTOS DE ATENÇÃO / AVISOS ===")
            summary_parts.extend(important)
        if hit_count:
            summary_parts.append(f"\n=== RESUMO ===\n{hit_count} entradas de repositório consultadas.")
        if out.strip():
            summary_parts.append("\n=== SAÍDA COMPLETA (STDOUT) ===\n" + out.strip())
        if err.strip():
            summary_parts.append("\n=== MENSAGENS DE ERRO / AVISO (STDERR) ===\n" + err.strip())

        report = "\n".join(summary_parts).strip() or "Comandos executados sem mensagens."

        if rc == 0 and not important and not err.strip():
            self.after(0, lambda: self.stop_progress("Reparo concluído com sucesso!"))
            self.after(0, lambda: messagebox.showinfo("Sucesso", "As correções dos atualizadores foram concluídas!"))
        elif rc == 0:
            self.after(0, lambda: self.stop_progress("Reparo concluído com avisos."))
            self.after(0, lambda r=report: self._show_log_dialog(
                "Reparo Concluído com Avisos",
                "Comandos executados. Confira abaixo os pontos de atenção e o log completo:",
                r,
                is_error=False
            ))
        else:
            self.after(0, lambda: self.stop_progress("Reparo finalizado com erros/avisos."))
            self.after(0, lambda r=report: self._show_log_dialog(
                "Aviso de Repositório / Comando",
                "Alguns comandos retornaram erro ou aviso. Nada foi apagado ou alterado automaticamente:",
                r,
                is_error=True
            ))

        self.after(0, self.scan_repair_async)


if __name__ == "__main__":
    app = MintCleanerApp()
    app.mainloop()
