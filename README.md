# DSH Web 配置启动器 / DSH Web Launcher

> 中文 | [English](#english)

一个给普通用户用的图形界面小工具：用 GUI 选择**预设配置**、勾选要开启/关闭的**插件与功能**，然后**一键启动独立的 dsh web 会话**。无需记命令行，不修改 profile 原始配置文件。界面支持**中英双语切换**。

A small GUI tool for everyday users: pick a **preset**, toggle **plugins & features**, then **launch an independent dsh web session** with one click. No command line to memorize, and your profile's original config is never modified. The UI supports **Chinese/English switching**.

## 功能 / Features

- **预设管理 Presets**：新建 / 复制 / 删除预设，每个预设包含 profile、patch 层、端口与浏览器选项；支持搜索。 Create / copy / delete presets; each holds a profile, patch layers, port and browser options; searchable.
- **插件配置 Plugins**：自动扫描本机 dsh 的插件/功能（bundle + 用户 patch），点击「启用」列切换开关即**自动保存**（独立 profile 写自身配置、命令无需 `--patch`；内置 profile 写 `configs/` 并挂当前预设），无需再点保存；有中文名的插件在「名称」列显示中文；支持搜索、按来源/状态过滤、多列排序；查看描述并一键打开发布页。 Auto-scan plugins/features; clicking the enable column **auto-saves** (isolated profile writes its own config, no `--patch` needed; built-in profile writes `configs/` and attaches to the preset); Chinese names shown in the Name column when available; search, filter, multi-column sort, view descriptions and open homepages.
- **长期配置 Persistent config**：内置 profile 的勾选结果自动保存为 dsh 原生格式的 patch，存放到 `configs/`，通过 `--patch` 叠加，随时可回退，不污染原配置；独立 profile 直接写入自身 `cordis.patch.yml`。 Built-in profiles auto-save toggles as native dsh patches in `configs/` applied via `--patch` (reversible, original untouched); isolated profiles write directly to their own `cordis.patch.yml`.
- **多实例并行 Multi-instance**：每个预设可设独立端口（固定 / `auto` 自动分配 / 留空默认 3080），支持"不自动打开浏览器"；启动前做端口占用预检。 Per-preset port (fixed / `auto` / empty=3080), "do not open browser" option, and pre-launch port-conflict check.
- **中英切换 Bilingual UI**：右上角下拉框一键切换中文 / English，选择自动保存到 `settings.json`。 Switch between 中文 / English from the top-right dropdown; the choice is saved to `settings.json`.
- **独立 Profile Isolated profiles**：新建预设时可直接创建一个全新的独立 `--profile`（通过 `dsh --profile <name> --from-default-profile web`），拥有独立的配置目录，与 web/desktop 隔离，并克隆 web 的 bundle 列表与依赖声明。启动前自动把 web 的 `node_modules` **物理复制**一份给独立 profile（旧版 junction 会自动迁移为实体副本），因此**无需重装即可看到 web 已安装的插件**，且在新实例里安装/卸载/更新插件**不会污染 web 默认实例**；插件开关写在各自 profile 的 `cordis.patch.yml`，两层互不影响。内置 profile 绝不被触碰。 When creating a preset, you can create a brand-new isolated `--profile` via `dsh --profile <name> --from-default-profile web`, with its own config directory, cloning web's bundle list and dependency declarations. Before launch, web's `node_modules` is **physically copied** into the isolated profile (legacy junctions auto-migrated to real copies), so **already-installed plugins appear without reinstalling**, and installing/uninstalling/updating plugins in the new instance **never pollutes the default web instance**; plugin toggles are written to each profile's own `cordis.patch.yml`. Built-in profiles are never touched.
- **四层配置起点 Four-layer starting point**：新建/复制预设时可选从 Bundle / Profile / Home / Patch 哪一层开始（对话框内含每层含义与影响的详细说明）；选定层会抓取累积快照存到 `configs/` 作为 `--patch` 叠加，不影响 web 默认配置。详见 [configs/四层配置说明.md](configs/四层配置说明.md)。 When creating/copying a preset, choose which layer (Bundle / Profile / Home / Patch) to start from (with per-layer explanations in the dialog); the chosen layer is captured as a snapshot into `configs/` and applied via `--patch`, leaving the web default config untouched. See [configs/四层配置说明.md](configs/四层配置说明.md).
- **进程与后台 Process & background**：扫描运行中的 dsh 进程并强制停止；启用开机启动（无需管理员）；注册 Windows 服务（需管理员 + pywin32）。 Scan running dsh processes and force-stop them; enable start-on-login (no admin needed); install a Windows service (admin + pywin32 required).
- **系统托盘 System tray**：关闭窗口默认隐藏到托盘（右下角图标，左键恢复 / 右键菜单），可在启动选项里改为直接退出。 Closing the window hides to the tray by default (click to restore / right-click menu); change to quit directly in the launch options.
- **插件版本与更新 Plugin versions & updates**：插件页显示已安装版本号与「可更新」提示（对比 dsh-market 发现缓存），选中可更新插件可一键更新。 The Plugins tab shows installed versions and "updatable" hints (vs. the dsh-market discovery cache); select an updatable plugin to update it in one click.
- **配置整理 Organizer**：独立 Tab 按四层维度（Bundle/Profile/Home/Patch）管理所有配置文件，支持新建/重命名/删除/打开，并可列出与清理冗余的独立 profile（内置 profile  protected）。 A dedicated tab manages all config files by the four layers (Bundle/Profile/Home/Patch) — create/rename/delete/open — and lists/cleans redundant isolated profiles (built-in profiles are protected).
- **零依赖 Zero dependency**：Python 3 + tkinter（Windows 官方 Python 自带），无需第三方库；服务功能可选依赖 pywin32（托盘优先用 pywin32，缺库则自动改为直接退出）。 Python 3 + tkinter (bundled with official Windows Python), no third-party libs required; pywin32 only for the optional service feature (tray uses pywin32 when available, otherwise falls back to quit).

## 快速开始 / Quick start

双击 `启动DSH配置启动器.bat` 即可（需先安装 Python 3 且 `dsh` 在 PATH 中）。

Double-click `启动DSH配置启动器.bat` (requires Python 3 installed and `dsh` on PATH).

```sh
py -3 -c "import tkinter"   # 验证 tkinter / verify tkinter
dsh --version               # 验证 dsh / verify dsh
```

## 工作原理 / How it works

所有开关都通过 patch 条目覆盖实现，由 `--patch` 传给 dsh，绝不修改 profile 原始配置：

All toggles are applied as patch overrides passed to dsh via `--patch`; the profile's original config is never touched:

```yaml
- id: caveman
  name: dsh-caveman
  disabled: true    # false=启用 enabled, true=禁用 disabled
```

配置叠加顺序（低 → 高）：bundle patch → profile 的 `cordis.patch.yml` → `$DSH_HOME/cordis.patch.yml` → 命令行 `--patch`。

Override order (low → high): bundle patch → profile `cordis.patch.yml` → `$DSH_HOME/cordis.patch.yml` → command-line `--patch`.

多实例通过 web app 的 `--port` 参数实现（放在所有 `--patch` 之后透传）：

Multi-instance uses the web app's `--port` argument (passed through after all `--patch` flags):

```sh
dsh --profile web --patch configs/xxx.yml --port 8081 --no-open
```

**会话目录 / Session directory**：dsh 按启动时的 cwd 分目录保存对话（`~/.dsh/sessions/<cwd编码>`）。启动器统一用软件目录的上级目录作为 dsh 的工作目录，因此在启动器里启动的 web 与桌面版 web 共享同一份对话记录。
dsh stores conversations per launch cwd (`~/.dsh/sessions/<cwd-encoded>`). The launcher uses the parent folder of the app directory as dsh's cwd, so web launched here shares the same conversation history as the desktop web.

## 文件说明 / Files

| 文件 File | 作用 Purpose |
|---|---|
| `启动DSH配置启动器.bat` | 双击入口（自动找 Python，出错停留不闪退）/ Double-click entry (finds Python, stays open on error) |
| `dsh_web_launcher.py` | GUI 主程序 / Main GUI program |
| `dsh_service.py` | Windows 服务包装器（可选）/ Windows service wrapper (optional) |
| `presets.json` | 预设配置 / Presets (name/desc/profile/patch/port/browser options) |
| `settings.json` | 界面语言等设置 / UI language and other settings |
| `configs/` | 用户自定义配置长期存储目录（四层快照、插件配置）/ Persistent user config directory (four-layer snapshots, plugin configs) |
| `configs/四层配置说明.md` | 四层配置原理与隔离说明 / Four-layer config guide and isolation notes |
| `plugin-meta.json` | 用户手动补充的插件说明/发布页（可选，自动生成）/ User-added plugin notes/homepages (optional, auto-generated) |
| `patches/` | 示例 patch / Example patches |
| `使用说明.md` | 详细使用说明（中文）/ Detailed usage guide (Chinese) |
| `发布操作指南.md` | 更新验证、打包与手动发布到 GitHub 的操作指南 / Guide to verify, package and manually publish updates |
| `太阳logo.png` / `太阳logo.ico` | 窗口左上角与系统托盘图标 / Window corner and system-tray icon |

详细用法见 [使用说明.md](使用说明.md)。 / See [使用说明.md](使用说明.md) for detailed usage.

## 许可 / License

仅供个人学习与本地使用。 / For personal study and local use only.

---

<a id="english"></a>

## English (quick reference)

See the bilingual sections above — every feature, the override order, the multi-instance command and the file table are mirrored in English. The GUI itself switches between Chinese and English via the top-right language dropdown; your choice persists in `settings.json`.

- **Launch**: double-click `启动DSH配置启动器.bat`.
- **Configure**: pick a preset → tune plugins on the *Plugins & Features* tab → optionally set a port → *Launch DSH Web*.
- **Background**: the *Processes & Background* tab lets you scan/force-stop dsh processes, enable start-on-login, and manage a Windows service (run the launcher as administrator for the service).
- **Revert**: all plugin changes live in `configs/*.yml` patches — delete a patch or untoggle to revert, with no changes to your profile's own files.
- **Four layers**: when creating a preset, pick a starting layer; the launcher snapshots that layer into `configs/` and stacks it via `--patch`. Changes in a launched instance never write back to the web default profile. See [configs/四层配置说明.md](configs/四层配置说明.md).
- **Tray**: closing the window minimizes to a system-tray icon by default (left-click to restore, right-click for menu). Uncheck "Hide to system tray on close" in the launch options to quit directly instead.
- **Background launch**: the `.bat` entry, start-on-login and the Windows service all launch the real `dsh` CLI headlessly (verified end-to-end); the service needs administrator rights and pywin32. No extra packaging is required — just keep the folder together.
