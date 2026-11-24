# DSH Web 配置启动器

一个给普通用户用的图形界面小工具：用 GUI 选择**预设配置**、勾选要开启/关闭的**插件与功能**，然后**一键启动独立的 dsh web 会话**。无需记命令行，不修改 profile 原始配置文件。

## 功能

- **预设管理**：新建 / 复制 / 删除预设，每个预设包含 profile、patch 层、端口与浏览器选项；支持搜索。
- **插件配置**：自动扫描本机 dsh 的插件/功能（bundle + 用户 patch），勾选即可切换启用/禁用；支持搜索、按来源/状态过滤、多列排序；查看插件描述并一键打开发布页；用户可补充说明与链接。
- **长期配置**：勾选结果保存为 dsh 原生格式的 patch，存放到 `configs/`，通过 `--patch` 叠加，随时可回退，不污染原配置。
- **多实例并行**：每个预设可设独立端口（固定端口 / `auto` 自动分配 / 留空默认 3080），支持"不自动打开浏览器"；启动前做端口占用预检。
- **零依赖**：Python 3 + tkinter（Windows 官方 Python 自带），无需第三方库；用正则做轻量 YAML 解析。

## 快速开始

双击 `启动DSH配置启动器.bat` 即可（需先安装 Python 3 且 `dsh` 在 PATH 中）。

```sh
py -3 -c "import tkinter"   # 验证 tkinter
dsh --version               # 验证 dsh
```

## 工作原理

所有开关都通过 patch 条目覆盖实现，由 `--patch` 传给 dsh，绝不修改 profile 原始配置：

```yaml
- id: caveman
  name: dsh-caveman
  disabled: true    # false=启用, true=禁用
```

配置叠加顺序（低 → 高）：bundle patch → profile 的 `cordis.patch.yml` → `$DSH_HOME/cordis.patch.yml` → 命令行 `--patch`。

多实例通过 web app 的 `--port` 参数实现（放在所有 `--patch` 之后透传）：

```sh
dsh --profile web --patch configs/xxx.yml --port 8081 --no-open
```

## 文件说明

| 文件 | 作用 |
|---|---|
| `启动DSH配置启动器.bat` | 双击入口（自动找 Python，出错停留不闪退） |
| `dsh_web_launcher.py` | GUI 主程序 |
| `presets.json` | 预设配置（名字/说明/profile/patch/端口/浏览器选项） |
| `configs/` | 用户自定义配置长期存储目录 |
| `plugin-meta.json` | 用户手动补充的插件说明/发布页（可选，自动生成） |
| `patches/` | 示例 patch |
| `使用说明.md` | 详细使用说明（中文） |

详细用法见 [使用说明.md](使用说明.md)。

## 许可

仅供个人学习与本地使用。
