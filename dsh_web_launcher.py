#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
DSH Web 配置启动器（增强版）
============================
面向普通用户：
  * 用图形界面选择“预设配置”，一键启动独立的 dsh web 会话；
  * 在 GUI 里勾选启用/关闭插件与功能，所改即所得地保存为长期配置；
  * 查看插件描述并一键打开发布页；
  * 自定义新配置长期存储，并注册为可复用的预设。

原理：所有开关都通过 `- id: <插件id>\n  disabled: true/false` 的 patch 条目
覆盖实现，由 `--patch` 传给 dsh，绝不修改 profile 原始配置。

依赖：Python 3 + tkinter（Windows 官方 Python 自带），零第三方库。
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tkinter as tk
from dataclasses import dataclass, field
from datetime import datetime
from tkinter import filedialog, messagebox, ttk
from typing import Any, Dict, List, Optional, Tuple

APP_TITLE = "DSH Web 配置启动器"
HERE = os.path.dirname(os.path.abspath(__file__))
PRESETS_FILE = os.path.join(HERE, "presets.json")
PLUGIN_META_FILE = os.path.join(HERE, "plugin-meta.json")
DSH_HOME = os.environ.get("DSH_HOME", os.path.join(os.path.expanduser("~"), ".dsh"))
PATCH_DIR = os.path.join(HERE, "configs")  # 用户自定义 patch 长期存放目录


# ----------------------------- 数据模型 -----------------------------
@dataclass
class Preset:
    name: str
    description: str = ""
    profile: str = "web"
    patches: List[str] = field(default_factory=list)
    # 多实例支持：端口（""/"auto"/数字）与是否自动打开浏览器。
    # port="" 用 dsh 默认端口；"auto" 让 OS 分配空闲端口；数字为固定端口。
    port: str = ""
    no_open: bool = False


@dataclass
class ProfileInfo:
    name: str
    bundles: List[str] = field(default_factory=list)


@dataclass
class PluginInfo:
    pid: str                       # cordis 插件 id
    package: str = ""              # npm 包名
    description: str = ""          # 插件描述
    homepage: str = ""             # 发布页 / README
    enabled: bool = True           # 当前预设下是否启用
    source: str = ""               # 来源：bundle / 用户 patch / 自定义


# ----------------------------- 通用工具 -----------------------------
def patch_ref_display(raw: str) -> str:
    base = os.path.basename(raw.rstrip("/\\"))
    return base if base else raw


def resolve_patch(value: str) -> Optional[str]:
    value = os.path.expandvars(os.path.expanduser(value))
    candidates: List[str] = []
    if os.path.isabs(value):
        candidates.append(value)
    else:
        candidates.append(os.path.join(HERE, value))
        candidates.append(os.path.join(os.path.expanduser("~"), value))
        candidates.append(os.path.join(DSH_HOME, value))
    for path in candidates:
        if os.path.isfile(path):
            return os.path.abspath(path)
    return None


def build_command(profile: str, patches: List[str], port: str = "", no_open: bool = False) -> List[str]:
    """生成 dsh 启动命令。

    注意：launcher 只解析自己的 flag，遇到第一个不认识的 token 就把后面全部
    原样交给 profile；因此 --port / --no-open 这类 web app 参数必须放在所有
    --patch 之后，才会被当作应用参数透传。
    """
    cmd = ["dsh", "--profile", profile]
    for raw in patches:
        cmd += ["--patch", resolve_patch(raw) or raw]
    if port and str(port).strip():
        cmd += ["--port", str(port).strip()]
    if no_open:
        cmd += ["--no-open"]
    return cmd


def pick_free_port(preferred: int = 0) -> int:
    """让 OS 分配一个当前空闲的 TCP 端口（返回后短暂释放，供 dsh 绑定）。"""
    import socket
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", preferred))
        s.listen(1)
        return s.getsockname()[1]


def port_in_use(port: int, host: str = "127.0.0.1") -> bool:
    """检测某端口是否已有服务在监听（用于多实例启动前的冲突预检）。"""
    import socket
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.3)
        return s.connect_ex((host, port)) == 0


def find_dsh() -> Optional[str]:
    return shutil.which("dsh")


# ----------------------------- YAML 轻量解析 -----------------------------
# 只解析我们关心的两类顶层条目（- id: ... / - insert: ...），不引入 PyYAML 依赖。
def parse_patch(path: str) -> Tuple[List[Dict[str, Any]], List[str]]:
    """返回 (条目列表, 错误列表)。条目形如 {id, name, disabled, config}。"""
    if not os.path.isfile(path):
        return [], []
    try:
        with open(path, "r", encoding="utf-8-sig") as fh:
            lines = fh.readlines()
    except Exception as exc:  # noqa: BLE001
        return [], [f"读取 {path} 失败: {exc}"]

    entries: List[Dict[str, Any]] = []
    errors: List[str] = []
    current: Optional[Dict[str, Any]] = None
    current_indent = 0
    in_insert = False
    insert_indent = 0

    def strip_comment(line: str) -> str:
        # 简单去掉行尾 # 注释（配置值里很少含 #，够用）
        return re.sub(r"\s+#.*$", "", line.rstrip("\n"))

    for lineno, raw_line in enumerate(lines, 1):
        stripped = strip_comment(raw_line)
        if not stripped.strip():
            continue
        indent = len(stripped) - len(stripped.lstrip(" "))
        text = stripped.strip()

        # 顶层新条目 "- id: xxx" 或 "- insert:"
        m_top = re.match(r"^-\s+(?:id|insert):\s*(.*)$", text)
        if indent == 0 and m_top:
            if current:
                entries.append(current)
            key_val = m_top.group(1).strip()
            if text.startswith("- insert"):
                in_insert = True
                insert_indent = indent
                current = None
                continue
            in_insert = False
            # id 值可能是 None（insert 子项），跳过
            current = {"id": key_val or None, "name": "", "disabled": None, "config": {}, "_line": lineno}
            current_indent = indent
            continue

        # insert 块的子项 "- id: xxx"（缩进 > 顶层）
        if in_insert and indent > insert_indent and re.match(r"^-\s+id:\s*(.+)$", text):
            m = re.match(r"^-\s+id:\s*(.+)$", text)
            if m:
                entries.append({"id": m.group(1).strip().strip("'\""), "name": "",
                                "disabled": None, "config": {}, "_line": lineno})
            continue

        if current is None or indent <= current_indent:
            continue

        # 条目属性只在“比条目缩进正好多 2 空格”这一层解析，
        # 避免把 config 内嵌列表里的 name: / disabled: 误当成条目属性。
        if indent == current_indent + 2:
            m_name = re.match(r"^name:\s*(.+)$", text)
            m_disabled = re.match(r"^disabled:\s*(true|false)$", text, re.I)
            if m_name:
                current["name"] = m_name.group(1).strip().strip("'\"")
            elif m_disabled:
                current["disabled"] = m_disabled.group(1).lower() == "true"
            # config: 及其更深层内容不解析，仅占位

    if current:
        entries.append(current)
    return entries, errors


def write_patch(path: str, entries: List[Dict[str, Any]], comment: str) -> None:
    """把开关配置写成 dsh 可识别的 patch。"""
    os.makedirs(os.path.dirname(path) or HERE, exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(comment)
        fh.write("\n")
        for entry in entries:
            pid = entry.get("id")
            if not pid:
                continue
            fh.write(f"- id: {pid}\n")
            name = entry.get("name", "")
            if name:
                fh.write(f"  name: {json.dumps(name, ensure_ascii=False)}\n")
            disabled = entry.get("disabled")
            if disabled is True:
                fh.write("  disabled: true\n")
            elif disabled is False:
                fh.write("  disabled: false\n")


# ----------------------------- 元数据扫描 -----------------------------
def load_presets() -> List[Preset]:
    data: Optional[dict] = None
    if os.path.isfile(PRESETS_FILE):
        try:
            with open(PRESETS_FILE, "r", encoding="utf-8-sig") as fh:
                data = json.load(fh)
        except Exception as exc:  # noqa: BLE001
            messagebox.showwarning(APP_TITLE, f"预设文件读取失败，使用内置默认：\n{PRESETS_FILE}\n\n{exc}")
            data = None
    if not data or not isinstance(data.get("presets"), list):
        return default_presets()
    result: List[Preset] = []
    for item in data["presets"]:
        if not isinstance(item, dict) or not item.get("name"):
            continue
        result.append(Preset(
            name=str(item["name"]),
            description=str(item.get("description", "")),
            profile=str(item.get("profile", "web")),
            patches=[str(p) for p in item.get("patches", [])],
            port=str(item.get("port", "") or ""),
            no_open=bool(item.get("no_open", False)),
        ))
    return result or default_presets()


def default_presets() -> List[Preset]:
    return [
        Preset("Web 默认配置", "使用 web profile 的原始配置，不叠加任何 patch。", "web", []),
        Preset("救援 profile", "用 rescue profile 启动，适合排错。", "rescue", []),
    ]


def save_presets(presets: List[Preset]) -> None:
    data = {
        "presets": [
            {"name": p.name, "description": p.description, "profile": p.profile,
             "patches": p.patches, "port": p.port, "no_open": p.no_open}
            for p in presets
        ]
    }
    try:
        with open(PRESETS_FILE, "w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False, indent=2)
    except Exception as exc:  # noqa: BLE001
        messagebox.showerror(APP_TITLE, f"保存预设失败：\n{exc}")


def discover_profiles() -> List[ProfileInfo]:
    result: List[ProfileInfo] = []
    root = os.path.join(DSH_HOME, "profiles")
    if not os.path.isdir(root):
        return result
    for name in sorted(os.listdir(root)):
        pkg = os.path.join(root, name, "package.json")
        bundles: List[str] = []
        if os.path.isfile(pkg):
            try:
                with open(pkg, "r", encoding="utf-8-sig") as fh:
                    bundles = list(json.load(fh).get("dsh", {}).get("profile", {}).get("bundles", []))
            except Exception:  # noqa: BLE001
                pass
        result.append(ProfileInfo(name, bundles))
    return result


def _pkg_meta(pkg_json: str) -> Tuple[str, str]:
    """从 package.json 读取 (description, homepage)。"""
    desc = home = ""
    try:
        with open(pkg_json, "r", encoding="utf-8-sig") as fh:
            data = json.load(fh)
        desc = str(data.get("description", "") or "").replace("\n", " ").strip()
        home = str(data.get("homepage", "") or "")
        if not home:
            repo = data.get("repository") or {}
            if isinstance(repo, dict):
                home = str(repo.get("url", "") or "")
            elif isinstance(repo, str):
                home = repo
        if not home and data.get("bugs"):
            bugs = data["bugs"]
            home = str((bugs.get("url") if isinstance(bugs, dict) else bugs) or "")
    except Exception:  # noqa: BLE001
        pass
    # 把 git+https / git:// 规整成 https
    home = re.sub(r"^git\+", "", home)
    home = re.sub(r"^git://", "https://", home)
    home = home.rstrip("/")
    if home.endswith(".git"):
        home = home[:-4]
    return desc, home


def _npm_pkg_dir(name: str) -> Optional[str]:
    """把 npm 包名解析到 profile node_modules 下的目录。"""
    if not name:
        return None
    base = os.path.join(DSH_HOME, "profiles", "web", "node_modules")
    return os.path.join(base, *name.split("/"))


def scan_plugins(profile: ProfileInfo, extra_patches: List[str]) -> List[PluginInfo]:
    """扫描 profile 的 bundle 声明与 patch，形成插件清单 + 当前开关状态。"""
    plugins: Dict[str, PluginInfo] = {}

    # 1) 从 bundle 的 cordis.patch.yml 提取 id + 包元数据
    dsh_root = os.environ.get("DSH_INSTALL_ROOT", "")
    if not dsh_root:
        npm_root = os.environ.get("APPDATA", "")
        candidate = os.path.join(npm_root, "fnm") if npm_root else ""
        # 用 shutil.which 回溯 dsh.cmd 所在 node 安装的 node_modules
        which = find_dsh()
        if which:
            d = os.path.dirname(os.path.realpath(which))
            cand = os.path.join(d, "..", "node_modules")
            if os.path.isdir(cand):
                dsh_root = os.path.abspath(cand)
        if not dsh_root and candidate and os.path.isdir(candidate):
            dsh_root = candidate
    search_roots = [os.path.join(DSH_HOME, "profiles", "web", "node_modules")]
    if dsh_root:
        search_roots.append(dsh_root)

    for bundle in profile.bundles:
        pdir = None
        for root in search_roots:
            cand = os.path.join(root, *bundle.split("/"))
            if os.path.isdir(cand):
                pdir = cand
                break
        if not pdir:
            continue
        desc, home = _pkg_meta(os.path.join(pdir, "package.json"))
        # 不同 bundle 的 patch 文件名不同：cordis.patch.yml / dsh.bundle.patch.yml 等
        ids: List[str] = []
        for patch_name in ("cordis.patch.yml", "dsh.bundle.patch.yml", "dsh.bundle.yml"):
            patch_file = os.path.join(pdir, patch_name)
            if os.path.isfile(patch_file):
                entries, _ = parse_patch(patch_file)
                ids += [e["id"] for e in entries
                        if e.get("id") and re.match(r"^[A-Za-z0-9_-]+$", e["id"])]
        for pid in ids:
            plugins.setdefault(pid, PluginInfo(pid, bundle, desc, home, True, "bundle"))

    # 2) 从 profile 用户 patch 和命令行 patch 读取 disabled 覆盖与额外 id
    patch_files = [
        os.path.join(DSH_HOME, "profiles", profile.name, "cordis.patch.yml"),
        os.path.join(DSH_HOME, "cordis.patch.yml"),
    ]
    patch_files += [p for raw in extra_patches if (p := resolve_patch(raw))]
    for pf in patch_files:
        entries, _ = parse_patch(pf)
        for e in entries:
            pid = e.get("id")
            if not pid or not re.match(r"^[A-Za-z0-9_-]+$", pid):
                continue
            if pid not in plugins:
                pkg = e.get("name", "")
                desc = home = ""
                if pkg:
                    pdir = _npm_pkg_dir(pkg)
                    if pdir:
                        desc, home = _pkg_meta(os.path.join(pdir, "package.json"))
                plugins[pid] = PluginInfo(pid, pkg, desc, home, True, "自定义")
            if e.get("disabled") is not None:
                plugins[pid].enabled = not e["disabled"]
                plugins[pid].source = "自定义" if pf not in patch_files[:2] else "用户 patch"

    return sorted(plugins.values(), key=lambda p: (p.source != "bundle", p.pid))


# ----------------------------- GUI -----------------------------
class LauncherApp(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title(APP_TITLE)
        self.geometry("1100x720")
        self.minsize(900, 600)

        self.presets = load_presets()
        self.profiles = discover_profiles()
        self.profile_overrides: Dict[str, str] = {}
        self.selected_index = tk.IntVar(value=0)
        self.launch_after_save = False
        self._real_indices: List[int] = list(range(len(self.presets)))
        self._meta_override = self._load_meta_override()  # pid -> {description, homepage}

        self._build_style()
        self._build_ui()
        self._populate_list()
        if self.preset_listbox.size():
            self.preset_listbox.selection_set(0)
            self._on_select()

    # ---- 主题 / 布局 ----
    def _build_style(self) -> None:
        style = ttk.Style(self)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        style.configure("Title.TLabel", font=("Microsoft YaHei UI", 16, "bold"))
        style.configure("Sub.TLabel", font=("Microsoft YaHei UI", 9), foreground="#666")
        style.configure("Section.TLabel", font=("Microsoft YaHei UI", 10, "bold"))
        style.configure("Accent.TButton", font=("Microsoft YaHei UI", 10, "bold"))

    def _build_ui(self) -> None:
        main = ttk.Frame(self, padding=14)
        main.pack(fill=tk.BOTH, expand=True)

        header = ttk.Frame(main)
        header.pack(fill=tk.X, pady=(0, 10))
        ttk.Label(header, text="DSH Web 配置启动器", style="Title.TLabel").pack(side=tk.LEFT)
        ttk.Label(header, text="  选预设 → 调插件 → 一键启动", style="Sub.TLabel").pack(side=tk.LEFT, pady=(8, 0))

        # 主体：左侧预设，右侧 Notebook（启动 / 插件配置）
        paned = ttk.PanedWindow(main, orient=tk.HORIZONTAL)
        paned.pack(fill=tk.BOTH, expand=True)

        left = ttk.Frame(paned, padding=(0, 0, 8, 0))
        paned.add(left, weight=1)
        ttk.Label(left, text="预设配置", style="Section.TLabel").pack(anchor=tk.W, pady=(0, 6))
        sf = ttk.Frame(left)
        sf.pack(fill=tk.X, pady=(0, 6))
        self.search_var = tk.StringVar()
        self.search_entry = ttk.Entry(sf, textvariable=self.search_var)
        self.search_entry.pack(side=tk.LEFT, fill=tk.X, expand=True)
        self.search_entry.bind("<KeyRelease>", lambda _e: self._populate_list())
        ttk.Button(sf, text="清除", width=6, command=self._clear_search).pack(side=tk.LEFT, padx=(4, 0))
        lf = ttk.Frame(left)
        lf.pack(fill=tk.BOTH, expand=True)
        self.preset_listbox = tk.Listbox(lf, font=("Microsoft YaHei UI", 10), activestyle="none",
                                         selectbackground="#2b6cb0", selectforeground="white")
        self.preset_listbox.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        sb = ttk.Scrollbar(lf, orient=tk.VERTICAL, command=self.preset_listbox.yview)
        sb.pack(side=tk.RIGHT, fill=tk.Y)
        self.preset_listbox.configure(yscrollcommand=sb.set)
        self.preset_listbox.bind("<<ListboxSelect>>", lambda _e: self._on_select())
        self.preset_listbox.bind("<Double-Button-1>", lambda _e: self.launch())
        lbtn = ttk.Frame(left)
        lbtn.pack(fill=tk.X, pady=(6, 0))
        ttk.Button(lbtn, text="＋ 新建预设", command=self._new_preset).pack(side=tk.LEFT)
        ttk.Button(lbtn, text="复制", command=self._copy_preset).pack(side=tk.LEFT, padx=(4, 0))
        ttk.Button(lbtn, text="删除", command=self._delete_preset).pack(side=tk.LEFT, padx=(4, 0))

        right = ttk.Frame(paned, padding=(8, 0, 0, 0))
        paned.add(right, weight=2)
        self.notebook = ttk.Notebook(right)
        self.notebook.pack(fill=tk.BOTH, expand=True)

        # Tab 1：启动
        tab1 = ttk.Frame(self.notebook, padding=10)
        self.notebook.add(tab1, text=" 启动 ")
        self._build_launch_tab(tab1)

        # Tab 2：插件与功能
        tab2 = ttk.Frame(self.notebook, padding=10)
        self.notebook.add(tab2, text=" 插件与功能配置 ")
        self._build_plugins_tab(tab2)

        # 底部
        actions = ttk.Frame(main)
        actions.pack(fill=tk.X, pady=(10, 0))
        ttk.Label(actions, text="提示：启动的是全新独立会话，不影响当前页面。", style="Sub.TLabel").pack(side=tk.LEFT)
        ttk.Button(actions, text="编辑预设文件", command=self._open_presets_file).pack(side=tk.RIGHT, padx=(6, 0))
        self.launch_btn = ttk.Button(actions, text="启动 DSH Web", style="Accent.TButton", command=self.launch)
        self.launch_btn.pack(side=tk.RIGHT)

    def _build_launch_tab(self, parent: ttk.Frame) -> None:
        detail = ttk.LabelFrame(parent, text="预设详情", padding=10)
        detail.pack(fill=tk.X)
        self.name_var = tk.StringVar(value="—")
        ttk.Label(detail, textvariable=self.name_var, font=("Microsoft YaHei UI", 13, "bold")).pack(anchor=tk.W)
        self.desc_var = tk.StringVar(value="")
        ttk.Label(detail, textvariable=self.desc_var, wraplength=640, justify=tk.LEFT).pack(anchor=tk.W, pady=(6, 0))

        cfg = ttk.LabelFrame(parent, text="启动配置", padding=10)
        cfg.pack(fill=tk.BOTH, expand=True, pady=(10, 0))
        row = ttk.Frame(cfg)
        row.pack(fill=tk.X, pady=(0, 8))
        ttk.Label(row, text="Profile：").pack(side=tk.LEFT)
        self.profile_combo = ttk.Combobox(row, state="readonly", width=26)
        self.profile_combo.pack(side=tk.LEFT, padx=(4, 8))
        self.profile_combo.bind("<<ComboboxSelected>>", self._on_profile_change)
        ttk.Button(row, text="刷新", command=self._refresh_profiles).pack(side=tk.LEFT)

        # 多实例端口配置行
        prow = ttk.Frame(cfg)
        prow.pack(fill=tk.X, pady=(0, 8))
        ttk.Label(prow, text="端口：").pack(side=tk.LEFT)
        self.port_var = tk.StringVar(value="")
        self.port_entry = ttk.Entry(prow, textvariable=self.port_var, width=14)
        self.port_entry.pack(side=tk.LEFT, padx=(2, 4))
        self.port_entry.bind("<KeyRelease>", self._on_launch_opt_change)
        ttk.Label(prow, text="（留空=默认 3080；填数字=固定端口；auto=自动分配空闲端口）",
                  style="Sub.TLabel").pack(side=tk.LEFT, padx=(0, 8))
        ttk.Button(prow, text="自动空闲端口", command=self._use_auto_port).pack(side=tk.LEFT, padx=(0, 8))
        self.no_open_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(prow, text="不自动打开浏览器", variable=self.no_open_var,
                        command=self._on_launch_opt_change).pack(side=tk.LEFT)

        ttk.Label(cfg, text="叠加的 patch 层（按顺序，后者覆盖前者）：").pack(anchor=tk.W, pady=(4, 4))
        self.patch_list = tk.Listbox(cfg, font=("Consolas", 9), height=4)
        self.patch_list.pack(fill=tk.X)
        pb = ttk.Frame(cfg)
        pb.pack(fill=tk.X, pady=(4, 8))
        ttk.Button(pb, text="添加 patch…", command=self._add_patch).pack(side=tk.LEFT)
        ttk.Button(pb, text="移除选中", command=self._remove_patch).pack(side=tk.LEFT, padx=(4, 0))
        ttk.Button(pb, text="打开选中 patch", command=self._open_patch).pack(side=tk.LEFT, padx=(4, 0))

        ttk.Label(cfg, text="预览命令（只读）：").pack(anchor=tk.W, pady=(4, 4))
        self.cmd_text = tk.Text(cfg, height=4, font=("Consolas", 9), wrap=tk.WORD,
                                background="#f5f5f5", relief=tk.SOLID, borderwidth=1)
        self.cmd_text.pack(fill=tk.BOTH, expand=True)
        self.cmd_text.configure(state=tk.DISABLED)

    def _build_plugins_tab(self, parent: ttk.Frame) -> None:
        # 第一行：搜索 + 来源过滤 + 状态过滤 + 排序 + 扫描
        filt = ttk.Frame(parent)
        filt.pack(fill=tk.X, pady=(0, 4))
        ttk.Label(filt, text="搜索：").pack(side=tk.LEFT)
        self.plugin_search_var = tk.StringVar()
        self.plugin_search_var.trace_add("write", lambda *_: self._populate_plugin_tree())
        ttk.Entry(filt, textvariable=self.plugin_search_var, width=22).pack(side=tk.LEFT, padx=(2, 10))
        ttk.Label(filt, text="来源：").pack(side=tk.LEFT)
        self.source_filter_var = tk.StringVar(value="全部")
        self.source_combo = ttk.Combobox(filt, textvariable=self.source_filter_var,
                                         values=["全部"], state="readonly", width=14)
        self.source_combo.pack(side=tk.LEFT, padx=(2, 10))
        self.source_combo.bind("<<ComboboxSelected>>", lambda _e: self._populate_plugin_tree())
        ttk.Label(filt, text="状态：").pack(side=tk.LEFT)
        self.status_filter_var = tk.StringVar(value="全部")
        ttk.Combobox(filt, textvariable=self.status_filter_var, values=["全部", "仅启用", "仅禁用"],
                     state="readonly", width=9).pack(side=tk.LEFT, padx=(2, 10))
        self.status_filter_var.trace_add("write", lambda *_: self._populate_plugin_tree())
        ttk.Label(filt, text="排序：").pack(side=tk.LEFT)
        self.sort_var = tk.StringVar(value="ID")
        self.sort_combo = ttk.Combobox(filt, textvariable=self.sort_var, values=["ID", "来源包", "来源", "状态"],
                                       state="readonly", width=9)
        self.sort_combo.pack(side=tk.LEFT, padx=(2, 8))
        self.sort_combo.bind("<<ComboboxSelected>>", self._on_sort_change)
        ttk.Button(filt, text="重新扫描", command=self._scan_plugins).pack(side=tk.RIGHT)

        # 第二行：提示 + 快捷筛选按钮 + 计数
        hint = ttk.Frame(parent)
        hint.pack(fill=tk.X, pady=(0, 8))
        ttk.Label(hint, text="点“启用”列切换，保存后生成到该预设的自定义 patch；双击某行查看说明/发布页",
                  style="Sub.TLabel").pack(side=tk.LEFT)
        ttk.Button(hint, text="仅看已禁用", command=lambda: self._quick_filter("仅禁用")).pack(side=tk.RIGHT, padx=(4, 0))
        ttk.Button(hint, text="仅看已启用", command=lambda: self._quick_filter("仅启用")).pack(side=tk.RIGHT, padx=(4, 0))
        ttk.Button(hint, text="全部插件", command=lambda: self._quick_filter("全部")).pack(side=tk.RIGHT, padx=(4, 0))

        panes = ttk.PanedWindow(parent, orient=tk.HORIZONTAL)
        panes.pack(fill=tk.BOTH, expand=True)

        tree_frame = ttk.Frame(panes)
        panes.add(tree_frame, weight=3)
        columns = ("enabled", "id", "package", "source")
        self.plugin_tree = ttk.Treeview(tree_frame, columns=columns, show="headings", selectmode="browse")
        self.plugin_tree.heading("enabled", text="启用", command=lambda: self._sort_by_column("enabled"))
        self.plugin_tree.heading("id", text="插件 ID", command=lambda: self._sort_by_column("id"))
        self.plugin_tree.heading("package", text="来源包", command=lambda: self._sort_by_column("package"))
        self.plugin_tree.heading("source", text="来源", command=lambda: self._sort_by_column("source"))
        self.plugin_tree.column("enabled", width=50, anchor=tk.CENTER)
        self.plugin_tree.column("id", width=190, anchor=tk.W)
        self.plugin_tree.column("package", width=210, anchor=tk.W)
        self.plugin_tree.column("source", width=90, anchor=tk.W)
        self.plugin_tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        tsb = ttk.Scrollbar(tree_frame, orient=tk.VERTICAL, command=self.plugin_tree.yview)
        tsb.pack(side=tk.RIGHT, fill=tk.Y)
        self.plugin_tree.configure(yscrollcommand=tsb.set)
        self.plugin_tree.bind("<Button-1>", self._on_tree_click)
        self.plugin_tree.bind("<<TreeviewSelect>>", lambda _e: self._on_plugin_select())
        self.plugin_tree.bind("<Double-Button-1>", self._on_plugin_double_click)

        info = ttk.LabelFrame(panes, text="插件说明", padding=10)
        panes.add(info, weight=2)
        self.plugin_title = tk.StringVar(value="未选择插件")
        ttk.Label(info, textvariable=self.plugin_title, font=("Microsoft YaHei UI", 11, "bold"),
                  wraplength=300, justify=tk.LEFT).pack(anchor=tk.W)
        self.plugin_desc = tk.StringVar(value="")
        ttk.Label(info, textvariable=self.plugin_desc, wraplength=300, justify=tk.LEFT,
                  foreground="#444").pack(anchor=tk.W, pady=(8, 0))
        self.home_link_var = tk.StringVar(value="")
        self.home_link = ttk.Label(info, textvariable=self.home_link_var, foreground="#0563c1",
                                   cursor="hand2", wraplength=300)
        self.home_link.pack(anchor=tk.W, pady=(12, 0))
        self.home_link.bind("<Button-1>", lambda _e: self._open_homepage())
        ttk.Label(info, text="（点击链接打开发布页 / README）", style="Sub.TLabel").pack(anchor=tk.W, pady=(2, 0))
        edit_frame = ttk.Frame(info)
        edit_frame.pack(fill=tk.X, pady=(16, 0))
        ttk.Button(edit_frame, text="编辑说明/链接…", command=self._edit_meta).pack(side=tk.LEFT)
        ttk.Button(edit_frame, text="恢复自动获取", command=self._reset_meta).pack(side=tk.LEFT, padx=(4, 0))

        save_bar = ttk.Frame(parent)
        save_bar.pack(fill=tk.X, pady=(10, 0))
        ttk.Label(save_bar, text="配置名：", style="Sub.TLabel").pack(side=tk.LEFT)
        self.config_name_var = tk.StringVar(value="我的配置")
        ttk.Entry(save_bar, textvariable=self.config_name_var, width=20).pack(side=tk.LEFT, padx=(4, 8))
        ttk.Button(save_bar, text="保存为长期配置并用于当前预设", command=self._save_plugin_config).pack(side=tk.LEFT)

    # ---- 预设列表 ----
    def _clear_search(self) -> None:
        self.search_var.set("")
        self._populate_list()

    def _populate_list(self) -> None:
        keyword = self.search_var.get().strip().lower()
        self.preset_listbox.delete(0, tk.END)
        self._real_indices = []
        for idx, preset in enumerate(self.presets):
            if keyword and keyword not in f"{preset.name} {preset.description} {preset.profile}".lower():
                continue
            self.preset_listbox.insert(tk.END, preset.name)
            self._real_indices.append(idx)
        if self.preset_listbox.size():
            self.preset_listbox.selection_set(0)

    def _current_preset(self) -> Optional[Preset]:
        sel = self.preset_listbox.curselection()
        if not sel or sel[0] >= len(self._real_indices):
            return None
        return self.presets[self._real_indices[sel[0]]]

    def _on_select(self) -> None:
        preset = self._current_preset()
        if not preset:
            return
        self.name_var.set(preset.name)
        self.desc_var.set(preset.description or "（无说明）")
        names = [p.name for p in self.profiles] or ["web"]
        if preset.profile not in names:
            names.append(preset.profile)
        self.profile_combo.configure(values=names)
        self.profile_combo.set(self.profile_overrides.get(preset.name, preset.profile))
        self.port_var.set(preset.port)
        self.no_open_var.set(preset.no_open)
        self.patch_list.delete(0, tk.END)
        for raw in preset.patches:
            path = resolve_patch(raw)
            display = patch_ref_display(raw) + ("" if path else "  （文件不存在）")
            self.patch_list.insert(tk.END, display)
        self._refresh_cmd()
        self.config_name_var.set(f"{preset.name} - 插件配置")
        self._scan_plugins()

    def _on_profile_change(self, _e: Any = None) -> None:
        preset = self._current_preset()
        if preset:
            self.profile_overrides[preset.name] = self.profile_combo.get()
        self._refresh_cmd()
        self._scan_plugins()

    def _refresh_profiles(self) -> None:
        self.profiles = discover_profiles()
        messagebox.showinfo(APP_TITLE, f"已刷新，发现 {len(self.profiles)} 个 profile。")
        self._on_select()

    def _current_patch_refs(self) -> List[str]:
        preset = self._current_preset()
        return list(preset.patches) if preset else []

    def _current_port(self) -> str:
        raw = self.port_var.get().strip() if hasattr(self, "port_var") else ""
        return raw

    def _on_launch_opt_change(self, _event: Any = None) -> None:
        # 端口/浏览器选项改动即时回写内存中的预设，并持久化 + 刷新命令预览
        self._save_launch_options()
        save_presets(self.presets)
        self._refresh_cmd()

    def _use_auto_port(self) -> None:
        # 填入 "auto"：真正的空闲端口在启动时才向 OS 申请，避免预览与实占不一致
        self.port_var.set("auto")
        self._on_launch_opt_change()

    def _save_launch_options(self) -> None:
        """把端口/no-open 写回当前预设对象（保存/启动时调用）。"""
        preset = self._current_preset()
        if not preset:
            return
        preset.port = self._current_port()
        preset.no_open = self.no_open_var.get() if hasattr(self, "no_open_var") else False

    def _refresh_cmd(self) -> None:
        preset = self._current_preset()
        if not preset:
            return
        profile = self.profile_combo.get() or preset.profile
        cmd = build_command(profile, self._current_patch_refs(),
                            self._current_port(), self.no_open_var.get() if hasattr(self, "no_open_var") else False)
        self.cmd_text.configure(state=tk.NORMAL)
        self.cmd_text.delete("1.0", tk.END)
        self.cmd_text.insert("1.0", subprocess.list2cmdline(cmd))
        self.cmd_text.configure(state=tk.DISABLED)

    # ---- patch 增删 ----
    def _add_patch(self) -> None:
        preset = self._current_preset()
        if not preset:
            return
        path = filedialog.askopenfilename(title="选择 patch 文件", filetypes=[("YAML", "*.yml *.yaml"), ("所有文件", "*.*")],
                                          initialdir=HERE)
        if path:
            preset.patches.append(os.path.abspath(path))
            self._on_select()

    def _remove_patch(self) -> None:
        preset = self._current_preset()
        sel = self.patch_list.curselection()
        if not preset or not sel:
            return
        del preset.patches[sel[0]]
        self._on_select()

    def _open_patch(self) -> None:
        preset = self._current_preset()
        sel = self.patch_list.curselection()
        if not preset or not sel:
            return
        path = resolve_patch(preset.patches[sel[0]])
        if not path:
            messagebox.showwarning(APP_TITLE, "该 patch 文件不存在。")
            return
        self._open_file(path)

    # ---- 插件扫描与显示 ----
    def _load_meta_override(self) -> Dict[str, Dict[str, str]]:
        if os.path.isfile(PLUGIN_META_FILE):
            try:
                with open(PLUGIN_META_FILE, "r", encoding="utf-8-sig") as fh:
                    return json.load(fh)
            except Exception:  # noqa: BLE001
                pass
        return {}

    def _save_meta_override(self) -> None:
        try:
            with open(PLUGIN_META_FILE, "w", encoding="utf-8") as fh:
                json.dump(self._meta_override, fh, ensure_ascii=False, indent=2)
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror(APP_TITLE, f"保存说明失败：\n{exc}")

    def _scan_plugins(self) -> None:
        profile_name = self.profile_combo.get() or "web"
        profile = next((p for p in self.profiles if p.name == profile_name), ProfileInfo(profile_name))
        plugins = scan_plugins(profile, self._current_patch_refs())
        for p in plugins:
            override = self._meta_override.get(p.pid, {})
            if override.get("description"):
                p.description = override["description"]
            if override.get("homepage"):
                p.homepage = override["homepage"]
        self._plugin_cache = {p.pid: p for p in plugins}
        # 动态更新来源下拉（保留当前选择，若已失效则回到“全部”）
        sources = sorted({p.source for p in plugins if p.source}) or ["bundle"]
        values = ["全部"] + sources
        self.source_combo.configure(values=values)
        if self.source_filter_var.get() not in values:
            self.source_filter_var.set("全部")
        self._sort_reverse = False
        self._sort_key = "id"
        self._populate_plugin_tree()
        self.home_link_var.set("")

    def _populate_plugin_tree(self) -> None:
        """按搜索关键字 / 来源 / 状态过滤并排序后重建列表。"""
        if not hasattr(self, "plugin_tree"):
            return
        cache: Dict[str, PluginInfo] = getattr(self, "_plugin_cache", {})
        keyword = self.plugin_search_var.get().strip().lower() if hasattr(self, "plugin_search_var") else ""
        source = self.source_filter_var.get() if hasattr(self, "source_filter_var") else "全部"
        status = self.status_filter_var.get() if hasattr(self, "status_filter_var") else "全部"

        rows: List[PluginInfo] = []
        for p in cache.values():
            if source != "全部" and p.source != source:
                continue
            if status == "仅启用" and not p.enabled:
                continue
            if status == "仅禁用" and p.enabled:
                continue
            haystack = f"{p.pid} {p.package} {p.description} {p.source}".lower()
            if keyword and keyword not in haystack:
                continue
            rows.append(p)

        key = getattr(self, "_sort_key", "id")
        reverse = getattr(self, "_sort_reverse", False)
        if key == "enabled":
            rows.sort(key=lambda p: (p.enabled, p.pid.lower()), reverse=reverse)
        elif key == "package":
            rows.sort(key=lambda p: ((p.package or "").lower(), p.pid.lower()), reverse=reverse)
        elif key == "source":
            rows.sort(key=lambda p: (p.source.lower(), p.pid.lower()), reverse=reverse)
        else:  # id
            key = "id"
            rows.sort(key=lambda p: p.pid.lower(), reverse=reverse)
        self._sort_key = key

        self.plugin_tree.delete(*self.plugin_tree.get_children())
        for p in rows:
            self.plugin_tree.insert("", tk.END, iid=p.pid,
                                    values=("✓" if p.enabled else "✗", p.pid, p.package or "—", p.source))
        shown = len(rows)
        total = len(cache)
        title = f"显示 {shown} / {total} 个插件/功能"
        if shown != total:
            title += f"（✓ {sum(1 for p in rows if p.enabled)} 启用 / ✗ {sum(1 for p in rows if not p.enabled)} 禁用）"
        self.plugin_title.set(title)
        sel = self.plugin_tree.selection()
        if sel:
            self._on_plugin_select()

    def _quick_filter(self, status: str) -> None:
        self.status_filter_var.set(status)
        self._populate_plugin_tree()

    def _sort_by_column(self, col: str) -> None:
        mapping = {"enabled": "enabled", "id": "id", "package": "package", "source": "source"}
        key = mapping.get(col, "id")
        if getattr(self, "_sort_key", "") == key:
            self._sort_reverse = not getattr(self, "_sort_reverse", False)
        else:
            self._sort_reverse = False
        self._sort_key = key
        self.sort_var.set({"enabled": "状态", "id": "ID", "package": "来源包", "source": "来源"}[key])
        self._populate_plugin_tree()

    def _on_sort_change(self, _event: Any = None) -> None:
        label_to_key = {"ID": "id", "来源包": "package", "来源": "source", "状态": "enabled"}
        self._sort_key = label_to_key.get(self.sort_var.get(), "id")
        self._populate_plugin_tree()

    def _on_plugin_double_click(self, event: tk.Event) -> None:
        col = self.plugin_tree.identify_column(event.x)
        iid = self.plugin_tree.identify_row(event.y)
        if not iid:
            return
        if col == "#1":  # 双击“启用”列只切换，不打开详情
            return
        self.plugin_tree.selection_set(iid)
        self._on_plugin_select()
        # 双击非启用列：若有发布页则直接打开
        plugin = getattr(self, "_plugin_cache", {}).get(iid)
        if plugin and plugin.homepage and plugin.homepage.startswith("http"):
            self._open_url(plugin.homepage)

    def _on_tree_click(self, event: tk.Event) -> None:
        region = self.plugin_tree.identify("region", event.x, event.y)
        if region != "cell":
            return
        col = self.plugin_tree.identify_column(event.x)
        if col != "#1":  # 只有“启用”列可点
            return
        iid = self.plugin_tree.identify_row(event.y)
        if not iid:
            return
        plugin = getattr(self, "_plugin_cache", {}).get(iid)
        if not plugin:
            return
        plugin.enabled = not plugin.enabled
        self.plugin_tree.set(iid, "enabled", "✓" if plugin.enabled else "✗")
        self._on_plugin_select()

    def _on_plugin_select(self) -> None:
        sel = self.plugin_tree.selection()
        if not sel:
            return
        plugin = getattr(self, "_plugin_cache", {}).get(sel[0])
        if not plugin:
            return
        self.plugin_title.set(f"{plugin.pid}")
        extra = []
        if plugin.package:
            extra.append(f"来源包：{plugin.package}")
        if plugin.source:
            extra.append(f"来源：{plugin.source}")
        extra.append(f"当前：{'启用' if plugin.enabled else '禁用'}")
        self.plugin_desc.set((plugin.description or "（暂无描述，可点下方按钮自行补充）") + "\n\n" + " · ".join(extra))
        self.home_link_var.set(plugin.homepage or "（暂无发布页链接，可点下方按钮补充）")

    def _open_homepage(self) -> None:
        url = self.home_link_var.get()
        if url.startswith("http"):
            self._open_url(url)
        else:
            messagebox.showinfo(APP_TITLE, "该插件没有可用发布页链接。")

    def _edit_meta(self) -> None:
        sel = self.plugin_tree.selection()
        if not sel:
            messagebox.showinfo(APP_TITLE, "请先选择一个插件。")
            return
        pid = sel[0]
        plugin = self._plugin_cache[pid]
        dlg = tk.Toplevel(self)
        dlg.title(f"编辑说明 - {pid}")
        dlg.geometry("560x300")
        dlg.transient(self)
        dlg.grab_set()
        ttk.Label(dlg, text="描述：").pack(anchor=tk.W, padx=12, pady=(12, 2))
        desc = tk.StringVar(value=self._meta_override.get(pid, {}).get("description", plugin.description))
        ttk.Entry(dlg, textvariable=desc, width=70).pack(fill=tk.X, padx=12)
        ttk.Label(dlg, text="发布页 / README 链接：").pack(anchor=tk.W, padx=12, pady=(10, 2))
        home = tk.StringVar(value=self._meta_override.get(pid, {}).get("homepage", plugin.homepage))
        ttk.Entry(dlg, textvariable=home, width=70).pack(fill=tk.X, padx=12)
        ttk.Label(dlg, text="（留空并保存可恢复自动获取的值）", style="Sub.TLabel").pack(anchor=tk.W, padx=12, pady=(4, 0))

        def save() -> None:
            entry = self._meta_override.setdefault(pid, {})
            entry["description"] = desc.get().strip()
            entry["homepage"] = home.get().strip()
            self._save_meta_override()
            dlg.destroy()
            self._scan_plugins()
            messagebox.showinfo(APP_TITLE, "说明已保存。", parent=self)

        ttk.Button(dlg, text="保存", command=save).pack(pady=18)

    def _reset_meta(self) -> None:
        sel = self.plugin_tree.selection()
        if not sel or sel[0] not in self._meta_override:
            return
        del self._meta_override[sel[0]]
        self._save_meta_override()
        self._scan_plugins()

    def _save_plugin_config(self) -> None:
        """把当前勾选状态写成一个长期 patch 文件，并挂到当前预设。"""
        preset = self._current_preset()
        cache = getattr(self, "_plugin_cache", {})
        if not preset or not cache:
            return
        name = self.config_name_var.get().strip() or "我的插件配置"
        filename = re.sub(r"[^\w\u4e00-\u9fff-]+", "_", name).strip("_") or "config"
        path = os.path.join(PATCH_DIR, filename + ".yml")
        payload = [
            {"id": p.pid, "name": p.package, "disabled": not p.enabled}
            for p in cache.values()
        ]
        comment = (
            "# 由 DSH Web 配置启动器生成 —— 插件启用/禁用配置\n"
            f"# 配置名：{name}    生成时间：{datetime.now():%Y-%m-%d %H:%M:%S}\n"
            "# 勾选状态见下方 disabled：false=启用，true=禁用\n"
        )
        try:
            write_patch(path, payload, comment)
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror(APP_TITLE, f"保存配置失败：\n{exc}")
            return

        # 若当前预设已引用同名旧配置则替换，否则追加
        existing = [p for p in preset.patches if os.path.abspath(resolve_patch(p) or p) == os.path.abspath(path)]
        if existing:
            idx = preset.patches.index(existing[0])
            preset.patches[idx] = os.path.relpath(path, HERE)
        else:
            preset.patches.append(os.path.relpath(path, HERE))
        save_presets(self.presets)
        self._on_select()
        messagebox.showinfo(APP_TITLE,
                            f"配置“{name}”已保存并长期存储：\n{path}\n\n已挂到预设“{preset.name}”，下次启动自动叠加。")

    # ---- 预设管理 ----
    def _new_preset(self) -> None:
        self._preset_dialog("新建预设", Preset("新预设", "", self.profile_combo.get() or "web", []))

    def _copy_preset(self) -> None:
        src = self._current_preset()
        if src:
            # 复制时也带上端口/浏览器选项；端口若已固定则留空，避免两个预设抢同一端口
            copy_port = src.port
            if copy_port and copy_port.lower() != "auto" and copy_port.isdigit():
                copy_port = ""  # 固定端口副本默认留空，提示用户重新指定
            self._preset_dialog("复制预设", Preset(src.name + " - 副本", src.description, src.profile,
                                                   list(src.patches), copy_port, src.no_open))

    def _delete_preset(self) -> None:
        preset = self._current_preset()
        if not preset:
            return
        if len(self.presets) <= 1:
            messagebox.showwarning(APP_TITLE, "至少保留一个预设。")
            return
        if messagebox.askyesno(APP_TITLE, f"确定删除预设“{preset.name}”？（不会删除 patch 文件）"):
            self.presets.remove(preset)
            save_presets(self.presets)
            self._populate_list()
            self._on_select()

    def _preset_dialog(self, title: str, preset: Preset) -> None:
        dlg = tk.Toplevel(self)
        dlg.title(title)
        dlg.geometry("500x320")
        dlg.transient(self)
        dlg.grab_set()
        ttk.Label(dlg, text="名称：").pack(anchor=tk.W, padx=12, pady=(12, 2))
        name = tk.StringVar(value=preset.name)
        ttk.Entry(dlg, textvariable=name, width=60).pack(fill=tk.X, padx=12)
        ttk.Label(dlg, text="说明：").pack(anchor=tk.W, padx=12, pady=(10, 2))
        desc = tk.StringVar(value=preset.description)
        ttk.Entry(dlg, textvariable=desc, width=60).pack(fill=tk.X, padx=12)
        ttk.Label(dlg, text="Profile：").pack(anchor=tk.W, padx=12, pady=(10, 2))
        prof = tk.StringVar(value=preset.profile)
        ttk.Combobox(dlg, textvariable=prof, values=[p.name for p in self.profiles], state="readonly", width=30).pack(fill=tk.X, padx=12)

        def save() -> None:
            n = name.get().strip()
            if not n:
                messagebox.showwarning(APP_TITLE, "请填写名称。", parent=dlg)
                return
            preset.name, preset.description, preset.profile = n, desc.get().strip(), prof.get()
            # 保留 dialog 带入的 port/no_open（若有）
            self.presets.append(preset)
            save_presets(self.presets)
            dlg.destroy()
            self._populate_list()
            for i, p in enumerate(self.presets):
                if p.name == n:
                    self.preset_listbox.selection_clear(0, tk.END)
                    self.preset_listbox.selection_set(i)
                    break
            self._on_select()

        ttk.Button(dlg, text="保存", command=save).pack(pady=18)

    def _open_presets_file(self) -> None:
        if not os.path.isfile(PRESETS_FILE):
            save_presets(self.presets)
        self._open_file(PRESETS_FILE)

    # ---- 系统打开 ----
    def _open_file(self, path: str) -> None:
        try:
            if sys.platform == "win32":
                os.startfile(path)  # type: ignore[attr-defined]
            else:
                subprocess.run(["xdg-open", path], check=False)
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror(APP_TITLE, f"无法打开文件：\n{exc}")

    def _open_url(self, url: str) -> None:
        try:
            if sys.platform == "win32":
                os.startfile(url)  # type: ignore[attr-defined]
            else:
                import webbrowser
                webbrowser.open(url)
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror(APP_TITLE, f"无法打开链接：\n{exc}")

    # ---- 启动 ----
    def launch(self) -> None:
        preset = self._current_preset()
        if not preset:
            return
        dsh_exe = find_dsh()
        if not dsh_exe:
            messagebox.showerror(APP_TITLE, "未在 PATH 中找到 dsh 命令。\n请确认 DSH CLI 已安装并加入 PATH，或从能运行 dsh 的终端启动本工具。")
            return
        profile = self.profile_combo.get() or preset.profile
        patches = self._current_patch_refs()
        port = self._current_port()
        # "auto"：启动时才真正向 OS 要一个空闲端口（避免预览与实际不一致的窗口期）
        if port.lower() == "auto":
            port = str(pick_free_port())
            self.port_var.set(port)
        no_open = self.no_open_var.get() if hasattr(self, "no_open_var") else False
        cmd = build_command(profile, patches, port, no_open)
        # 端口占用预检：dsh 默认 3080，多个实例争同一端口会静默失败
        effective_port = 3080 if (not port or port.lower() == "auto") else None
        if port and port.isdigit():
            effective_port = int(port)
        if effective_port is not None and port_in_use(effective_port):
            from tkinter import simpledialog
            choice = messagebox.askyesnocancel(
                APP_TITLE,
                f"端口 {effective_port} 已被占用（可能已有 dsh 实例在跑）。\n\n"
                "· 是(Y)：换一个自动空闲端口启动\n"
                "· 否(N)：仍用该端口启动（可能失败）\n"
                "· 取消：不启动")
            if choice is None:
                return
            if choice:
                port = str(pick_free_port())
                self.port_var.set(port)
                no_open = self.no_open_var.get()
                cmd = build_command(profile, patches, port, no_open)
        # 把当前端口/no-open 固化回预设并持久化，方便下次复用同一套启动参数
        preset.port, preset.no_open = port, no_open
        save_presets(self.presets)
        # Windows 上 dsh 是 .cmd 文件，CreateProcess 无法按裸名 "dsh" 找到它，
        # 必须用 shutil.which 返回的完整路径（含扩展名）启动。
        cmd[0] = dsh_exe
        missing = [raw for raw in patches if resolve_patch(raw) is None]
        if missing:
            ok = messagebox.askyesno(APP_TITLE, "以下 patch 未找到，仍要继续吗？\n\n" + "\n".join(missing)
                                     + "\n\n原样传给 dsh 可能导致启动失败。")
            if not ok:
                return
        try:
            flags = subprocess.CREATE_NEW_PROCESS_GROUP if sys.platform == "win32" else 0
            subprocess.Popen(cmd, cwd=HERE, creationflags=flags)
            log = os.path.join(HERE, "launch_history.log")
            with open(log, "a", encoding="utf-8") as fh:
                fh.write(f"{datetime.now():%Y-%m-%d %H:%M:%S}  {subprocess.list2cmdline(cmd)}\n")
            port_hint = f"，端口 {port}" if port else "（默认端口）"
            messagebox.showinfo(APP_TITLE,
                                f"已启动 DSH Web 会话{port_hint}。\n请查看新打开的终端/浏览器窗口。\n\n"
                                "如需同时运行多个实例，给不同预设设置不同端口（或“自动空闲端口”）即可。")
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror(APP_TITLE, f"启动失败：\n{exc}")


def main() -> None:
    LauncherApp().mainloop()


if __name__ == "__main__":
    main()
