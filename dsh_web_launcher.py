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

import ctypes
import json
import os
import re
import shutil
import subprocess
import sys
import time
import tkinter as tk
from dataclasses import dataclass, field
from datetime import datetime
from tkinter import filedialog, messagebox, ttk
from typing import Any, Dict, List, Optional, Tuple

# 系统托盘：优先用 pywin32（Windows 自带 Python 常已安装）；缺库则优雅降级（直接退出）。
try:
    if sys.platform == "win32":
        import ctypes
        from ctypes import wintypes
        import win32gui
        import win32api
        import win32con
    else:
        ctypes = None  # type: ignore[assignment]
        win32gui = win32api = win32con = None  # type: ignore[assignment]
except Exception:  # noqa: BLE001
    ctypes = None  # type: ignore[assignment]
    win32gui = win32api = win32con = None  # type: ignore[assignment]

# ----------------------------- 多语言 (i18n) -----------------------------
LANG = "zh"  # "zh" 中文 / "en" English; loaded from settings.json below
EN_DICT = {
    "启动": "Start",
    "停止": "Stop",
    "DSH Web 配置启动器": "DSH Web Launcher",
    "仅 Windows 支持此功能": "Windows only",
    "查询超时": "Query timed out",
    "无效 PID": "Invalid PID",
    "保存设置失败：": "Failed to save settings: ",
    "仅 Windows 支持开机启动": "Start-on-login is Windows-only",
    "仅 Windows 支持": "Windows only",
    "未安装": "Not installed",
    "未知": "Unknown",
    "缺少 dsh_service.py 服务包装脚本": "Missing dsh_service.py service wrapper script",
    "缺少 pywin32，请先运行：py -3 -m pip install pywin32": "Missing pywin32, please run: py -3 -m pip install pywin32",
    "写服务配置失败：": "Failed to write service config: ",
    "无效操作": "Invalid action",
    "读取 ": "Reading ",
    " 失败: ": " failed: ",
    "预设文件读取失败，使用内置默认：\n": "Failed to read presets file, using built-in defaults:\n",
    "使用 web profile 的原始配置，不叠加任何 patch。": "Use the web profile's original config, no patches applied.",
    "用 rescue profile 启动，适合排错。": "Launch with the rescue profile, useful for troubleshooting.",
    "保存预设失败：\n": "Failed to save preset:\n",
    "  选预设 → 调插件 → 一键启动": "  Pick a preset → tune plugins → launch",
    "预设配置": "Presets",
    "清除": "Clear",
    "＋ 新建预设": "+ New preset",
    "复制": "Duplicate",
    "删除": "Delete",
    " 启动 ": " Launch ",
    " 插件与功能配置 ": " Plugins & Features ",
    " 进程与后台 ": " Processes & Background ",
    "提示：启动的是全新独立会话，不影响当前页面。": "Note: this launches a fresh independent session; the current page is unaffected.",
    "编辑预设文件": "Edit presets file",
    "启动 DSH Web": "Launch DSH Web",
    "预设详情": "Preset details",
    "启动配置": "Launch options",
    "刷新": "Refresh",
    "端口：": "Port: ",
    "保存端口设置": "Save port setting",
    "恢复默认": "Restore default",
    "自动空闲端口": "Auto free port",
    "留空=默认；auto=自动；改完点“保存端口设置”": "Blank=default; auto=automatic; then click \"Save port setting\"",
    "不自动打开浏览器窗口": "Do not auto-open browser window",
    "用可见 PowerShell 窗口启动（显示日志，窗口保持打开，便于手动关闭）": "Launch in a visible PowerShell window (shows logs, stays open for manual close)",
    "叠加的 patch 层（按顺序，后者覆盖前者）：": "Patches to apply (in order, later ones override earlier): ",
    "添加 patch…": "Add patch…",
    "移除选中": "Remove selected",
    "打开选中 patch": "Open selected patch",
    "预览命令（只读）：": "Command preview (read-only): ",
    "进程 / 开机启动 / 服务管理仅支持 Windows。": "Process / start-on-login / service management are Windows-only.",
    "运行中的 DSH 进程": "Running DSH processes",
    "端口": "Port",
    "命令行": "Command line",
    "刷新进程列表": "Refresh process list",
    "强制停止选中": "Force stop selected",
    "开机启动（登录 Windows 后自动启动一个 dsh，无需管理员）": "Start on login (auto-start a dsh after Windows login, no admin needed)",
    "启用（用当前预设）": "Enable (using current preset)",
    "关闭开机启动": "Disable start-on-login",
    "提示：改了预设的端口/浏览器选项后，重新点一次“启用”以刷新。": "Note: after changing the preset's port/browser options, click \"Enable\" again to refresh.",
    "Windows 服务（开机自启、后台常驻，需管理员 + pywin32）": "Windows service (auto-start, background, needs admin + pywin32)",
    "当前会话是否管理员：%s": "Current session is administrator: %s",
    "是": "Yes",
    "否（服务管理需“以管理员身份运行”本启动器）": "No (service management requires running this launcher \"as administrator\")",
    "安装服务（用当前预设）": "Install service (using current preset)",
    "卸载服务": "Uninstall service",
    "启动服务": "Start service",
    "停止服务": "Stop service",
    "开机启动：已启用": "Start-on-login: enabled",
    "开机启动：未启用": "Start-on-login: disabled",
    "服务状态：%s": "Service status: %s",
    "未发现运行中的 dsh 进程。": "No running dsh processes found.",
    "请先在列表里选中一个 dsh 进程。": "Please select a dsh process in the list first.",
    "强制停止以下 dsh 进程（含其子进程）？\nPID: ": "Force stop the following dsh processes (including children)?\nPID: ",
    "部分进程停止失败：\n": "Some processes failed to stop:\n",
    "已强制停止选中的 dsh 进程。": "Force-stopped the selected dsh processes.",
    "启用开机启动失败：\n": "Failed to enable start-on-login:\n",
    "已启用开机启动：登录 Windows 后自动启动预设“": "Start-on-login enabled: after Windows login, auto-launch preset \"",
    "如需取消，点“关闭开机启动”。": "To cancel, click \"Disable start-on-login\".",
    "已关闭开机启动。": "Start-on-login disabled.",
    "服务管理需要管理员权限。\n请关闭本启动器，右键“以管理员身份运行”后重试。": "Service management requires administrator rights.\nClose this launcher, right-click and \"Run as administrator\", then retry.",
    "服务已安装并设为开机自动启动。\n可用“启动/停止服务”按钮控制。\n\n": "Service installed and set to auto-start.\nUse the Start/Stop service buttons to control it.\n\n",
    "安装服务失败：\n": "Failed to install service:\n",
    "服务已卸载。": "Service uninstalled.",
    "卸载服务失败：\n": "Failed to uninstall service:\n",
    "服务已": "Service ",
    "服务": "service",
    "失败：\n": " failed:\n",
    "搜索：": "Search: ",
    "来源：": "Source: ",
    "状态：": "Status: ",
    "排序：": "Sort: ",
    "重新扫描": "Rescan",
    "点“启用”列切换，保存后生成到该预设的自定义 patch；双击某行查看说明/发布页": "Click the \"Enabled\" column to toggle; saving writes a custom patch for the preset; double-click a row to view info/release page",
    "批量（仅当前显示项）：": "Bulk (visible items only): ",
    "全部启用": "Enable all",
    "全部禁用": "Disable all",
    "仅看已禁用": "Only disabled",
    "仅看已启用": "Only enabled",
    "全部插件": "All plugins",
    "启用": "Enable",
    "插件 ID": "Plugin ID",
    "插件说明": "Plugin description",
    "未选择插件": "No plugin selected",
    "（点击链接打开发布页 / README）": "(click the link to open the release page / README)",
    "编辑说明/链接…": "Edit info/link…",
    "恢复自动获取": "Restore auto-fetch",
    "配置名：": "Config name: ",
    "保存为长期配置并用于当前预设": "Save as persistent config for current preset",
    "（无说明）": "(no description)",
    "  （文件不存在）": "  (file missing)",
    " - 插件配置": " - plugin config",
    "已刷新，发现 ": "Refreshed, found ",
    " 个 profile。": " profiles.",
    "请先选择一个预设。": "Please select a preset first.",
    "端口必须是 1-65535 的数字，或留空（默认），或 auto。": "Port must be a number 1-65535, blank (default), or auto.",
    "默认端口（3080）": "Default port (3080)",
    "固定端口 ": "Fixed port ",
    "是否自动换一个空闲端口启动？\n": "Switch to an auto free port to start?\n",
    "· 是(Y)：换端口启动（推荐）\n": "· Yes(Y): switch port and start (recommended)\n",
    "· 否(N)：取消本次启动": "· No(N): cancel this launch",
    "已保存：": "Saved: ",
    "\n预设“": "\nPreset \"",
    "”的端口设置已持久化。": "\" port setting saved.",
    "选择 patch 文件": "Select patch file",
    "所有文件": "All files",
    "该 patch 文件不存在。": "This patch file does not exist.",
    "保存说明失败：\n": "Failed to save info:\n",
    "当前筛选条件下没有显示的插件，无可操作项。": "No plugins visible under current filters; nothing to act on.",
    "禁用": "Disable",
    "已将当前显示的 ": "Set all ",
    " 个插件全部设为": " visible plugins to ",
    "隐藏的插件未改动；改动已自动保存。": "Hidden plugins were not changed; changes were saved automatically.",
    "显示 ": "Show ",
    " 个插件/功能": " plugins/features",
    " 启用 / ✗ ": " enabled / ✗ ",
    " 禁用）": " disabled)",
    "来源包：": "Source package: ",
    "当前：": "Current: ",
    "（暂无描述，可点下方按钮自行补充）": "(no description yet, use the button below to add)",
    "（暂无发布页链接，可点下方按钮补充）": "(no release link yet, use the button below to add)",
    "该插件没有可用发布页链接。": "This plugin has no release link.",
    "请先选择一个插件。": "Please select a plugin first.",
    "编辑说明 - ": "Edit info - ",
    "描述：": "Description: ",
    "发布页 / README 链接：": "Release page / README link: ",
    "（留空并保存可恢复自动获取的值）": "(leave blank and save to restore the auto-fetched value)",
    "说明已保存。": "Info saved.",
    "保存": "Save",
    "# 由 DSH Web 配置启动器生成 —— 插件启用/禁用配置\n": "# Generated by DSH Web Launcher -- plugin enable/disable config\n",
    "# 配置名：": "# Config name: ",
    "    生成时间：": "    Generated: ",
    "# 勾选状态见下方 disabled：false=启用，true=禁用\n": "# See disabled below: false=enabled, true=disabled\n",
    "保存配置失败：\n": "Failed to save config:\n",
    "配置“": "Config \"",
    "”已保存并长期存储：\n": "\" saved and stored persistently:\n",
    "\n\n已挂到预设“": "\n\nAttached to preset \"",
    "”，下次启动自动叠加。": "\", auto-applied on next launch.",
    "新建预设": "New preset",
    "新预设": "New preset",
    "复制预设": "Duplicate preset",
    " - 副本": " - copy",
    "至少保留一个预设。": "Keep at least one preset.",
    "确定删除预设“": "Delete preset \"",
    "”？（不会删除 patch 文件）": "\"? (patch files will not be deleted)",
    "名称：": "Name: ",
    "名称": "Name",
    "说明：": "Description: ",
    "请填写名称。": "Please enter a name.",
    "无法打开文件：\n": "Cannot open file:\n",
    "无法打开链接：\n": "Cannot open link:\n",
    "未在 PATH 中找到 dsh 命令。\n请确认 DSH CLI 已安装并加入 PATH，或从能运行 dsh 的终端启动本工具。": "dsh not found on PATH.\nMake sure the DSH CLI is installed and on PATH, or start this tool from a terminal where dsh works.",
    "当前 PATH 中的 dsh 是桌面版包装器，不支持自定义端口 / 不打开浏览器选项。\n": "The dsh on PATH is the desktop wrapper and does not support custom ports / no-open-browser options.\n",
    "这些设置可能被忽略。建议安装真实的 DSH CLI 并放在 PATH 靠前位置。": "These settings may be ignored. Install the real DSH CLI and put it earlier on PATH.",
    "端口 ": "Port ",
    " 已被占用（可能已有 dsh 实例在跑）。\n\n": " is already in use (a dsh instance may be running).\n\n",
    "· 是(Y)：换一个自动空闲端口启动\n": "· Yes(Y): use an auto free port instead\n",
    "· 否(N)：仍用该端口启动（可能失败）\n": "· No(N): still use this port (may fail)\n",
    "· 取消：不启动": "· Cancel: do not launch",
    "以下 patch 未找到，仍要继续吗？\n\n": "The following patches were not found. Continue anyway?\n\n",
    "\n\n原样传给 dsh 可能导致启动失败。": "\n\nPassing them as-is to dsh may cause launch failure.",
    "PowerShell窗口": "PowerShell window",
    "独立控制台": "Separate console",
    "，端口 ": ", port ",
    "（默认 3080）": "(default 3080)",
    "已在新 PowerShell 窗口启动 DSH Web": "DSH Web launched in a new PowerShell window",
    "窗口会保持打开，可查看日志；关闭该窗口即停止这个 dsh 实例。": "The window stays open for logs; closing it stops this dsh instance.",
    "已启动 DSH Web 会话": "DSH Web session launched",
    "。\n请查看新打开的控制台/浏览器窗口。\n\n": ".\nCheck the newly opened console/browser window.\n\n",
    "若没看到浏览器或怀疑启动失败，请在上方勾选“用可见 PowerShell 窗口启动”后重试，以查看具体错误。": "If no browser appeared or launch seems to have failed, check \"Launch in a visible PowerShell window\" above and retry to see the error.",
    "启动失败：\n": "Launch failed:\n",
    "    来源 Profile：": "    Source Profile: ",
    "# 生成命令：": "# Generated by: ",
    "# 生成时间：": "# Generated at: ",
    "# 由 DSH Web 配置启动器生成的四层配置快照\n": "# Four-layer config snapshot generated by DSH Web Launcher\n",
    "# 说明：本文件作为 --patch 覆盖层叠加；在 dsh Web UI 的改动只影响本实例，不写回 web 默认配置。\n": "# Note: this file is stacked as a --patch overlay; changes in the dsh Web UI affect only this instance and are not written back to the web default config.\n",
    "# 起始层：": "# Starting layer: ",
    "　Bundle/Profile/Home 会抓取当前快照存到 configs/ 作为 --patch 叠加；\n　选 Patch 则不预置，只以 Profile 当前配置为基础。": "  All four layers capture config into configs/ and add it as a --patch overlay;\n  Patch uses the Profile's current config as the starting point.",
    "无法读取配置快照。": "Could not read the config snapshot.",
    "生成配置快照失败：\n": "Failed to generate config snapshot:\n",
    "起始配置层：": "Starting config layer: ",
    "未在 PATH 中找到 dsh 命令。": "dsh command not found in PATH.",
    "关闭窗口时隐藏到系统托盘（取消则直接退出程序）": "Hide to system tray on close (uncheck to quit directly)",
    "恢复窗口 (&R)": "Restore window (&R)",
    "退出 (&Q)": "Quit (&Q)",
    "”及其生成的配置文件？（不影响系统内置 web/desktop 等 profile）":
        "” and its generated config files? (built-in web/desktop profiles are not affected)",
    "将删除：": "Will delete:",
    "删除配置文件失败：\n": "Failed to delete config file:\n",
    "确定": "OK",
    "取消": "Cancel",
    "使用现有 Profile": "Use existing Profile",
    "新建独立 Profile（与 web/desktop 完全隔离）": "Create isolated Profile (separate from web/desktop)",
    "新 Profile 名称：": "New Profile name:",
    "模板来源：": "Template:",
    "起始配置层（详见下方说明）：": "Starting config layer (see details below):",
    "说明：新建的 Profile 拥有独立的 node_modules 与配置目录，与 web/desktop 互不干扰。":
        "Note: a new Profile has its own node_modules and config directory, isolated from web/desktop.",
    "请填写新 Profile 名称。": "Enter a name for the new Profile.",
    "该名称与内置 profile 冲突，请换一个。": "That name conflicts with a built-in profile; pick another.",
    "Profile 名只能包含字母、数字、下划线和连字符。":
        "Profile names may only contain letters, digits, underscores and hyphens.",
    "该 Profile 已存在，为避免覆盖已有配置，请换一个名称。":
        "That Profile already exists; pick another name to avoid overwriting existing config.",
    "创建独立 Profile 失败：\n": "Failed to create isolated Profile:\n",
    "创建独立 Profile 失败。": "Failed to create isolated Profile.",
    "Profile 创建后未找到 package.json。": "package.json not found after Profile creation.",
    "已创建独立 Profile：": "Created isolated Profile: ",
    "版本": "Version",
    "可更新": "Update",
    "更新选中插件": "Update selected plugin",
    "重启选中进程": "Restart selected process",
    "重启会先强制停止选中的 dsh 进程（含其子进程），再按原命令行重新启动。继续？":
        "Restart will force-stop the selected dsh process (and its children), then relaunch it with the original command line. Continue?",
    "部分进程重启失败：\n": "Some processes failed to restart:\n",
    "已重启选中的 dsh 进程。": "Restarted the selected dsh process.",
    "命令行为空，无法重启": "Empty command line, cannot restart",
    "已按原命令行重新启动": "Relaunched with the original command line",
    "来源包：": "Package: ",
    "当前：": "Current: ",
    "该插件没有可更新的 npm 包名（来源为 bundle/自定义）。":
        "This plugin has no updatable npm package (source is bundle/custom).",
    "找不到真实 dsh CLI，无法更新插件。": "Real dsh CLI not found; cannot update plugin.",
    "更新命令将在新窗口执行：\n": "The update command will run in a new window:\n",
    "继续？": "Continue?",
    "版本：": "Version: ",
    "可更新：": "Update available: ",
}

EN_DICT.update({
    "起始层无效。": "Invalid starting layer.",
    "配置文件已创建。": "Config file created.",
    "配置文件已存在。": "Config file already exists.",
    "重命名配置文件失败：\n": "Failed to rename config file:\n",
    "刷新": "Refresh",
    "不使用 patch 启动（命令仅 dsh --profile，不生成配置快照）":
        "Launch without any patch (command is only `dsh --profile`, no snapshot generated)",
    "启动命令预览": "Launch command preview",
    "<新Profile>": "<new-profile>",
    "预设名称已存在，请换一个。": "A preset with this name already exists; pick another.",
    "同时删除独立 Profile：": "Also delete isolated Profile: ",
    "删除独立 Profile 失败：\n": "Failed to delete isolated Profile:\n",
    "系统内置 profile 不允许删除。": "Built-in profiles cannot be deleted.",
    "＋ 新建": "+ New",
    "新建配置快照": "New config snapshot",
    "重命名": "Rename",
    "打开文件": "Open file",
    " 配置整理 ": " Config Organizer ",
    "按四层维度整理 configs/ 下的配置文件。可新建、重命名、删除、打开。":
        "Organize config files in configs/ by the four layers. Create, rename, delete and open.",
    "维度 / 文件": "Layer / File",
    "起始层": "Starting layer",
    "配置名": "Config name",
    "文件": "File",
    "被引用的预设": "Referenced by presets",
    "来源 Profile：": "Source Profile: ",
    "已生成：": "Created: ",
    "确定删除配置文件": "Delete config file ",
    "仍被这些预设引用：": "Still referenced by these presets: ",
    "请先选中一个配置文件。": "Please select a config file first.",
    "配置文件不存在。": "Config file does not exist.",
    "新配置名称：": "New config name: ",
    "配置文件已重命名。": "Config file renamed.",
    "配置文件已删除。": "Config file deleted.",
    "（无）": "(none)",
    "该 Profile 仍被这些预设引用：": "This Profile is still referenced by presets: ",
    "确定删除独立 Profile：": "Delete isolated Profile: ",
    "独立 Profile 已删除。": "Isolated Profile deleted.",
    "独立 Profile 不支持在此改名。": "Isolated Profiles cannot be renamed here.",
    "本启动器创建": "Created by launcher",
    "外部创建": "Created externally",
    "独立 Profile": "Isolated Profile",
    " 关于 ": " About ",
    "版本 v3.0  ·  作者：Bi": "Version v3.0  ·  Author: Bi",
    "微信号：": "WeChat ID: ",
    "制作时间：2026-11-29\n\n": "Built: 2026-11-29\n\n",
    "软件说明：本启动器为 DSH Web 提供图形化管理：选择/新建预设配置、按 dsh 四层机制生成配置快照、勾选启用或禁用插件与功能、管理独立 Profile、查看运行中的 dsh 进程并支持重启、开机启动与 Windows 服务注册、系统托盘常驻、中英文界面切换。\n\n": "Description: This launcher provides GUI management for DSH Web: select/create preset configs, generate config snapshots by dsh four-layer mechanism, toggle plugins/features, manage isolated Profiles, view and restart running dsh processes, autostart and Windows service registration, system tray, and zh/en UI switching.\n\n",
    "所有额外配置均保存在软件目录 configs/ 下，通过 --patch 叠加，绝不修改 dsh 默认的 web/desktop 配置。\n\n": "All extra configs are saved under the software folder configs/ and applied via --patch; dsh default web/desktop configs are never modified.\n\n",
    "GitHub 地址：": "GitHub: ",
    "吾爱破解：": "52pojie: ",
    "复制": "Copy",
    "已复制到剪贴板。": "Copied to clipboard.",
})

EN_DICT.update({
    "    本文件层：": "    File layer: ",
    "# 说明：本文件仅含该层条目，与其它层文件以多个 --patch 依次叠加；在 dsh Web UI 的改动只影响本实例。\n": "# Note: this file contains only this layer entries; layers stack via multiple --patch in order; dsh Web UI changes affect only this instance.\n",
})
EN_DICT.update({
    "独立 Profile 的插件开关已写入该 profile 自身配置，启动命令无需 --patch。": "Plugin toggles saved into this profile's own config; no --patch needed.",
    "独立 Profile 未更改任何插件开关。": "No plugin toggles changed for this profile.",
    "写入 profile 配置失败：\n": "Failed to write profile config:\n",
    "仅独立 profile（非 web/desktop 等内置）支持直接写入 profile 配置。": "Only independent profiles (not built-in web/desktop) support direct profile config.",
    "已写入 ": "Saved ",
    " 项。": " item(s).",
    "点“启用”列切换：独立 profile 直接写入自身配置；内置 profile 保存为自定义 patch；双击查看说明/发布页": "Click the Enabled column to toggle: independent profiles write directly to their own config; built-in profiles save as a custom patch; double-click a row for details/homepage",
})
def T(text: str) -> str:
    """Translate a display string. Chinese keys are identity in zh mode."""
    if LANG == "en":
        return EN_DICT.get(text, text)
    return text

def set_language(lang: str) -> None:
    """Switch interface language and persist to settings.json."""
    global LANG, APP_TITLE
    LANG = "en" if lang == "en" else "zh"
    APP_TITLE = T("DSH Web 配置启动器")
    s = load_settings()
    s["language"] = LANG
    save_settings(s)

# 逻辑键（中文，参与比较）与界面显示文本的双向映射。
# 下拉框在英文模式下显示英文，但内部变量仍保存中文键，保证筛选/排序判断不变。
_KEY_EN = {
    "全部": "All", "仅启用": "Enabled only", "仅禁用": "Disabled only",
    "来源包": "Package", "来源": "Source", "状态": "Status", "ID": "ID",
    "自定义": "Custom", "用户 patch": "User patch", "bundle": "bundle",
}
_KEY_EN_REV = {v: k for k, v in _KEY_EN.items()}

def disp_key(key: str) -> str:
    """按当前语言把逻辑键转成界面显示文本。"""
    return _KEY_EN.get(key, key) if LANG == "en" else key

def key_from_disp(disp: str) -> str:
    """把界面显示文本还原为逻辑键（中文）。"""
    return _KEY_EN_REV.get(disp, disp) if LANG == "en" else disp

STATUS_KEYS = ["全部", "仅启用", "仅禁用"]
SORT_KEYS = ["ID", "来源包", "来源", "状态"]

def disp_options(keys) -> list:
    return [disp_key(k) for k in keys]


# ----------------------------- 四层配置快照 -----------------------------
# dsh 的配置树从空根按四层叠加（优先级低→高）：
#   ① Bundle 层：profile 的 dsh.profile.bundles 中各 bundle 自带的 patch
#   ② Profile 层：<profile>/cordis.patch.yml（用户对该 profile 的定制）
#   ③ Home 层：  $DSH_HOME/cordis.patch.yml（机器级，覆盖所有 profile）
#   ④ Patch 层： 命令行 --patch 覆盖层（本次启动的临时/长期覆盖，优先级最高）
# 这里把「从哪一层开始设置」实现为：用 `dsh --dump-*` 抓取该层为止的“累积快照”，
# 原样存到 configs/ 作为 --patch 覆盖层。这样新预设以选定层的配置为基础，
# 之后在 dsh Web UI 里的改动只作用于这个独立实例，不写回 web 默认 profile。
LAYER_KEYS = ["bundle", "profile", "home", "patch"]
LAYER_EN = {"bundle": "Bundle", "profile": "Profile", "home": "Home", "patch": "Patch"}
LAYER_ZH = {"bundle": "Bundle（插件自带）", "profile": "Profile（用户配置）",
            "home": "Home（机器级）", "patch": "Patch（覆盖层）"}

def layer_display(key: str) -> str:
    """按当前语言返回层的显示名。"""
    if LANG == "en":
        return LAYER_EN.get(key, key)
    return LAYER_ZH.get(key, key)

def _parse_dump_to_patch(text: str) -> str:
    """把 dsh --dump-config 输出清理成可作为 --patch 叠加的文件内容。

    dump 的输出是分层的 YAML 条目（每层用 `# == <来源>` 注释分隔），条目本身
    形如 `- id: ...` / `  config: ...`，与 patch 格式一致；保留 `!!js` 标签
    （dsh 的 loader 能识别）。这里仅去掉重复的层注释标题，保留全部条目。
    """
    out = []
    for line in text.splitlines():
        if line.startswith("# == "):
            continue
        out.append(line)
    return "\n".join(out).strip() + "\n"

def dump_layer_snapshot(profile: str, layer: str) -> Tuple[str, str]:
    """抓取从起始层开始的累积配置快照，返回 (patch文本, 使用的命令行)。

    layer:
      bundle  -> --dump-default-config （仅 Bundle 层，无用户/home/--patch）
      profile -> --dump-config         （Bundle + Profile 层）
      home    -> --dump-config         （Bundle + Profile + Home 层）
      patch   -> --dump-config         （以当前 Profile 现状为起点，抓成真实快照挂 --patch）
    """
    dsh_exe, _ = find_dsh()
    if not dsh_exe:
        raise RuntimeError(T("未在 PATH 中找到 dsh 命令。"))
    flag = "--dump-default-config" if layer == "bundle" else "--dump-config"
    cmd = [dsh_exe, "--profile", profile, flag]
    proc = subprocess.run(cmd, cwd=HERE, capture_output=True,
                          encoding="utf-8", errors="replace", timeout=90)
    # dsh 的 patch 警告走 stderr，不影响 dump 内容；仅当 stdout 为空才报错。
    if not proc.stdout or not proc.stdout.strip():
        raise RuntimeError((proc.stderr or "").strip()[-500:] or T("无法读取配置快照。"))
    return _parse_dump_to_patch(proc.stdout), subprocess.list2cmdline(cmd)

def save_layer_snapshot(name: str, profile: str, layer: str) -> str:
    """把选定层的快照存到 configs/，返回相对 HERE 的路径。"""
    safe = re.sub(r"[^\w\u4e00-\u9fff-]+", "_", name).strip("_") or "config"
    path = os.path.join(PATCH_DIR, safe + ".yml")
    text, cmdline = dump_layer_snapshot(profile, layer)
    comment = (
        T("# 由 DSH Web 配置启动器生成的四层配置快照\n")
        + f"{T('# 起始层：')}{LAYER_ZH.get(layer, layer)}{T('    来源 Profile：')}{profile}\n"
        + f"{T('# 生成命令：')}{cmdline}\n"
        + f"{T('# 生成时间：')}{datetime.now():%Y-%m-%d %H:%M:%S}\n"
        + T("# 说明：本文件作为 --patch 覆盖层叠加；在 dsh Web UI 的改动只影响本实例，不写回 web 默认配置。\n")
    )
    # 去掉快照里已有的注释头，保留条目
    body = "\n".join(ln for ln in text.splitlines() if not ln.startswith("#"))
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(comment + "\n" + body.strip() + "\n")
    return os.path.relpath(path, HERE)

def split_dump_layers(text: str, profile: str) -> Dict[str, str]:
    """把 --dump-config 输出按 dsh 四层来源拆成 {bundle,profile,home,patch} 四段。
    层注释 `# == X` 无 patched by → bundle；`patched by <profile>/cordis.patch.yml`
    → profile；`patched by $DSH_HOME/cordis.patch.yml` → home；其余 bundle 互 patch → bundle。
    """
    buckets: Dict[str, List[str]] = {k: [] for k in LAYER_KEYS}
    cur = "bundle"
    prof_yml = os.path.normcase(os.path.join(DSH_HOME, "profiles", profile, "cordis.patch.yml"))
    home_yml = os.path.normcase(os.path.join(DSH_HOME, "cordis.patch.yml"))
    for line in text.splitlines():
        if line.startswith("# == "):
            m = re.search(r"patched by\s+(.+?)\s*$", line)
            if not m:
                cur = "bundle"
            else:
                src = os.path.normcase(m.group(1).strip())
                if src == home_yml:
                    cur = "home"
                elif src == prof_yml or ("cordis.patch.yml" in src and "profiles" in src):
                    cur = "profile"
                else:
                    cur = "bundle"
            continue
        buckets[cur].append(line)
    return {k: "\n".join(v).strip() for k, v in buckets.items()}


def save_layer_snapshots(name: str, profile: str, layer: str) -> List[str]:
    """按起始层生成 dsh 四层独立快照文件，返回相对 HERE 的路径列表。
    起始层决定叠加到哪一层：bundle→[bundle]；profile→[bundle,profile]；
    home→[bundle,profile,home]；patch→四层全挂。空层自动跳过。
    每个文件只含对应层的条目，用多个 --patch 按 argv 顺序叠加（优先级递增）。
    """
    if layer not in LAYER_KEYS:
        layer = "patch"
    dsh_exe, _ = find_dsh()
    if not dsh_exe:
        raise RuntimeError(T("未在 PATH 中找到 dsh 命令。"))
    cmd = [dsh_exe, "--profile", profile, "--dump-config"]
    proc = subprocess.run(cmd, cwd=HERE, capture_output=True,
                          encoding="utf-8", errors="replace", timeout=90)
    text = proc.stdout or ""
    if not text.strip():
        raise RuntimeError((proc.stderr or "").strip()[-500:] or T("无法读取配置快照。"))
    layers = split_dump_layers(text, profile)
    order = LAYER_KEYS[:LAYER_KEYS.index(layer) + 1]
    safe = re.sub(r"[^\w\u4e00-\u9fff-]+", "_", name).strip("_") or "config"
    out: List[str] = []
    cmdline = subprocess.list2cmdline(cmd)
    for lk in order:
        body = layers.get(lk, "")
        if not body.strip():
            continue
        path = os.path.join(PATCH_DIR, safe + "_" + lk + ".yml")
        comment = (
            T("# 由 DSH Web 配置启动器生成的四层配置快照\n")
            + f"{T('# 起始层：')}{LAYER_ZH.get(layer, layer)}{T('    本文件层：')}{LAYER_ZH.get(lk, lk)}{T('    来源 Profile：')}{profile}\n"
            + f"{T('# 生成命令：')}{cmdline}\n"
            + f"{T('# 生成时间：')}{datetime.now():%Y-%m-%d %H:%M:%S}\n"
            + T("# 说明：本文件仅含该层条目，与其它层文件以多个 --patch 依次叠加；在 dsh Web UI 的改动只影响本实例。\n")
        )
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(comment + "\n" + body + "\n")
        out.append(os.path.relpath(path, HERE))
    return out
SHIPPED_PROFILE_NAMES = {"web", "acp", "headless", "sdk", "sdk-minimal", "desktop"}
PROFILE_TEMPLATE_NAMES = ["web", "acp", "headless", "sdk", "sdk-minimal"]

LAYER_HELP_ZH = (
    "Bundle（插件自带）：各插件包自带的默认配置，最底层，不可直接改。\n"
    "Profile（用户配置）：当前 Profile 的 cordis.patch.yml，你在 dsh 网页里改的长期设置主要存这里。\n"
    "Home（机器级）：$DSH_HOME/cordis.patch.yml，对本机所有 Profile 生效，优先级更高。\n"
    "Patch（覆盖层）：以当前 Profile 现状为起点抓成快照，最灵活，等同于“从我现在这套配置开始改”。\n"
    "影响：四层都会把对应配置抓成快照存到 configs/ 并作为 --patch 叠加到启动命令；快照里的插件即为该预设可见的插件。"
)
LAYER_HELP_EN = (
    "Bundle (shipped): default config shipped inside each plugin package; the lowest layer, read-only.\n"
    "Profile (user): the current Profile's cordis.patch.yml; most long-term settings you change in the dsh web UI live here.\n"
    "Home (machine): $DSH_HOME/cordis.patch.yml; applies to every Profile on this machine and has higher priority.\n"
    "Patch (overlay): captures the current Profile as-is; most flexible, like 'start from my current setup'.\n"
    "Effect: all four layers capture config into configs/ and add it as a --patch overlay; plugins in the snapshot are the ones visible to this preset."
)

def layer_help() -> str:
    return LAYER_HELP_EN if LANG == "en" else LAYER_HELP_ZH

def _clone_profile_bundles(src_profile: str, dst_dir: str) -> bool:
    """把来源 profile 的 bundle 列表复制到新 profile 的 package.json。

    dsh 的 --from-default-profile web 只给 2 个基础 bundle（dsh-base + dsh-web-app），
    并不包含用户在 web 里已安装的插件。若来源 profile 真实存在，则克隆它的完整
    bundle 列表，使新 profile 直接继承用户已装插件（首启自动安装，可选择开关）。
    """
    try:
        src_pkg = os.path.join(DSH_HOME, "profiles", src_profile, "package.json")
        dst_pkg = os.path.join(dst_dir, "package.json")
        if not os.path.isfile(src_pkg) or not os.path.isfile(dst_pkg):
            return False
        with open(src_pkg, "r", encoding="utf-8") as f:
            src = json.load(f)
        with open(dst_pkg, "r", encoding="utf-8") as f:
            dst = json.load(f)
        bundles = src.get("dsh", {}).get("profile", {}).get("bundles")
        if bundles is None:
            bundles = src.get("dsh.profile.bundles")
        if not bundles:
            return False
        if "dsh" in dst and isinstance(dst["dsh"], dict) and "profile" in dst["dsh"]:
            dst["dsh"]["profile"]["bundles"] = bundles
        else:
            dst["dsh.profile.bundles"] = bundles
        with open(dst_pkg, "w", encoding="utf-8") as f:
            json.dump(dst, f, ensure_ascii=False, indent=2)
        return True
    except Exception:  # noqa: BLE001
        return False


def _clone_profile_dependencies(src_profile: str, dst_dir: str) -> bool:
    """把来源 profile 的 dependencies 声明克隆到独立 profile 的 package.json。

    dsh 插件管理器按 package.json 的 dependencies 判断“已安装插件”，而
    --from-default-profile 只克隆 bundle 列表、不写 dependencies，导致独立
    profile 在 dsh Web UI 插件页看不到用户插件，也无法开关。这里把来源的
    dependencies 原样克隆过来；node_modules 已由 junction 共享，不会重复安装。
    """
    try:
        src_pkg = os.path.join(DSH_HOME, "profiles", src_profile, "package.json")
        dst_pkg = os.path.join(dst_dir, "package.json")
        if not os.path.isfile(src_pkg) or not os.path.isfile(dst_pkg):
            return False
        with open(src_pkg, "r", encoding="utf-8") as f:
            src = json.load(f)
        with open(dst_pkg, "r", encoding="utf-8") as f:
            dst = json.load(f)
        deps = src.get("dependencies")
        if not isinstance(deps, dict) or not deps:
            return False
        if dst.get("dependencies") == deps:
            return False
        dst["dependencies"] = deps
        with open(dst_pkg, "w", encoding="utf-8") as f:
            json.dump(dst, f, ensure_ascii=False, indent=2)
        return True
    except Exception:  # noqa: BLE001
        return False


def _is_reparse_point(path: str) -> bool:
    """判断路径是否为 Windows 重新解析点（junction / symlink）。"""
    try:
        if os.name != "nt":
            return os.path.islink(path)
        attrs = ctypes.windll.kernel32.GetFileAttributesW(ctypes.c_wchar_p(path))
        return attrs != -1 and bool(attrs & 0x400)  # FILE_ATTRIBUTE_REPARSE_POINT
    except Exception:  # noqa: BLE001
        return False


def _copy_profile_node_modules(src_profile: str, dst_dir: str) -> bool:
    """物理复制来源 profile 的 node_modules 到独立 profile（不再用 junction）。

    ⚠️ 隔离关键：junction 让独立 profile 与 web 指向同一物理目录，任何在独立
    profile 里的插件安装/卸载/更新都会直接改写 web 的 node_modules，污染默认
    web 实例。为保证 web 稳定，这里改为真实复制——每个独立 profile 拥有自己的
    node_modules 副本，插件改动只落在本 profile 内，与 web 互不影响。
    旧版已经建了 junction 的，先 os.rmdir 摘掉链接（不删目标内容）再复制实体。
    失败（无来源、无权限、空间不足）时静默返回 False，不影响 profile 创建。
    """
    try:
        src_nm = os.path.join(DSH_HOME, "profiles", src_profile, "node_modules")
        dst_nm = os.path.join(dst_dir, "node_modules")
        if not os.path.isdir(src_nm):
            return False
        if _is_reparse_point(dst_nm):
            # 旧 junction：只摘链接，绝不删目标（web）里的文件
            os.rmdir(dst_nm)
        if os.path.exists(dst_nm):
            return False
        shutil.copytree(src_nm, dst_nm, symlinks=False)
        return os.path.isdir(dst_nm) and not _is_reparse_point(dst_nm)
    except Exception:  # noqa: BLE001
        return False


# 兼容旧调用点：名字保留，实现已改为物理复制。
_link_profile_node_modules = _copy_profile_node_modules


def ensure_profile_plugin_access(profile: str) -> bool:
    """启动前确保独立 profile 能加载已装插件。

    对「本启动器创建、克隆了 web bundle 列表」的独立 profile：若它没有
    node_modules，dsh 会把全部 bundle 判为 cannot resolve 并跳过，导致插件不可见。
    此时从 web 物理复制一份 node_modules 给它（独立副本，与 web 隔离，插件改动
    不会污染 web）。若发现旧版留下的 junction，先摘链接再换成实体副本。
    系统内置 profile（web/desktop/rescue/acp/sdk…）一律不碰。
    """
    low = (profile or "").strip().lower()
    if not low or low in SHIPPED_PROFILE_NAMES or low == "rescue":
        return False
    pd = os.path.join(DSH_HOME, "profiles", profile)
    nm = os.path.join(pd, "node_modules")
    if not os.path.isdir(pd):
        return False
    # 只处理含 package.json 且确实克隆了 bundle 的独立 profile
    if not os.path.isfile(os.path.join(pd, "package.json")):
        return False
    # 旧版新建的独立 profile 没有 dependencies 声明 → dsh UI 插件页看不到插件，补克隆。
    _clone_profile_dependencies("web", pd)
    # 旧版留下的 junction：换成实体副本，避免插件改动污染 web。
    if _is_reparse_point(nm):
        return _copy_profile_node_modules("web", pd)
    if os.path.exists(nm):
        return False
    return _copy_profile_node_modules("web", pd)


def create_isolated_profile(name: str, template: str) -> Tuple[bool, str]:
    """用 --from-default-profile 一次性创建独立 Profile；绝不覆盖已存在目录。"""
    name = (name or "").strip()
    if not name:
        return False, T("请填写新 Profile 名称。")
    if name.lower() in SHIPPED_PROFILE_NAMES:
        return False, T("该名称与内置 profile 冲突，请换一个。")
    if not re.fullmatch(r"[A-Za-z0-9_-]+", name):
        return False, T("Profile 名只能包含字母、数字、下划线和连字符。")
    profile_dir = os.path.join(DSH_HOME, "profiles", name)
    if os.path.isdir(profile_dir):
        return False, T("该 Profile 已存在，为避免覆盖已有配置，请换一个名称。")
    dsh_exe, _ = find_dsh()
    if not dsh_exe:
        return False, T("未在 PATH 中找到 dsh 命令。")
    cmd = [dsh_exe, "--profile", name, "--from-default-profile", template or "web", "--dump-config"]
    try:
        proc = subprocess.run(cmd, cwd=HERE, capture_output=True,
                              encoding="utf-8", errors="replace", timeout=90)
    except Exception as exc:  # noqa: BLE001
        return False, f"{T('创建独立 Profile 失败：\n')}{exc}"
    if proc.returncode != 0:
        return False, (proc.stderr or proc.stdout or T("创建独立 Profile 失败。")).strip()[-500:]
    if not os.path.isfile(os.path.join(profile_dir, "package.json")):
        return False, T("Profile 创建后未找到 package.json。")
    # 打上“本启动器创建”标记，便于日后识别/清理（删除时仅保护内置 profile）。
    try:
        with open(os.path.join(profile_dir, "dsh-launcher-created.json"), "w", encoding="utf-8") as mh:
            json.dump({"createdBy": "DSH Web 配置启动器", "createdAt": datetime.now().isoformat()},
                      mh, ensure_ascii=False, indent=2)
    except Exception:  # noqa: BLE001
        pass
    # 继承来源 profile（如 web）当前已安装的插件：克隆其 bundle 列表与 dependencies 声明。
    _clone_profile_bundles(template or "web", profile_dir)
    _clone_profile_dependencies(template or "web", profile_dir)
    # 物理复制来源 profile 的已装插件：否则克隆的 bundle 会因缺少依赖被 dsh
    # 全部跳过（cannot resolve profile bundle）。用独立副本而非 junction，确保
    # 新实例里的插件安装/卸载不会污染 web 默认实例。
    _copy_profile_node_modules(template or "web", profile_dir)
    return True, ""


def delete_isolated_profile(name: str) -> Tuple[bool, str]:
    """删除独立 Profile 目录；系统内置 profile 一律拒绝，避免误伤。"""
    name = (name or "").strip()
    if not name:
        return True, ""
    low = name.lower()
    if low in SHIPPED_PROFILE_NAMES or low == "rescue":
        return False, T("系统内置 profile 不允许删除。")
    pdir = os.path.join(DSH_HOME, "profiles", name)
    if not os.path.isdir(pdir):
        return True, ""
    try:
        shutil.rmtree(pdir)
        return True, ""
    except Exception as exc:  # noqa: BLE001
        return False, str(exc)


def config_layer_of(path: str) -> str:
    """从配置文件头部注释判断其起始层（bundle/profile/home/patch）。"""
    try:
        with open(path, "r", encoding="utf-8") as fh:
            head = "".join(fh.readline() for _ in range(8))
    except Exception:  # noqa: BLE001
        return "patch"
    for key, zh in LAYER_ZH.items():
        if zh in head:
            return key
    return "patch"



def is_independent_profile(profile_name: str) -> bool:
    """是否为本启动器创建、可安全写入自身 cordis.patch.yml 的独立 profile。"""
    name = (profile_name or "").strip()
    if not name or name.lower() in SHIPPED_PROFILE_NAMES or name.lower() == "rescue":
        return False
    pdir = os.path.join(DSH_HOME, "profiles", name)
    return os.path.isfile(os.path.join(pdir, "dsh-launcher-created.json"))


def save_plugins_to_profile(profile_name: str,
                            changes: Dict[str, Tuple[bool, str]]) -> Tuple[int, str]:
    """把插件开关增量合并进独立 profile 自身的 cordis.patch.yml。

    changes: {plugin_id: (enabled, package_name)}。只写状态真正变化的条目，
    并在保留原有 config/注释的前提下修改或追加 disabled 行。
    返回 (写入条数, 错误信息)；非独立 profile 直接返回 (0, 提示)。
    """
    if not is_independent_profile(profile_name):
        return 0, T("仅独立 profile（非 web/desktop 等内置）支持直接写入 profile 配置。")
    if not changes:
        return 0, ""
    pdir = os.path.join(DSH_HOME, "profiles", profile_name)
    path = os.path.join(pdir, "cordis.patch.yml")
    try:
        if os.path.isfile(path):
            with open(path, "r", encoding="utf-8-sig") as fh:
                lines = fh.read().replace("\r\n", "\n").split("\n")
        else:
            lines = [
                "# Your patch layer for this dsh profile, applied after every bundle layer:",
                "# a top-level YAML array of loader patch entries (id-targeted config",
                "# overrides, disables, and insert lists; `!!js` expressions allowed).",
            ]
        # dsh 初始化 profile 时会写入一行 "[]" 空数组占位；如果在其后追加
        # "- id:" 条目，就形成非法 YAML（完整文档 "[]" 后不能再接数组条目），
        # 导致 dsh 启动报 "end of the stream or a document separator is expected"。
        # 这里在建立行索引之前统一移除该占位行，保证写回的是合法顶层数组。
        lines = [ln for ln in lines if ln.strip() != "[]"]
        # 建立顶层条目块索引
        starts = []
        for i, line in enumerate(lines):
            if line.startswith("- id:"):
                pid = line[5:].strip().strip("'\"")
                starts.append((i, pid))
        blocks = {}
        for j, (idx, pid) in enumerate(starts):
            end = starts[j + 1][0] if j + 1 < len(starts) else len(lines)
            blocks[pid] = (idx, end)

        edits = []   # (start, end, replacement lines)
        appends = []
        for pid, (enabled, package) in changes.items():
            disabled_line = "  disabled: " + ("false" if enabled else "true")
            if pid in blocks:
                s, e = blocks[pid]
                found = False
                for k in range(s + 1, e):
                    if re.match(r"^  disabled:\s*", lines[k]):
                        edits.append((k, k + 1, [disabled_line]))
                        found = True
                        break
                if not found:
                    edits.append((s + 1, s + 1, [disabled_line]))
            else:
                appends.append("- id: " + pid)
                if package:
                    appends.append("  name: " + json.dumps(package, ensure_ascii=False))
                appends.append(disabled_line)

        for s, e, repl in sorted(edits, key=lambda x: x[0], reverse=True):
            lines[s:e] = repl
        if appends:
            while lines and not lines[-1].strip():
                lines.pop()
            lines.extend(appends)
        os.makedirs(pdir, exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="") as fh:
            fh.write("\n".join(lines) + "\n")
        return len(changes), ""
    except Exception as exc:  # noqa: BLE001
        return 0, str(exc)


APP_TITLE = T("DSH Web 配置启动器")
HERE = os.path.dirname(os.path.abspath(__file__))
# dsh 的对话会话按「启动时的 cwd」分目录存放（~/.dsh/sessions/<cwd编码>）。
# 启动器若用自身子目录作 cwd，就看不到桌面版 web 在上级目录产生的会话。
# 因此统一用上级目录作为 dsh 进程的工作目录，使两种启动方式共享同一会话库。
LAUNCH_CWD = os.path.dirname(HERE)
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
    # 是否用可见的 PowerShell 窗口启动（窗口保持打开，便于查看日志/手动关闭）。
    show_console: bool = False
    # 四层配置的起始层：bundle/profile/home/patch。patch 表示不预置快照，
    # 其余层在新建预设时抓取累积快照存到 configs/ 作为 --patch 覆盖层。
    base_layer: str = "patch"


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
    version: str = ""              # 本地已安装版本（来自包 package.json）
    latest_version: str = ""       # dsh-market 发现缓存里的最新版本（可能为空/过期）
    display_name: str = ""         # 中文显示名（来自 locale/zh.json 的 meta.title）


# ----------------------------- 通用工具 -----------------------------
def patch_ref_display(raw: str) -> str:
    base = os.path.basename(raw.rstrip("/\\"))
    return base if base else raw


def _pkg_display_name(pkg: str, profile_name: str = "web") -> str:
    """从包的 locale/zh.json 里取中文显示名（meta.title）；没有则返回空串。"""
    if not pkg:
        return ""
    pdir = _npm_pkg_dir(pkg, profile_name) or _npm_pkg_dir(pkg, "web")
    if not pdir:
        return ""
    for loc in ("locale/zh.json", "locale/zh-CN.json", "locales/zh.json"):
        lf = os.path.join(pdir, *loc.split("/"))
        if os.path.isfile(lf):
            try:
                with open(lf, "r", encoding="utf-8-sig") as fh:
                    data = json.load(fh)
                meta = data.get("meta", data)
                title = str((meta.get("title") if isinstance(meta, dict) else "") or "").strip()
                if title and any("\u4e00" <= ch <= "\u9fff" for ch in title):
                    return title
            except Exception:  # noqa: BLE001
                pass
    return ""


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


def _is_electron_shim(path: str) -> bool:
    """判断 dsh 启动器是不是 Electron 桌面包装器。

    这类包装器把命令转发给 dsh-desktop-host，不支持 --port / --no-open，
    会让启动器的多实例端口设置静默失效，必须优先避开。
    """
    try:
        with open(path, "r", encoding="utf-8", errors="ignore") as fh:
            head = fh.read(4096).lower()
        return ("dsh-desktop-host" in head or "electron_run_as_node" in head
                or "deepseek harness.exe" in head)
    except Exception:  # noqa: BLE001
        return False


def find_dsh() -> tuple:
    """返回 (dsh 路径, 是否 Electron 包装器)。优先返回真实的 npm CLI。

    背景：DeepSeek Harness 桌面版把 Electron 包装器 dsh.cmd 放在 PATH 首位，
    它只支持 web 默认端口、且无法加载用户已装插件（bundle 与桌面版不同）。
    真实 CLI 在 fnm 的 node-versions/<ver>/installation/dsh.cmd，动态发现它。
    """
    # 1) 先按 PATH 顺序找，跳过 Electron 包装器
    try:
        out = subprocess.run(["where", "dsh"], capture_output=True, text=True, timeout=5).stdout
        for line in out.splitlines():
            p = line.strip()
            if not p or not os.path.isfile(p):
                continue
            if not _is_electron_shim(p):
                return os.path.abspath(p), False
    except Exception:  # noqa: BLE001
        pass
    # 2) PATH 里只有包装器：在 fnm 的 node-versions 下找真实 CLI（支持多版本）
    try:
        fnm_root = os.path.join(os.environ.get("APPDATA", ""), "fnm", "node-versions")
        if os.path.isdir(fnm_root):
            cands = []
            for ver in os.listdir(fnm_root):
                p = os.path.join(fnm_root, ver, "installation", "dsh.cmd")
                if os.path.isfile(p) and not _is_electron_shim(p):
                    cands.append(p)
            if cands:
                # 版本降序取最新的
                cands.sort(reverse=True)
                return os.path.abspath(cands[0]), False
    except Exception:  # noqa: BLE001
        pass
    # 3) 兜底：PATH 第一个（可能是包装器）
    raw = shutil.which("dsh")
    return (os.path.abspath(raw), True) if raw else (None, False)


def ps_quote(value: Any) -> str:
    """把参数安全地包成 PowerShell 单引号字符串（内部单引号翻倍）。"""
    return "'" + str(value).replace("'", "''") + "'"


# ----------------------------- 进程 / 开机启动 / 服务 -----------------------------
SERVICE_NAME = "DshWebLauncher"
SERVICE_CONFIG = os.path.join(HERE, "service-config.json")
SETTINGS_FILE = os.path.join(HERE, "settings.json")
AUTOSTART_BAT = os.path.join(HERE, "dsh-autostart.bat")
AUTOSTART_CONFIG = os.path.join(HERE, "autostart-config.json")


def is_admin() -> bool:
    """当前进程是否具有管理员权限（服务注册/卸载需要）。"""
    if sys.platform != "win32":
        return False
    try:
        import ctypes
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:  # noqa: BLE001
        return False


def _run_ps(script: str, timeout: int = 30) -> Tuple[int, str, str]:
    """执行一段 PowerShell，返回 (returncode, stdout, stderr)。"""
    if sys.platform != "win32":
        return 1, "", T("仅 Windows 支持此功能")
    cmd = ["powershell", "-NoProfile", "-NonInteractive", "-Command", script]
    try:
        # PowerShell 在本机输出 UTF-8；text=True 会用系统 locale（GBK）解码，
        # 命令行里一旦含中文路径就抛 UnicodeDecodeError，导致扫描结果为空。
        r = subprocess.run(cmd, capture_output=True, encoding="utf-8", errors="replace", timeout=timeout)
        return r.returncode, r.stdout, r.stderr
    except subprocess.TimeoutExpired:
        return 1, "", T("查询超时")
    except Exception as exc:  # noqa: BLE001
        return 1, "", str(exc)


def list_dsh_processes() -> List[Dict[str, Any]]:
    """枚举运行中的 dsh 相关进程。

    按命令行匹配 dsh 入口（bin.js 真实 CLI / cli.js 桌面包装器 / dsh-desktop-host），
    不限于进程名——桌面版 dsh 的进程名是「DeepSeek Harness.exe」而非 node.exe。
    附带其监听端口、profile、启动时间。全部在一段 PowerShell 里完成，避免逐进程慢查询。
    """
    ps = r"""
$ErrorActionPreference = 'SilentlyContinue'
$procs = Get-CimInstance Win32_Process
$out = @()
foreach ($p in $procs) {
  $cl = [string]$p.CommandLine
  if ([string]::IsNullOrEmpty($cl)) { continue }
  $isDsh = ($cl -match '[\\/]dsh[\\/]lib[\\/]bin\.js') -or
           ($cl -match '[\\/]dsh[\\/]lib[\\/]cli\.js') -or
           ($cl -match 'dsh-desktop-host[\\/]lib[\\/]cli\.js') -or
           ($cl -match 'dsh-bin\.js') -or
           (($cl -match '\bdsh\b') -and ($cl -match 'bin\.js|cli\.js'))
  if (-not $isDsh) { continue }
  $ports = @(Get-NetTCPConnection -State Listen -OwningProcess $p.ProcessId | Select-Object -ExpandProperty LocalPort)
  $prof = ''
  if ($cl -match '--profile[= ]+"?([^\s"]+)') { $prof = $Matches[1] }
  elseif ($cl -match 'bin\.js\s+([a-zA-Z0-9_-]+)') { $prof = $Matches[1] }
  $out += [pscustomobject]@{
    Pid = $p.ProcessId; Name = [string]$p.Name; Profile = $prof; Ports = ($ports -join ',');
    Cmd = $cl; Created = ([string]$p.CreationDate)
  }
}
$out | ConvertTo-Json -Compress
"""
    rc, out, err = _run_ps(ps, timeout=40)
    if rc != 0 or not out.strip():
        return []
    try:
        data = json.loads(out)
    except Exception:  # noqa: BLE001
        return []
    if isinstance(data, dict):
        data = [data]
    return [d for d in data if isinstance(d, dict)]


def kill_process_tree(pid: int) -> Tuple[bool, str]:
    """强制终止进程及其整棵子进程树（dsh 会派生 runner 子进程，必须 /T）。"""
    try:
        pid = int(pid)
    except (ValueError, TypeError):
        return False, T("无效 PID")
    rc, out, err = _run_ps(f"taskkill /PID {pid} /T /F 2>&1", timeout=15)
    return rc == 0, (out + err).strip()


def restart_process(cmdline: str) -> Tuple[bool, str]:
    """按原命令行重新启动一个 dsh 进程（新开独立控制台窗口，不阻塞启动器）。"""
    if not cmdline or not cmdline.strip():
        return False, T("命令行为空，无法重启")
    try:
        # 用 cmd /c start 以原命令行拉起，保持与原启动方式一致（独立窗口）。
        subprocess.Popen(
            ["cmd", "/c", "start", "", cmdline],
            cwd=HERE,
            creationflags=subprocess.CREATE_NEW_CONSOLE,
        )
        return True, T("已按原命令行重新启动")
    except Exception as exc:  # noqa: BLE001
        return False, str(exc)


def startup_dir() -> str:
    appdata = os.environ.get("APPDATA") or os.path.join(os.path.expanduser("~"), "AppData", "Roaming")
    return os.path.join(appdata, "Microsoft", "Windows", "Start Menu", "Programs", "Startup")


def load_settings() -> Dict[str, Any]:
    if os.path.isfile(SETTINGS_FILE):
        try:
            with open(SETTINGS_FILE, "r", encoding="utf-8-sig") as fh:
                data = json.load(fh)
            if isinstance(data, dict):
                return data
        except Exception:  # noqa: BLE001
            pass
    return {}


def save_settings(settings: Dict[str, Any]) -> None:
    try:
        with open(SETTINGS_FILE, "w", encoding="utf-8") as fh:
            json.dump(settings, fh, ensure_ascii=False, indent=2)
    except Exception as exc:  # noqa: BLE001
        raise RuntimeError(f"{T('保存设置失败：')}{exc}")


_settings = load_settings() if os.path.isfile(SETTINGS_FILE) else {}
LANG = "en" if _settings.get("language") == "en" else "zh"
APP_TITLE = T("DSH Web 配置启动器")  # 根据持久化的语言重算标题

def enable_autostart(preset_name: str, port: str = "", no_open: bool = True) -> None:
    """写入「启动」文件夹的 bat，实现登录 Windows 后自动启动指定预设的 dsh。

    开机启动直接跑 dsh（不打开 GUI），默认不弹浏览器；参数为启动时刻快照，
    改预设设置后需重新点一次「启用」以刷新。
    """
    if sys.platform != "win32":
        raise RuntimeError(T("仅 Windows 支持开机启动"))
    script = os.path.join(HERE, "dsh_web_launcher.py")
    pyexe = sys.executable
    use_py = bool(shutil.which("py")) and "pythonw" not in pyexe.lower()
    runner = "py -3" if use_py else f'"{pyexe}"'
    # 预设名/端口含中文或空格，直接写 bat 会被代码页破坏；改由 UTF-8 JSON 传参。
    with open(AUTOSTART_CONFIG, "w", encoding="utf-8") as fh:
        json.dump({"preset": preset_name, "port": port, "no_open": bool(no_open)}, fh,
                  ensure_ascii=False)
    content = (
        "@echo off\r\n"
        f'cd /d "{HERE}"\r\n'
        f'{runner} "{script}" --autostart-config "{AUTOSTART_CONFIG}"\r\n'
    )
    with open(AUTOSTART_BAT, "w", encoding="ascii", errors="ignore") as fh:
        fh.write(content)
    # 在「启动」文件夹放一个调用上面 bat 的短 bat，避免中文路径/文件名问题
    link = os.path.join(startup_dir(), "dsh-autostart.bat")
    link_content = f'@echo off\r\ncall "{AUTOSTART_BAT}"\r\n'
    with open(link, "w", encoding="ascii", errors="ignore") as fh:
        fh.write(link_content)


def disable_autostart() -> None:
    link = os.path.join(startup_dir(), "dsh-autostart.bat")
    for path in (link, AUTOSTART_BAT, AUTOSTART_CONFIG):
        try:
            if os.path.isfile(path):
                os.remove(path)
        except Exception:  # noqa: BLE001
            pass


def autostart_enabled() -> bool:
    return os.path.isfile(os.path.join(startup_dir(), "dsh-autostart.bat"))


def service_status() -> str:
    """查询 Windows 服务状态，返回简短中文字符串。"""
    if sys.platform != "win32":
        return T("仅 Windows 支持")
    rc, out, err = _run_ps(f"sc.exe query {SERVICE_NAME} 2>&1", timeout=15)
    text = (out + err).lower()
    if "state" in text:
        for state in ("running", "stopped", "start_pending", "stop_pending"):
            if state in text:
                return state
        return "已安装"
    if "does not exist" in text or "1060" in text or "不存在" in text:
        return T("未安装")
    return T("未知")


def _service_py_available() -> bool:
    try:
        import win32serviceutil  # noqa: F401
        return True
    except Exception:  # noqa: BLE001
        return False


def service_install(profile: str, port: str = "", no_open: bool = True) -> Tuple[bool, str]:
    """写服务配置并以 --startup auto 安装服务（调用方需确保管理员权限）。"""
    wrapper = os.path.join(HERE, "dsh_service.py")
    if not os.path.isfile(wrapper):
        return False, T("缺少 dsh_service.py 服务包装脚本")
    if not _service_py_available():
        return False, T("缺少 pywin32，请先运行：py -3 -m pip install pywin32")
    cfg = {"profile": profile, "port": port, "no_open": no_open,
           "dsh": find_dsh()[0], "cwd": HERE}
    try:
        with open(SERVICE_CONFIG, "w", encoding="utf-8") as fh:
            json.dump(cfg, fh, ensure_ascii=False, indent=2)
    except Exception as exc:  # noqa: BLE001
        return False, f"{T('写服务配置失败：')}{exc}"
    pyexe = sys.executable
    rc, out, err = _run_ps(f'& "{pyexe}" "{wrapper}" --startup auto install 2>&1', timeout=30)
    ok = rc == 0 or "already installed" in (out + err).lower() or "已安装" in (out + err)
    return ok, (out + err).strip()[:1000]


def service_remove() -> Tuple[bool, str]:
    wrapper = os.path.join(HERE, "dsh_service.py")
    if not _service_py_available():
        return False, T("缺少 pywin32，请先运行：py -3 -m pip install pywin32")
    rc, out, err = _run_ps(f'& "{sys.executable}" "{wrapper}" remove 2>&1', timeout=30)
    return rc == 0, (out + err).strip()[:1000]


def service_control(action: str) -> Tuple[bool, str]:
    """start / stop 服务。"""
    if action not in ("start", "stop"):
        return False, T("无效操作")
    rc, out, err = _run_ps(f"sc.exe {action} {SERVICE_NAME} 2>&1", timeout=30)
    text = (out + err).strip()
    ok = rc == 0 or ("1062" in text) or ("1060" in text) or ("already" in text.lower())
    return ok, text[:1000]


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
        return [], [f"{T('读取 ')}{path}{T(' 失败: ')}{exc}"]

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
            messagebox.showwarning(APP_TITLE, f"{T('预设文件读取失败，使用内置默认：\n')}{PRESETS_FILE}\n\n{exc}")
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
            show_console=bool(item.get("show_console", False)),
            base_layer=str(item.get("base_layer", "patch") or "patch"),
        ))
    return result or default_presets()


def default_presets() -> List[Preset]:
    return [
        Preset("Web 默认配置", T("使用 web profile 的原始配置，不叠加任何 patch。"), "web", []),
        Preset("救援 profile", T("用 rescue profile 启动，适合排错。"), "rescue", []),
    ]


def save_presets(presets: List[Preset]) -> None:
    data = {
        "presets": [
            {"name": p.name, "description": p.description, "profile": p.profile,
             "patches": p.patches, "port": p.port, "no_open": p.no_open,
             "show_console": p.show_console, "base_layer": p.base_layer}
            for p in presets
        ]
    }
    try:
        with open(PRESETS_FILE, "w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False, indent=2)
    except Exception as exc:  # noqa: BLE001
        messagebox.showerror(APP_TITLE, f"{T('保存预设失败：\n')}{exc}")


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


def _pkg_meta(pkg_json: str) -> Tuple[str, str, str]:
    """从 package.json 读取 (description, homepage, version)。"""
    desc = home = version = ""
    try:
        with open(pkg_json, "r", encoding="utf-8-sig") as fh:
            data = json.load(fh)
        version = str(data.get("version", "") or "").strip()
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
    return desc, home, version


def _npm_pkg_dir(name: str, profile_name: str = "web") -> Optional[str]:
    """把 npm 包名解析到指定 profile 的 node_modules 下的目录。"""
    if not name:
        return None
    base = os.path.join(DSH_HOME, "profiles", profile_name, "node_modules")
    return os.path.join(base, *name.split("/"))


def _market_versions(profile_name: str = "web") -> Dict[str, str]:
    """从 dsh-market 发现缓存读取 {包名: 最新版本}；文件不存在或格式异常时返回空。

    缓存路径：~/.dsh/profiles/<profile>/.dsh-market/discovery-compatibility-v1.json
    结构：{"entries": {包名: {"facts": {"version": "x"}}}}
    注意：缓存版本可能比本地旧，调用方仅把它当作“可能可更新”的提示。
    """
    result: Dict[str, str] = {}
    cache = os.path.join(DSH_HOME, "profiles", profile_name, ".dsh-market",
                         "discovery-compatibility-v1.json")
    if not os.path.isfile(cache):
        return result
    try:
        with open(cache, "r", encoding="utf-8-sig") as fh:
            data = json.load(fh)
        entries = data.get("entries", {}) if isinstance(data, dict) else {}
        for name, info in (entries.items() if isinstance(entries, dict) else []):
            if not isinstance(info, dict):
                continue
            facts = info.get("facts", {})
            ver = facts.get("version", "") if isinstance(facts, dict) else ""
            if ver:
                result[name] = str(ver)
    except Exception:  # noqa: BLE001
        pass
    return result


def _version_tuple(v: str) -> Tuple[int, ...]:
    """把 0.1.2 / 1.2.3-beta.1 之类版本拆成可比较的整数元组。"""
    nums = re.findall(r"\d+", v or "")
    return tuple(int(n) for n in nums) if nums else ()


def _update_label(p: PluginInfo) -> str:
    """返回版本列旁的“可更新”提示：有更近版本→“旧→新”，否则空。"""
    if not p.latest_version or not p.version:
        return ""
    if _version_tuple(p.latest_version) > _version_tuple(p.version):
        return f"{p.version}→{p.latest_version}"
    return ""


def _plugins_from_dump(profile_name: str, extra_patches: List[str]) -> List[PluginInfo]:
    """用 `dsh --dump-config` 抓取实际生效配置，解析出全部插件条目。

    新建的独立 profile 只含 2 个基础 bundle，其 node_modules 为空且基础 bundle
    的 patch 里没有显式 id，按文件扫描会漏掉所有插件。dsh 自身启动时会加载全部
    bundle 插件（dump 输出里可见 200+ 个 `- id:`），因此以 dump 为权威兜底源。
    """
    dsh_exe, _ = find_dsh()
    if not dsh_exe:
        return []
    cmd = [dsh_exe, "--profile", profile_name]
    for raw in extra_patches:
        p = resolve_patch(raw)
        if p:
            cmd += ["--patch", p]
    cmd += ["--dump-config"]
    try:
        proc = subprocess.run(cmd, cwd=HERE, capture_output=True,
                              encoding="utf-8", errors="replace", timeout=90)
    except Exception:  # noqa: BLE001
        return []
    market = _market_versions(profile_name) or _market_versions("web")
    found: Dict[str, Dict[str, Any]] = {}
    cur: Optional[Dict[str, Any]] = None
    for line in (proc.stdout or "").splitlines():
        if line.startswith("- id:"):
            pid = line[5:].strip().strip("'\"")
            cur = {"id": pid, "name": "", "disabled": False}
            if re.match(r"^[A-Za-z0-9_-]+$", pid):
                found[pid] = cur
            else:
                cur = None
        elif cur is not None:
            if line.startswith("  name:"):
                cur["name"] = line.split(":", 1)[1].strip().strip("'\"")
            elif re.match(r"^  disabled:\s*true\s*$", line):
                cur["disabled"] = True
            # `disabled: !!js '...'` 是运行时条件，按启用处理，与 parse_patch 一致。
    result: List[PluginInfo] = []
    for pid, info in found.items():
        pkg = info["name"]
        desc = home = version = ""
        if pkg:
            pdir = _npm_pkg_dir(pkg, profile_name) or _npm_pkg_dir(pkg, "web")
            if pdir:
                desc, home, version = _pkg_meta(os.path.join(pdir, "package.json"))
        result.append(PluginInfo(pid, pkg, desc, home, not info["disabled"],
                                 "bundle", version, market.get(pkg, ""),
                                 _pkg_display_name(pkg, profile_name)))
    return result


def scan_plugins(profile: ProfileInfo, extra_patches: List[str]) -> List[PluginInfo]:
    """扫描 profile 的 bundle 声明与 patch，形成插件清单 + 当前开关状态。"""
    plugins: Dict[str, PluginInfo] = {}

    # 1) 从 bundle 的 cordis.patch.yml 提取 id + 包元数据
    dsh_root = os.environ.get("DSH_INSTALL_ROOT", "")
    if not dsh_root:
        npm_root = os.environ.get("APPDATA", "")
        candidate = os.path.join(npm_root, "fnm") if npm_root else ""
        # 用 shutil.which 回溯 dsh.cmd 所在 node 安装的 node_modules
        which, _electron = find_dsh()
        if which:
            d = os.path.dirname(os.path.realpath(which))
            cand = os.path.join(d, "..", "node_modules")
            if os.path.isdir(cand):
                dsh_root = os.path.abspath(cand)
        if not dsh_root and candidate and os.path.isdir(candidate):
            dsh_root = candidate
    # 当前 profile 自己的 node_modules 优先（独立 profile 的包装在自己目录下），
    # 其次 web profile（bundle 包常共享），最后 dsh 安装根目录。
    search_roots = [
        os.path.join(DSH_HOME, "profiles", profile.name, "node_modules"),
        os.path.join(DSH_HOME, "profiles", "web", "node_modules"),
    ]
    if dsh_root:
        search_roots.append(dsh_root)

    market = _market_versions(profile.name)
    if not market:
        market = _market_versions("web")
    for bundle in profile.bundles:
        pdir = None
        for root in search_roots:
            cand = os.path.join(root, *bundle.split("/"))
            if os.path.isdir(cand):
                pdir = cand
                break
        if not pdir:
            continue
        desc, home, version = _pkg_meta(os.path.join(pdir, "package.json"))
        latest = market.get(bundle, "")
        disp = _pkg_display_name(bundle, profile.name)
        # 不同 bundle 的 patch 文件名不同：cordis.patch.yml / dsh.bundle.patch.yml 等
        ids: List[str] = []
        for patch_name in ("cordis.patch.yml", "dsh.bundle.patch.yml", "dsh.bundle.yml"):
            patch_file = os.path.join(pdir, patch_name)
            if os.path.isfile(patch_file):
                entries, _ = parse_patch(patch_file)
                ids += [e["id"] for e in entries
                        if e.get("id") and re.match(r"^[A-Za-z0-9_-]+$", e["id"])]
        for pid in ids:
            plugins.setdefault(pid, PluginInfo(pid, bundle, desc, home, True, "bundle", version, latest, disp))

    # 1b) 兜底：若按 bundle 文件没扫到任何插件（新建独立 profile 常见），
    # 以 dsh --dump-config 的实际生效配置为准补齐插件清单。
    if not plugins:
        plugins = {p.pid: p for p in _plugins_from_dump(profile.name, extra_patches)}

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
                version = ""
                if pkg:
                    pdir = _npm_pkg_dir(pkg, profile.name) or _npm_pkg_dir(pkg, "web")
                    if pdir:
                        desc, home, version = _pkg_meta(os.path.join(pdir, "package.json"))
                plugins[pid] = PluginInfo(pid, pkg, desc, home, True, "自定义", version,
                                          market.get(pkg, ""), _pkg_display_name(pkg, profile.name))
            if e.get("disabled") is not None:
                plugins[pid].enabled = not e["disabled"]
                plugins[pid].source = "自定义" if pf not in patch_files[:2] else "用户 patch"

    return sorted(plugins.values(), key=lambda p: (p.source != "bundle", p.pid))


# ----------------------------- GUI -----------------------------

# ----------------------------- 系统托盘 -----------------------------
def _make_ico_from_png(png_path: str, ico_path: str) -> bool:
    """把 PNG 包装成 Vista+ 可用的 ICO（纯标准库，无第三方依赖）。"""
    try:
        import struct
        with open(png_path, "rb") as f:
            data = f.read()
        if data[:8] != b"\x89PNG\r\n\x1a\n":
            return False
        # ICONDIR(6) + ICONDIRENTRY(16) + PNG；Vista+ 支持 PNG 内嵌
        header = struct.pack("<HHH", 0, 1, 1)
        entry = struct.pack("<BBBBHHII", 32, 32, 0, 0, 1, 32, len(data), 22)
        with open(ico_path, "wb") as f:
            f.write(header + entry + data)
        return True
    except Exception:  # noqa: BLE001
        return False


class TrayIcon:
    """零第三方依赖的系统托盘图标（ctypes + pywin32）。

    Windows 通过 Shell_NotifyIcon 注册图标；用一个消息窗口接收左键/右键事件：
      左键双击 -> 恢复窗口；右键 -> 弹出菜单（恢复 / 退出）。
    若 pywin32 不可用，available=False，调用方直接退出即可。
    """
    def __init__(self, app: "LauncherApp", ico_path: str = "") -> None:
        self.app = app
        self.ico_path = ico_path
        self.hwnd = None
        self.created = False
        self.available = win32gui is not None
        self._wm_tray = win32con.WM_USER + 101 if self.available else 0
        self._menu_restore = T("恢复窗口 (&R)")
        self._menu_quit = T("退出 (&Q)")

    def _wndproc(self, hwnd: int, msg: int, wparam: int, lparam: int) -> int:
        if msg == self._wm_tray:
            # lparam 低字节为鼠标/通知事件
            ev = lparam & 0xFFFF
            if ev in (win32con.WM_LBUTTONUP, win32con.WM_LBUTTONDBLCLK):
                self.app._restore_from_tray()
            elif ev == win32con.WM_RBUTTONUP:
                self._show_menu()
            return 0
        if msg == win32con.WM_DESTROY:
            return 0
        # 交给默认处理
        try:
            return win32gui.DefWindowProc(hwnd, msg, wparam, lparam)
        except Exception:  # noqa: BLE001
            return 0

    def _show_menu(self) -> None:
        try:
            menu = win32gui.CreatePopupMenu()
            win32gui.AppendMenu(menu, win32con.MF_STRING, 1, T("恢复窗口 (&R)"))
            win32gui.AppendMenu(menu, win32con.MF_STRING, 2, T("退出 (&Q)"))
            x, y = win32gui.GetCursorPos()
            try:
                win32gui.SetForegroundWindow(self.hwnd)
            except Exception:  # noqa: BLE001
                pass
            cmd = win32gui.TrackPopupMenu(menu, win32con.TPM_RETURNCMD, x, y, 0, self.hwnd, None)
            win32gui.DestroyMenu(menu)
            if cmd == 1:
                self.app._restore_from_tray()
            elif cmd == 2:
                self.app._quit_app()
        except Exception:  # noqa: BLE001
            pass

    def create(self) -> bool:
        if not self.available or self.created:
            return self.created
        try:
            wc = win32gui.WNDCLASS()
            wc.hInstance = win32api.GetModuleHandle(None)
            wc.lpszClassName = "DSHLauncherTrayWnd"
            wc.lpfnWndProc = self._wndproc
            try:
                win32gui.RegisterClass(wc)
            except Exception:  # noqa: BLE001
                pass  # 类已注册
            self.hwnd = win32gui.CreateWindow(
                "DSHLauncherTrayWnd", "DSH Launcher Tray", 0,
                0, 0, 0, 0, win32con.HWND_MESSAGE, 0, wc.hInstance, None)

            # NOTIFYICONDATAW（Win7+ 完整结构）
            class NID(ctypes.Structure):
                _fields_ = [
                    ("cbSize", wintypes.DWORD), ("hWnd", wintypes.HWND),
                    ("uID", wintypes.UINT), ("uFlags", wintypes.UINT),
                    ("uCallbackMessage", wintypes.UINT), ("hIcon", wintypes.HICON),
                    ("szTip", wintypes.WCHAR * 128), ("dwState", wintypes.DWORD),
                    ("dwStateMask", wintypes.DWORD), ("szInfo", wintypes.WCHAR * 256),
                    ("uVersion", wintypes.UINT), ("szInfoTitle", wintypes.WCHAR * 64),
                    ("dwInfoFlags", wintypes.DWORD),
                    ("guidItem", ctypes.c_byte * 16), ("hBalloonIcon", wintypes.HICON),
                ]
            self._nid = NID()
            self._nid.cbSize = ctypes.sizeof(NID)
            self._nid.hWnd = self.hwnd
            self._nid.uID = 1
            self._nid.uFlags = 0x1 | 0x2 | 0x4  # NIF_MESSAGE | NIF_ICON | NIF_TIP
            self._nid.uCallbackMessage = self._wm_tray
            if self.ico_path and os.path.isfile(self.ico_path):
                try:
                    self._nid.hIcon = win32gui.LoadImage(
                        0, self.ico_path, win32con.IMAGE_ICON, 16, 16, win32con.LR_LOADFROMFILE)
                except Exception:  # noqa: BLE001
                    self._nid.hIcon = win32gui.LoadIcon(0, win32con.IDI_APPLICATION)
            else:
                self._nid.hIcon = win32gui.LoadIcon(0, win32con.IDI_APPLICATION)
            self._nid.szTip = APP_TITLE[:127]
            self._shell_notify = ctypes.windll.shell32.Shell_NotifyIconW
            self._shell_notify(0, ctypes.byref(self._nid))  # NIM_ADD
            self.created = True
            return True
        except Exception as exc:  # noqa: BLE001
            print("tray create failed:", exc)
            return False

    def remove(self) -> None:
        if not self.created:
            return
        try:
            self._shell_notify(2, ctypes.byref(self._nid))  # NIM_DELETE
            win32gui.DestroyWindow(self.hwnd)
        except Exception:  # noqa: BLE001
            pass
        self.created = False

    def pump(self) -> None:
        """在 tkinter 的 after 回调中泵送 Windows 消息（不要另起线程）。"""
        if self.created and win32gui is not None:
            try:
                win32gui.PumpWaitingMessages()
            except Exception:  # noqa: BLE001
                pass


class LauncherApp(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title(APP_TITLE)
        self.geometry("1180x820")
        self.minsize(900, 640)

        self.presets = load_presets()
        self.profiles = discover_profiles()
        self.profile_overrides: Dict[str, str] = {}
        self.selected_index = tk.IntVar(value=0)
        self.launch_after_save = False
        self._real_indices: List[int] = list(range(len(self.presets)))
        self._meta_override = self._load_meta_override()  # pid -> {description, homepage}
        # 窗口左上角图标：由太阳logo.png 生成 ICO（纯标准库，运行时生成）
        png_path = os.path.join(HERE, "太阳logo.png")
        ico_path = os.path.join(HERE, "太阳logo.ico")
        if os.path.isfile(png_path):
            _make_ico_from_png(png_path, ico_path)
        self._ico_path = ico_path if os.path.isfile(ico_path) else ""
        if self._ico_path:
            try:
                self.iconbitmap(self._ico_path)
            except Exception:  # noqa: BLE001
                pass
        self.tray = TrayIcon(self, self._ico_path)
        s = load_settings()
        self.close_to_tray_var = tk.BooleanVar(value=bool(s.get("close_to_tray", True)))
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self._after_tray = None
        self._schedule_tray_pump()

        self._build_style()
        self._build_ui()
        if hasattr(self, "autostart_status_var"):
            self._refresh_status()
        self._populate_list()
        if self.preset_listbox.size():
            self.preset_listbox.selection_set(0)
            self._on_select()

    # ---- 系统托盘 / 关闭行为 ----
    def _schedule_tray_pump(self) -> None:
        if self.tray.available:
            self._after_tray = self.after(80, self._pump_tray)

    def _pump_tray(self) -> None:
        self.tray.pump()
        try:
            self._after_tray = self.after(80, self._pump_tray)
        except tk.TclError:
            pass

    def _restore_from_tray(self) -> None:
        try:
            self.deiconify()
            self.lift()
            self.attributes("-topmost", True)
            self.after(200, lambda: self.attributes("-topmost", False))
            self.focus_force()
        except tk.TclError:
            pass

    def _on_close(self) -> None:
        # 默认隐藏到托盘；设置里可改为直接退出。
        if self.tray.available and self.close_to_tray_var.get():
            if not self.tray.created and not self.tray.create():
                self._quit_app()
                return
            self.withdraw()
        else:
            self._quit_app()

    def _quit_app(self) -> None:
        self.tray.remove()
        if self._after_tray is not None:
            try:
                self.after_cancel(self._after_tray)
            except Exception:  # noqa: BLE001
                pass
        self.destroy()

    def _on_close_action_change(self) -> None:
        s = load_settings()
        s["close_to_tray"] = bool(self.close_to_tray_var.get())
        save_settings(s)
        if not self.close_to_tray_var.get() and self.tray.created:
            self.tray.remove()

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
        png_path = os.path.join(HERE, "太阳logo.png")
        if os.path.isfile(png_path):
            try:
                self.logo_img = tk.PhotoImage(file=png_path).subsample(4, 4)
                ttk.Label(header, image=self.logo_img).pack(side=tk.LEFT, padx=(0, 8))
            except Exception:  # noqa: BLE001
                pass
        ttk.Label(header, text=T("DSH Web 配置启动器"), style="Title.TLabel").pack(side=tk.LEFT)
        ttk.Label(header, text=T("  选预设 → 调插件 → 一键启动"), style="Sub.TLabel").pack(side=tk.LEFT, pady=(8, 0))
        self.lang_var = tk.StringVar(value="中文" if LANG == "zh" else "English")
        lang_cb = ttk.Combobox(header, textvariable=self.lang_var, values=["中文", "English"],
                               state="readonly", width=9)
        lang_cb.pack(side=tk.RIGHT)
        lang_cb.bind("<<ComboboxSelected>>", self._on_language_change)

        # 主体：左侧预设，右侧 Notebook（启动 / 插件配置）
        paned = ttk.PanedWindow(main, orient=tk.HORIZONTAL)
        paned.pack(fill=tk.BOTH, expand=True)

        left = ttk.Frame(paned, padding=(0, 0, 8, 0))
        paned.add(left, weight=1)
        ttk.Label(left, text=T("预设配置"), style="Section.TLabel").pack(anchor=tk.W, pady=(0, 6))
        sf = ttk.Frame(left)
        sf.pack(fill=tk.X, pady=(0, 6))
        self.search_var = tk.StringVar()
        self.search_entry = ttk.Entry(sf, textvariable=self.search_var)
        self.search_entry.pack(side=tk.LEFT, fill=tk.X, expand=True)
        self.search_entry.bind("<KeyRelease>", lambda _e: self._populate_list())
        ttk.Button(sf, text=T("清除"), width=6, command=self._clear_search).pack(side=tk.LEFT, padx=(4, 0))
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
        lbtn_a = ttk.Frame(lbtn)
        lbtn_a.pack(fill=tk.X)
        ttk.Button(lbtn_a, text=T("＋ 新建"), command=self._new_preset).pack(
            side=tk.LEFT, fill=tk.X, expand=True)
        ttk.Button(lbtn_a, text=T("复制"), command=self._copy_preset).pack(
            side=tk.LEFT, fill=tk.X, expand=True, padx=(4, 0))
        lbtn_b = ttk.Frame(lbtn)
        lbtn_b.pack(fill=tk.X, pady=(4, 0))
        ttk.Button(lbtn_b, text=T("删除"), command=self._delete_preset).pack(
            side=tk.LEFT, fill=tk.X, expand=True)

        right = ttk.Frame(paned, padding=(8, 0, 0, 0))
        paned.add(right, weight=2)
        self.notebook = ttk.Notebook(right)
        self.notebook.pack(fill=tk.BOTH, expand=True)

        # Tab 1：启动
        tab1 = ttk.Frame(self.notebook, padding=10)
        self.notebook.add(tab1, text=T(" 启动 "))
        self._build_launch_tab(tab1)

        # Tab 2：插件与功能
        tab2 = ttk.Frame(self.notebook, padding=10)
        self.notebook.add(tab2, text=T(" 插件与功能配置 "))
        self._build_plugins_tab(tab2)

        # Tab 3：进程与后台（开机启动 / 服务 / 运行中 dsh）
        tab3 = ttk.Frame(self.notebook, padding=10)
        self.notebook.add(tab3, text=T(" 进程与后台 "))
        self._build_manage_tab(tab3)

        # Tab 4：配置整理（按四层维度管理 configs/ 下的文件）
        tab4 = ttk.Frame(self.notebook, padding=10)
        self.notebook.add(tab4, text=T(" 配置整理 "))
        self._build_organizer_tab(tab4)

        # Tab 5：关于（作者/时间/说明/GitHub/吾爱破解）
        tab5 = ttk.Frame(self.notebook, padding=10)
        self.notebook.add(tab5, text=T(" 关于 "))
        self._build_about_tab(tab5)

        # 底部
        actions = ttk.Frame(main)
        actions.pack(fill=tk.X, pady=(10, 0))
        ttk.Label(actions, text=T("提示：启动的是全新独立会话，不影响当前页面。"), style="Sub.TLabel").pack(side=tk.LEFT)
        ttk.Button(actions, text=T("编辑预设文件"), command=self._open_presets_file).pack(side=tk.RIGHT, padx=(6, 0))
        self.launch_btn = ttk.Button(actions, text=T("启动 DSH Web"), style="Accent.TButton", command=self.launch)
        self.launch_btn.pack(side=tk.RIGHT)

    def _build_about_tab(self, parent: ttk.Frame) -> None:
        ttk.Label(parent, text=T("DSH Web 配置启动器"), style="Title.TLabel").pack(anchor=tk.W, pady=(4, 2))
        ttk.Label(parent, text=T("版本 v3.0  ·  作者：Bi"), style="Section.TLabel").pack(anchor=tk.W)
        info = (
            T("制作时间：2026-11-29\n\n")
            + T("软件说明：本启动器为 DSH Web 提供图形化管理：选择/新建预设配置、按 dsh 四层机制生成配置快照、勾选启用或禁用插件与功能、管理独立 Profile、查看运行中的 dsh 进程并支持重启、开机启动与 Windows 服务注册、系统托盘常驻、中英文界面切换。\n\n")
            + T("所有额外配置均保存在软件目录 configs/ 下，通过 --patch 叠加，绝不修改 dsh 默认的 web/desktop 配置。\n\n")
        )
        lbl = ttk.Label(parent, text=info, wraplength=640, justify=tk.LEFT)
        lbl.pack(anchor=tk.W, fill=tk.X, pady=(10, 0))
        links = [
            (T("GitHub 地址："), "https://github.com/etkane/gsh-Launcher-Multi-configuration"),
            (T("吾爱破解："), "https://www.52pojie.cn/thread-2139493-1-1.html"),
            (T("微信号："), "kanebi"),
        ]
        for cap, url in links:
            row = ttk.Frame(parent)
            row.pack(anchor=tk.W, fill=tk.X, pady=(6, 0))
            ttk.Label(row, text=cap).pack(side=tk.LEFT)
            le = ttk.Entry(row, width=70)
            le.insert(0, url)
            le.configure(state="readonly")
            le.pack(side=tk.LEFT, padx=(4, 0))
            ttk.Button(row, text=T("复制"), command=lambda u=url: self._copy_text(u)).pack(side=tk.LEFT, padx=(4, 0))

    def _copy_text(self, text: str) -> None:
        try:
            self.clipboard_clear()
            self.clipboard_append(text)
            messagebox.showinfo(APP_TITLE, T("已复制到剪贴板。"), parent=self)
        except Exception:  # noqa: BLE001
            pass

    def _on_language_change(self, _event: Any = None) -> None:
        """切换界面语言：保存选择、重算标题、重建整个界面。"""
        new_lang = "en" if self.lang_var.get() == "English" else "zh"
        set_language(new_lang)
        self.title(APP_TITLE)
        # 记录要保留的预设/筛选状态
        sel = self._current_preset()
        sel_name = sel.name if sel else None
        for w in list(self.winfo_children()):
            w.destroy()
        self._build_ui()
        if hasattr(self, "autostart_status_var"):
            self._refresh_status()
        self._populate_list()
        if sel_name:
            for i, preset in enumerate(self.presets):
                if preset.name == sel_name and i in getattr(self, "_real_indices", []):
                    pos = self._real_indices.index(i)
                    self.preset_listbox.selection_clear(0, tk.END)
                    self.preset_listbox.selection_set(pos)
                    self._on_select()
                    break
        if not self.preset_listbox.curselection() and self.preset_listbox.size():
            self.preset_listbox.selection_set(0)
            self._on_select()

    def _build_launch_tab(self, parent: ttk.Frame) -> None:
        detail = ttk.LabelFrame(parent, text=T("预设详情"), padding=10)
        detail.pack(fill=tk.X)
        self.name_var = tk.StringVar(value="—")
        ttk.Label(detail, textvariable=self.name_var, font=("Microsoft YaHei UI", 13, "bold")).pack(anchor=tk.W)
        self.desc_var = tk.StringVar(value="")
        ttk.Label(detail, textvariable=self.desc_var, wraplength=640, justify=tk.LEFT).pack(anchor=tk.W, pady=(6, 0))

        cfg = ttk.LabelFrame(parent, text=T("启动配置"), padding=10)
        cfg.pack(fill=tk.BOTH, expand=True, pady=(10, 0))
        row = ttk.Frame(cfg)
        row.pack(fill=tk.X, pady=(0, 8))
        ttk.Label(row, text="Profile：").pack(side=tk.LEFT)
        self.profile_combo = ttk.Combobox(row, state="readonly", width=26)
        self.profile_combo.pack(side=tk.LEFT, padx=(4, 8))
        self.profile_combo.bind("<<ComboboxSelected>>", self._on_profile_change)
        ttk.Button(row, text=T("刷新"), command=self._refresh_profiles).pack(side=tk.LEFT)

        # 多实例端口配置行
        prow = ttk.Frame(cfg)
        prow.pack(fill=tk.X, pady=(0, 8))
        ttk.Label(prow, text=T("端口：")).pack(side=tk.LEFT)
        self.port_var = tk.StringVar(value="")
        self.port_entry = ttk.Entry(prow, textvariable=self.port_var, width=14)
        self.port_entry.pack(side=tk.LEFT, padx=(2, 4))
        self.port_entry.bind("<KeyRelease>", self._on_port_input_change)
        ttk.Button(prow, text=T("保存端口设置"), command=self._save_port_setting).pack(side=tk.LEFT, padx=(0, 6))
        ttk.Button(prow, text=T("恢复默认"), command=self._reset_port).pack(side=tk.LEFT, padx=(0, 6))
        ttk.Button(prow, text=T("自动空闲端口"), command=self._use_auto_port).pack(side=tk.LEFT, padx=(0, 8))
        ttk.Label(prow, text=T("留空=默认；auto=自动；改完点“保存端口设置”"),
                  style="Sub.TLabel").pack(side=tk.LEFT)

        # 启动选项单独一行，避免被端口行的按钮挤出可视区
        orow = ttk.Frame(cfg)
        orow.pack(fill=tk.X, pady=(0, 8))
        self.no_open_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(orow, text=T("不自动打开浏览器窗口"), variable=self.no_open_var,
                        command=self._on_launch_opt_change).pack(side=tk.LEFT, padx=(0, 16))
        self.show_console_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(orow, text=T("用可见 PowerShell 窗口启动（显示日志，窗口保持打开，便于手动关闭）"),
                        variable=self.show_console_var,
                        command=self._on_launch_opt_change).pack(side=tk.LEFT)

        # 关闭窗口行为：默认隐藏到系统托盘，可取消改为直接退出。
        crow = ttk.Frame(cfg)
        crow.pack(fill=tk.X, pady=(0, 8))
        ttk.Checkbutton(crow, text=T("关闭窗口时隐藏到系统托盘（取消则直接退出程序）"),
                        variable=self.close_to_tray_var,
                        command=self._on_close_action_change).pack(side=tk.LEFT)

        ttk.Label(cfg, text=T("叠加的 patch 层（按顺序，后者覆盖前者）：")).pack(anchor=tk.W, pady=(4, 4))
        self.patch_list = tk.Listbox(cfg, font=("Consolas", 9), height=4)
        self.patch_list.pack(fill=tk.X)
        pb = ttk.Frame(cfg)
        pb.pack(fill=tk.X, pady=(4, 8))
        ttk.Button(pb, text=T("添加 patch…"), command=self._add_patch).pack(side=tk.LEFT)
        ttk.Button(pb, text=T("移除选中"), command=self._remove_patch).pack(side=tk.LEFT, padx=(4, 0))
        ttk.Button(pb, text=T("打开选中 patch"), command=self._open_patch).pack(side=tk.LEFT, padx=(4, 0))

        ttk.Label(cfg, text=T("预览命令（只读）：")).pack(anchor=tk.W, pady=(4, 4))
        self.cmd_text = tk.Text(cfg, height=4, font=("Consolas", 9), wrap=tk.WORD,
                                background="#f5f5f5", relief=tk.SOLID, borderwidth=1)
        self.cmd_text.pack(fill=tk.BOTH, expand=True)
        self.cmd_text.configure(state=tk.DISABLED)

    # ---- 进程与后台 Tab ----
    def _build_manage_tab(self, parent: ttk.Frame) -> None:
        if sys.platform != "win32":
            ttk.Label(parent, text=T("进程 / 开机启动 / 服务管理仅支持 Windows。")).pack(anchor=tk.W)
            return

        # 运行中的 dsh 进程
        run_box = ttk.LabelFrame(parent, text=T("运行中的 DSH 进程"), padding=10)
        run_box.pack(fill=tk.BOTH, expand=True)
        cols = ("pid", "profile", "ports", "cmd")
        self.proc_tree = ttk.Treeview(run_box, columns=cols, show="headings", height=8)
        for key, label, width in (("pid", "PID", 70), ("profile", "Profile", 110),
                                  ("ports", T("端口"), 110), ("cmd", T("命令行"), 620)):
            self.proc_tree.heading(key, text=label)
            self.proc_tree.column(key, width=width, anchor=tk.W)
        self.proc_tree.pack(fill=tk.BOTH, expand=True)
        pbtns = ttk.Frame(run_box)
        pbtns.pack(fill=tk.X, pady=(6, 0))
        ttk.Button(pbtns, text=T("刷新进程列表"), command=self._refresh_processes).pack(side=tk.LEFT)
        ttk.Button(pbtns, text=T("重启选中进程"), command=self._restart_selected_process).pack(side=tk.LEFT, padx=(6, 0))
        ttk.Button(pbtns, text=T("强制停止选中"), command=self._stop_selected_process).pack(side=tk.LEFT, padx=(6, 0))

        # 开机启动
        boot_box = ttk.LabelFrame(parent, text=T("开机启动（登录 Windows 后自动启动一个 dsh，无需管理员）"), padding=10)
        boot_box.pack(fill=tk.X, pady=(10, 0))
        self.autostart_status_var = tk.StringVar(value="")
        ttk.Label(boot_box, textvariable=self.autostart_status_var).pack(anchor=tk.W)
        bout = ttk.Frame(boot_box)
        bout.pack(fill=tk.X, pady=(6, 0))
        ttk.Button(bout, text=T("启用（用当前预设）"), command=self._enable_autostart).pack(side=tk.LEFT)
        ttk.Button(bout, text=T("关闭开机启动"), command=self._disable_autostart).pack(side=tk.LEFT, padx=(6, 0))
        ttk.Label(boot_box, text=T("提示：改了预设的端口/浏览器选项后，重新点一次“启用”以刷新。"),
                  style="Sub.TLabel").pack(anchor=tk.W, pady=(6, 0))

        # Windows 服务
        svc_box = ttk.LabelFrame(parent, text=T("Windows 服务（开机自启、后台常驻，需管理员 + pywin32）"), padding=10)
        svc_box.pack(fill=tk.X, pady=(10, 0))
        self.svc_status_var = tk.StringVar(value="")
        ttk.Label(svc_box, textvariable=self.svc_status_var).pack(anchor=tk.W)
        ttk.Label(svc_box, text=T("当前会话是否管理员：%s") % (T("是") if is_admin() else T("否（服务管理需“以管理员身份运行”本启动器）")),
                  style="Sub.TLabel").pack(anchor=tk.W, pady=(4, 0))
        sbtns = ttk.Frame(svc_box)
        sbtns.pack(fill=tk.X, pady=(6, 0))
        ttk.Button(sbtns, text=T("安装服务（用当前预设）"), command=self._service_install).pack(side=tk.LEFT)
        ttk.Button(sbtns, text=T("卸载服务"), command=self._service_remove).pack(side=tk.LEFT, padx=(6, 0))
        ttk.Button(sbtns, text=T("启动服务"), command=lambda: self._service_ctl("start")).pack(side=tk.LEFT, padx=(6, 0))
        ttk.Button(sbtns, text=T("停止服务"), command=lambda: self._service_ctl("stop")).pack(side=tk.LEFT, padx=(6, 0))

    def _refresh_status(self) -> None:
        self.autostart_status_var.set(T("开机启动：已启用") if autostart_enabled() else T("开机启动：未启用"))
        self.svc_status_var.set(T("服务状态：%s") % service_status())

    def _refresh_processes(self) -> None:
        if not hasattr(self, "proc_tree"):
            return
        for row in self.proc_tree.get_children():
            self.proc_tree.delete(row)
        procs = list_dsh_processes()

        def _port_key(d: Dict[str, Any]) -> int:
            nums = [int(x) for x in re.findall(r"\d+", str(d.get("Ports", ""))) if x.isdigit()]
            return min(nums) if nums else 999999

        procs = sorted(procs, key=_port_key)
        for d in procs:
            cmd = str(d.get("Cmd", ""))
            self.proc_tree.insert("", tk.END, values=(d.get("Pid", ""), d.get("Profile", ""),
                                                       d.get("Ports", ""), cmd))
        self._refresh_status()
        if not procs:
            messagebox.showinfo(APP_TITLE, T("未发现运行中的 dsh 进程。"), parent=self)

    def _restart_selected_process(self) -> None:
        sel = self.proc_tree.selection()
        if not sel:
            messagebox.showinfo(APP_TITLE, T("请先在列表里选中一个 dsh 进程。"), parent=self)
            return
        rows = [self.proc_tree.item(i, "values") for i in sel]
        if not messagebox.askyesno(APP_TITLE,
                                   T("重启会先强制停止选中的 dsh 进程（含其子进程），再按原命令行重新启动。继续？"),
                                   parent=self):
            return
        errs = []
        for values in rows:
            pid = values[0] if len(values) > 0 else ""
            cmd = str(values[3]) if len(values) > 3 else ""
            ok, msg = kill_process_tree(pid)
            if not ok:
                errs.append(f"PID {pid}: {msg[:200]}")
                continue
            time.sleep(0.6)
            ok2, msg2 = restart_process(cmd)
            if not ok2:
                errs.append(f"PID {pid}: {msg2[:200]}")
        self._refresh_processes()
        if errs:
            messagebox.showerror(APP_TITLE, T("部分进程重启失败：\n") + "\n".join(errs), parent=self)
        else:
            messagebox.showinfo(APP_TITLE, T("已重启选中的 dsh 进程。"), parent=self)

    def _stop_selected_process(self) -> None:
        sel = self.proc_tree.selection()
        if not sel:
            messagebox.showinfo(APP_TITLE, T("请先在列表里选中一个 dsh 进程。"), parent=self)
            return
        pids = [self.proc_tree.item(i, "values")[0] for i in sel]
        names = ", ".join(str(p) for p in pids)
        if not messagebox.askyesno(APP_TITLE, f"{T('强制停止以下 dsh 进程（含其子进程）？\nPID: ')}{names}", parent=self):
            return
        errs = []
        for pid in pids:
            ok, msg = kill_process_tree(pid)
            if not ok:
                errs.append(f"PID {pid}: {msg[:200]}")
        self._refresh_processes()
        if errs:
            messagebox.showerror(APP_TITLE, T("部分进程停止失败：\n") + "\n".join(errs), parent=self)
        else:
            messagebox.showinfo(APP_TITLE, T("已强制停止选中的 dsh 进程。"), parent=self)

    def _enable_autostart(self) -> None:
        preset = self._current_preset()
        if not preset:
            return
        port = self._current_port()
        try:
            enable_autostart(preset.name, port, self.no_open_var.get())
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror(APP_TITLE, f"{T('启用开机启动失败：\n')}{exc}", parent=self)
            return
        self._refresh_status()
        messagebox.showinfo(APP_TITLE,
            f"{T('已启用开机启动：登录 Windows 后自动启动预设“')}{preset.name}”。\n\n"
             + T("如需取消，点“关闭开机启动”。"), parent=self)

    def _disable_autostart(self) -> None:
        disable_autostart()
        self._refresh_status()
        messagebox.showinfo(APP_TITLE, T("已关闭开机启动。"), parent=self)

    def _require_admin(self) -> bool:
        if not is_admin():
            messagebox.showwarning(APP_TITLE,
                T("服务管理需要管理员权限。\n请关闭本启动器，右键“以管理员身份运行”后重试。"), parent=self)
            return False
        return True

    def _service_install(self) -> None:
        if not self._require_admin():
            return
        preset = self._current_preset()
        if not preset:
            return
        port = self._current_port()
        profile = self.profile_combo.get() or preset.profile
        ok, msg = service_install(preset.name, port, self.no_open_var.get())
        self._refresh_status()
        if ok:
            messagebox.showinfo(APP_TITLE, T("服务已安装并设为开机自动启动。\n可用“启动/停止服务”按钮控制。\n\n") + msg[:400], parent=self)
        else:
            messagebox.showerror(APP_TITLE, T("安装服务失败：\n") + msg, parent=self)

    def _service_remove(self) -> None:
        if not self._require_admin():
            return
        ok, msg = service_remove()
        self._refresh_status()
        if ok:
            messagebox.showinfo(APP_TITLE, T("服务已卸载。"), parent=self)
        else:
            messagebox.showerror(APP_TITLE, T("卸载服务失败：\n") + msg, parent=self)

    def _service_ctl(self, action: str) -> None:
        if not self._require_admin():
            return
        ok, msg = service_control(action)
        self._refresh_status()
        if ok:
            messagebox.showinfo(APP_TITLE, f"{T('服务已')}{T('启动') if action == 'start' else T('停止')}。", parent=self)
        else:
            messagebox.showerror(APP_TITLE, f"{T('服务')}{action}{T('失败：\n')}{msg}", parent=self)

    def _build_plugins_tab(self, parent: ttk.Frame) -> None:
        # 第一行：搜索 + 来源过滤 + 状态过滤 + 排序 + 扫描
        filt = ttk.Frame(parent)
        filt.pack(fill=tk.X, pady=(0, 4))
        ttk.Label(filt, text=T("搜索：")).pack(side=tk.LEFT)
        self.plugin_search_var = tk.StringVar()
        self.plugin_search_var.trace_add("write", lambda *_: self._populate_plugin_tree())
        ttk.Entry(filt, textvariable=self.plugin_search_var, width=22).pack(side=tk.LEFT, padx=(2, 10))
        ttk.Label(filt, text=T("来源：")).pack(side=tk.LEFT)
        self.source_filter_var = tk.StringVar(value=disp_key("全部"))
        self.source_combo = ttk.Combobox(filt, textvariable=self.source_filter_var,
                                         values=disp_options(["全部"]), state="readonly", width=14)
        self.source_combo.pack(side=tk.LEFT, padx=(2, 10))
        self.source_combo.bind("<<ComboboxSelected>>", lambda _e: self._populate_plugin_tree())
        ttk.Label(filt, text=T("状态：")).pack(side=tk.LEFT)
        self.status_filter_var = tk.StringVar(value=disp_key("全部"))
        ttk.Combobox(filt, textvariable=self.status_filter_var, values=disp_options(STATUS_KEYS),
                     state="readonly", width=12).pack(side=tk.LEFT, padx=(2, 10))
        self.status_filter_var.trace_add("write", lambda *_: self._populate_plugin_tree())
        ttk.Label(filt, text=T("排序：")).pack(side=tk.LEFT)
        self.sort_var = tk.StringVar(value=disp_key("ID"))
        self.sort_combo = ttk.Combobox(filt, textvariable=self.sort_var, values=disp_options(SORT_KEYS),
                                       state="readonly", width=12)
        self.sort_combo.pack(side=tk.LEFT, padx=(2, 8))
        self.sort_combo.bind("<<ComboboxSelected>>", self._on_sort_change)
        ttk.Button(filt, text=T("重新扫描"), command=self._scan_plugins).pack(side=tk.RIGHT)

        # 第二行：提示 + 快捷筛选按钮 + 计数
        hint = ttk.Frame(parent)
        hint.pack(fill=tk.X, pady=(0, 8))
        ttk.Label(hint, text=T("点“启用”列切换：独立 profile 直接写入自身配置；内置 profile 保存为自定义 patch；双击查看说明/发布页"),
                  style="Sub.TLabel").pack(side=tk.LEFT)
        # 批量操作：只作用于当前筛选/排序后“显示出来”的插件，隐藏的不受影响
        batch = ttk.Frame(parent)
        batch.pack(fill=tk.X, pady=(0, 6))
        ttk.Label(batch, text=T("批量（仅当前显示项）："), style="Sub.TLabel").pack(side=tk.LEFT)
        ttk.Button(batch, text=T("全部启用"), command=lambda: self._batch_enable(True)).pack(side=tk.LEFT, padx=(4, 0))
        ttk.Button(batch, text=T("全部禁用"), command=lambda: self._batch_enable(False)).pack(side=tk.LEFT, padx=(4, 0))
        ttk.Button(batch, text=T("更新选中插件"), command=self._update_selected_plugin).pack(side=tk.LEFT, padx=(4, 0))
        ttk.Button(hint, text=T("仅看已禁用"), command=lambda: self._quick_filter("仅禁用")).pack(side=tk.RIGHT, padx=(4, 0))
        ttk.Button(hint, text=T("仅看已启用"), command=lambda: self._quick_filter("仅启用")).pack(side=tk.RIGHT, padx=(4, 0))
        ttk.Button(hint, text=T("全部插件"), command=lambda: self._quick_filter("全部")).pack(side=tk.RIGHT, padx=(4, 0))

        panes = ttk.PanedWindow(parent, orient=tk.HORIZONTAL)
        panes.pack(fill=tk.BOTH, expand=True)

        tree_frame = ttk.Frame(panes)
        panes.add(tree_frame, weight=3)
        tree_wrap = ttk.Frame(tree_frame)
        tree_wrap.pack(fill=tk.BOTH, expand=True)
        columns = ("enabled", "name", "id", "package", "source", "version", "update")
        self.plugin_tree = ttk.Treeview(tree_wrap, columns=columns, show="headings", selectmode="browse")
        self.plugin_tree.heading("enabled", text=T("启用"), command=lambda: self._sort_by_column("enabled"))
        self.plugin_tree.heading("name", text=T("名称"), command=lambda: self._sort_by_column("name"))
        self.plugin_tree.heading("id", text=T("插件 ID"), command=lambda: self._sort_by_column("id"))
        self.plugin_tree.heading("package", text=disp_key("来源包"), command=lambda: self._sort_by_column("package"))
        self.plugin_tree.heading("source", text=disp_key("来源"), command=lambda: self._sort_by_column("source"))
        self.plugin_tree.heading("version", text=T("版本"), command=lambda: self._sort_by_column("version"))
        self.plugin_tree.heading("update", text=T("可更新"), command=lambda: self._sort_by_column("update"))
        self.plugin_tree.column("enabled", width=50, anchor=tk.CENTER)
        self.plugin_tree.column("name", width=150, anchor=tk.W)
        self.plugin_tree.column("id", width=150, anchor=tk.W)
        self.plugin_tree.column("package", width=150, anchor=tk.W)
        self.plugin_tree.column("source", width=80, anchor=tk.W)
        self.plugin_tree.column("version", width=80, anchor=tk.W)
        self.plugin_tree.column("update", width=90, anchor=tk.W)
        tsb = ttk.Scrollbar(tree_wrap, orient=tk.VERTICAL, command=self.plugin_tree.yview)
        tsb.pack(side=tk.RIGHT, fill=tk.Y)
        self.plugin_tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        self.plugin_tree.configure(yscrollcommand=tsb.set)
        self.plugin_tree.bind("<Button-1>", self._on_tree_click)
        self.plugin_tree.bind("<<TreeviewSelect>>", lambda _e: self._on_plugin_select())
        self.plugin_tree.bind("<Double-Button-1>", self._on_plugin_double_click)

        info = ttk.LabelFrame(panes, text=T("插件说明"), padding=10)
        panes.add(info, weight=2)
        self.plugin_title = tk.StringVar(value=T("未选择插件"))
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
        ttk.Label(info, text=T("（点击链接打开发布页 / README）"), style="Sub.TLabel").pack(anchor=tk.W, pady=(2, 0))
        edit_frame = ttk.Frame(info)
        edit_frame.pack(fill=tk.X, pady=(16, 0))
        ttk.Button(edit_frame, text=T("编辑说明/链接…"), command=self._edit_meta).pack(side=tk.LEFT)
        ttk.Button(edit_frame, text=T("恢复自动获取"), command=self._reset_meta).pack(side=tk.LEFT, padx=(4, 0))
        self.update_btn = ttk.Button(edit_frame, text=T("更新选中插件"), command=self._update_selected_plugin)
        self.update_btn.pack(side=tk.LEFT, padx=(4, 0))

        save_bar = ttk.Frame(parent)
        save_bar.pack(fill=tk.X, pady=(10, 0))
        ttk.Label(save_bar, text=T("配置名："), style="Sub.TLabel").pack(side=tk.LEFT)
        self.config_name_var = tk.StringVar(value="我的配置")
        ttk.Entry(save_bar, textvariable=self.config_name_var, width=20).pack(side=tk.LEFT, padx=(4, 8))
        ttk.Button(save_bar, text=T("保存为长期配置并用于当前预设"), command=self._save_plugin_config).pack(side=tk.LEFT)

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
        idx = self._real_indices[sel[0]]
        if idx >= len(self.presets):
            return None
        return self.presets[idx]

    def _on_select(self) -> None:
        preset = self._current_preset()
        if not preset:
            return
        self.name_var.set(preset.name)
        self.desc_var.set(preset.description or T("（无说明）"))
        names = [p.name for p in self.profiles] or ["web"]
        if preset.profile not in names:
            names.append(preset.profile)
        self.profile_combo.configure(values=names)
        self.profile_combo.set(self.profile_overrides.get(preset.name, preset.profile))
        self.port_var.set(preset.port)
        self.no_open_var.set(preset.no_open)
        self.show_console_var.set(preset.show_console)
        self.patch_list.delete(0, tk.END)
        for raw in preset.patches:
            path = resolve_patch(raw)
            display = patch_ref_display(raw) + ("" if path else T("  （文件不存在）"))
            self.patch_list.insert(tk.END, display)
        self._refresh_cmd()
        self.config_name_var.set(f"{preset.name}{T(' - 插件配置')}")
        self._scan_plugins()

    def _on_profile_change(self, _e: Any = None) -> None:
        preset = self._current_preset()
        if preset:
            self.profile_overrides[preset.name] = self.profile_combo.get()
        self._refresh_cmd()
        self._scan_plugins()

    def _refresh_profiles(self) -> None:
        self.profiles = discover_profiles()
        messagebox.showinfo(APP_TITLE, f"{T('已刷新，发现 ')}{len(self.profiles)}{T(' 个 profile。')}")
        self._on_select()

    def _current_patch_refs(self) -> List[str]:
        preset = self._current_preset()
        return list(preset.patches) if preset else []

    def _current_port(self) -> str:
        raw = self.port_var.get().strip() if hasattr(self, "port_var") else ""
        return raw

    def _on_launch_opt_change(self, _event: Any = None) -> None:
        # 浏览器选项改动即时回写内存中的预设，并持久化 + 刷新命令预览
        self._save_launch_options()
        save_presets(self.presets)
        self._refresh_cmd()

    def _on_port_input_change(self, _event: Any = None) -> None:
        # 端口输入框：只刷新命令预览，不自动持久化。
        # 改完端口必须显式点“保存端口设置”（或“恢复默认”），否则下次选中预设会回退。
        self._refresh_cmd()

    def _save_port_setting(self) -> None:
        """保存端口到当前预设；留空即恢复默认端口（3080），可正常保存。"""
        preset = self._current_preset()
        if not preset:
            messagebox.showinfo(APP_TITLE, T("请先选择一个预设。"))
            return
        raw = self.port_var.get().strip()
        # 校验：除留空 / auto 外必须是 1-65535 的合法端口
        if raw and raw.lower() != "auto":
            if not raw.isdigit() or not (1 <= int(raw) <= 65535):
                messagebox.showwarning(APP_TITLE, T("端口必须是 1-65535 的数字，或留空（默认），或 auto。"))
                return
        value = raw.lower() if raw.lower() == "auto" else raw
        self.port_var.set(value)
        preset.port = value
        save_presets(self.presets)
        self._refresh_cmd()
        label = T("默认端口（3080）") if not value else (T("自动空闲端口") if value == "auto" else f"{T('固定端口 ')}{value}")
        messagebox.showinfo(APP_TITLE, f"{T('已保存：')}{label}{T('\n预设“')}{preset.name}{T('”的端口设置已持久化。')}")

    def _reset_port(self) -> None:
        """一键恢复默认端口并保存。"""
        self.port_var.set("")
        self._save_port_setting()

    def _use_auto_port(self) -> None:
        # 填入 "auto"：真正的空闲端口在启动时才向 OS 申请，避免预览与实占不一致
        self.port_var.set("auto")
        self._save_port_setting()

    def _save_launch_options(self) -> None:
        """把 no-open 写回当前预设对象（浏览器选项改动时调用）。

        端口不在此处写入：端口改动只在显式点“保存端口设置 / 恢复默认”或启动时持久化，
        避免切换复选框时把未保存的端口输入一起带进去。
        """
        preset = self._current_preset()
        if not preset:
            return
        preset.no_open = self.no_open_var.get() if hasattr(self, "no_open_var") else False
        preset.show_console = self.show_console_var.get() if hasattr(self, "show_console_var") else False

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
        path = filedialog.askopenfilename(title=T("选择 patch 文件"), filetypes=[("YAML", "*.yml *.yaml"), (T("所有文件"), "*.*")],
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
            messagebox.showwarning(APP_TITLE, T("该 patch 文件不存在。"))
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
            messagebox.showerror(APP_TITLE, f"{T('保存说明失败：\n')}{exc}")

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
        self._plugin_baseline = {pid: p.enabled for pid, p in self._plugin_cache.items()}
        # 动态更新来源下拉（保留当前选择，若已失效则回到“全部”）
        sources = sorted({p.source for p in plugins if p.source}) or ["bundle"]
        keys = ["全部"] + sources
        self.source_combo.configure(values=disp_options(keys))
        if key_from_disp(self.source_filter_var.get()) not in keys:
            self.source_filter_var.set(disp_key("全部"))
        self._sort_reverse = False
        self._sort_key = "id"
        self._populate_plugin_tree()
        self.home_link_var.set("")

    def _visible_plugins(self) -> List[PluginInfo]:
        """当前筛选条件下“显示出来”的插件（搜索 + 来源 + 状态），未显示的不在内。

        批量启用/禁用与本方法共用同一筛选口径，保证“只对显示项生效”。
        """
        cache: Dict[str, PluginInfo] = getattr(self, "_plugin_cache", {})
        keyword = self.plugin_search_var.get().strip().lower() if hasattr(self, "plugin_search_var") else ""
        source = key_from_disp(self.source_filter_var.get()) if hasattr(self, "source_filter_var") else "全部"
        status = key_from_disp(self.status_filter_var.get()) if hasattr(self, "status_filter_var") else "全部"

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
        return rows

    def _batch_enable(self, enabled: bool) -> None:
        """把当前显示出来的插件全部设为启用/禁用；隐藏的插件不动。"""
        rows = self._visible_plugins()
        if not rows:
            messagebox.showinfo(APP_TITLE, T("当前筛选条件下没有显示的插件，无可操作项。"))
            return
        for p in rows:
            p.enabled = enabled
            if self.plugin_tree.exists(p.pid):
                self.plugin_tree.set(p.pid, "enabled", "✓" if enabled else "✗")
        self._persist_toggles_auto()
        self._populate_plugin_tree()
        verb = T("启用") if enabled else T("禁用")
        messagebox.showinfo(APP_TITLE, f"{T('已将当前显示的 ')}{len(rows)}{T(' 个插件全部设为')}{verb}。\n\n"
                                        + T("隐藏的插件未改动；改动已自动保存。"))

    def _populate_plugin_tree(self) -> None:
        """按搜索关键字 / 来源 / 状态过滤并排序后重建列表。"""
        if not hasattr(self, "plugin_tree"):
            return
        rows = self._visible_plugins()

        key = getattr(self, "_sort_key", "id")
        reverse = getattr(self, "_sort_reverse", False)
        if key == "enabled":
            rows.sort(key=lambda p: (p.enabled, p.pid.lower()), reverse=reverse)
        elif key == "name":
            rows.sort(key=lambda p: ((p.display_name or p.pid).lower(), p.pid.lower()), reverse=reverse)
        elif key == "package":
            rows.sort(key=lambda p: ((p.package or "").lower(), p.pid.lower()), reverse=reverse)
        elif key == "source":
            rows.sort(key=lambda p: (p.source.lower(), p.pid.lower()), reverse=reverse)
        elif key == "version":
            rows.sort(key=lambda p: (_version_tuple(p.version), p.pid.lower()), reverse=reverse)
        elif key == "update":
            rows.sort(key=lambda p: (bool(_update_label(p)), p.pid.lower()), reverse=reverse)
        else:  # id
            key = "id"
            rows.sort(key=lambda p: p.pid.lower(), reverse=reverse)
        self._sort_key = key

        self.plugin_tree.delete(*self.plugin_tree.get_children())
        for p in rows:
            self.plugin_tree.insert("", tk.END, iid=p.pid,
                                    values=("✓" if p.enabled else "✗", p.display_name or "—",
                                            p.pid, p.package or "—",
                                            p.source, p.version or "—", _update_label(p)))
        shown = len(rows)
        total = len(getattr(self, "_plugin_cache", {}))
        title = f"{T('显示 ')}{shown} / {total}{T(' 个插件/功能')}"
        if shown != total:
            title += f"（✓ {sum(1 for p in rows if p.enabled)}{T(' 启用 / ✗ ')}{sum(1 for p in rows if not p.enabled)}{T(' 禁用）')}"
        self.plugin_title.set(title)
        sel = self.plugin_tree.selection()
        if sel:
            self._on_plugin_select()

    def _quick_filter(self, status: str) -> None:
        self.status_filter_var.set(disp_key(status))
        self._populate_plugin_tree()

    def _sort_by_column(self, col: str) -> None:
        mapping = {"enabled": "enabled", "name": "name", "id": "id", "package": "package", "source": "source",
                   "version": "version", "update": "update"}
        key = mapping.get(col, "id")
        if getattr(self, "_sort_key", "") == key:
            self._sort_reverse = not getattr(self, "_sort_reverse", False)
        else:
            self._sort_reverse = False
        self._sort_key = key
        display = {"enabled": "状态", "id": "ID", "package": "来源包", "source": "来源",
                   "version": "版本", "update": "可更新"}.get(key, "ID")
        if key in ("version", "update"):
            # 排序下拉不含新键，直接排列表即可，不强行设置 sort_var
            self._populate_plugin_tree()
            return
        self.sort_var.set(disp_key(display))
        self._populate_plugin_tree()

    def _on_sort_change(self, _event: Any = None) -> None:
        label_to_key = {"ID": "id", "来源包": "package", "来源": "source", "状态": "enabled"}
        self._sort_key = label_to_key.get(key_from_disp(self.sort_var.get()), "id")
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
        self._persist_toggles_auto()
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
            extra.append(f"{T('来源包：')}{plugin.package}")
        if plugin.source:
            extra.append(f"{T('来源：')}{plugin.source}")
        extra.append(f"{T('当前：')}{T('启用') if plugin.enabled else T('禁用')}")
        if plugin.version:
            extra.append(f"{T('版本：')}{plugin.version}")
        upl = _update_label(plugin)
        if upl:
            extra.append(f"{T('可更新：')}{upl}")
        self.plugin_desc.set((plugin.description or T("（暂无描述，可点下方按钮自行补充）")) + "\n\n" + " · ".join(extra))
        self.home_link_var.set(plugin.homepage or T("（暂无发布页链接，可点下方按钮补充）"))
        if hasattr(self, "update_btn"):
            self.update_btn.configure(state=tk.NORMAL if _update_label(plugin) else tk.DISABLED)

    def _update_selected_plugin(self) -> None:
        """用 dsh plugin --profile <profile> up <pkg> 更新选中的插件（新 PowerShell 窗口，可看进度）。"""
        sel = self.plugin_tree.selection()
        if not sel:
            return
        plugin = getattr(self, "_plugin_cache", {}).get(sel[0])
        if not plugin or not plugin.package:
            messagebox.showinfo(APP_TITLE, T("该插件没有可更新的 npm 包名（来源为 bundle/自定义）。"), parent=self)
            return
        preset = self._current_preset()
        profile = preset.profile if preset else "web"
        dsh_exe, _is_electron = find_dsh()
        if not dsh_exe:
            messagebox.showerror(APP_TITLE, T("找不到真实 dsh CLI，无法更新插件。"), parent=self)
            return
        cmd = f'& "{dsh_exe}" plugin --profile "{profile}" up "{plugin.package}"'
        if not messagebox.askyesno(APP_TITLE,
                                   T("更新命令将在新窗口执行：\n") + cmd + "\n\n" + T("继续？"), parent=self):
            return
        subprocess.Popen(["powershell", "-NoProfile", "-NoExit", "-Command", cmd],
                         cwd=HERE, creationflags=subprocess.CREATE_NEW_CONSOLE)

    def _open_homepage(self) -> None:
        url = self.home_link_var.get()
        if url.startswith("http"):
            self._open_url(url)
        else:
            messagebox.showinfo(APP_TITLE, T("该插件没有可用发布页链接。"))

    def _edit_meta(self) -> None:
        sel = self.plugin_tree.selection()
        if not sel:
            messagebox.showinfo(APP_TITLE, T("请先选择一个插件。"))
            return
        pid = sel[0]
        plugin = self._plugin_cache[pid]
        dlg = tk.Toplevel(self)
        dlg.title(f"{T('编辑说明 - ')}{pid}")
        dlg.geometry("560x300")
        dlg.transient(self)
        dlg.grab_set()
        ttk.Label(dlg, text=T("描述：")).pack(anchor=tk.W, padx=12, pady=(12, 2))
        desc = tk.StringVar(value=self._meta_override.get(pid, {}).get("description", plugin.description))
        ttk.Entry(dlg, textvariable=desc, width=70).pack(fill=tk.X, padx=12)
        ttk.Label(dlg, text=T("发布页 / README 链接：")).pack(anchor=tk.W, padx=12, pady=(10, 2))
        home = tk.StringVar(value=self._meta_override.get(pid, {}).get("homepage", plugin.homepage))
        ttk.Entry(dlg, textvariable=home, width=70).pack(fill=tk.X, padx=12)
        ttk.Label(dlg, text=T("（留空并保存可恢复自动获取的值）"), style="Sub.TLabel").pack(anchor=tk.W, padx=12, pady=(4, 0))

        def save() -> None:
            entry = self._meta_override.setdefault(pid, {})
            entry["description"] = desc.get().strip()
            entry["homepage"] = home.get().strip()
            self._save_meta_override()
            dlg.destroy()
            self._scan_plugins()
            messagebox.showinfo(APP_TITLE, T("说明已保存。"), parent=self)

        ttk.Button(dlg, text=T("保存"), command=save).pack(pady=18)

    def _reset_meta(self) -> None:
        sel = self.plugin_tree.selection()
        if not sel or sel[0] not in self._meta_override:
            return
        del self._meta_override[sel[0]]
        self._save_meta_override()
        self._scan_plugins()

    def _is_independent_profile(self, profile_name: str = "") -> bool:
        if not profile_name:
            profile_name = self.profile_combo.get() if hasattr(self, "profile_combo") else ""
        return is_independent_profile(profile_name)

    def _persist_plugin_toggles(self, show_message: bool = False) -> bool:
        """独立 profile：把变化的插件开关直接写进该 profile 自身配置。"""
        profile = self.profile_combo.get() if hasattr(self, "profile_combo") else ""
        if not self._is_independent_profile(profile):
            return False
        cache = getattr(self, "_plugin_cache", {})
        baseline = getattr(self, "_plugin_baseline", {})
        changes = {pid: (p.enabled, p.package)
                   for pid, p in cache.items()
                   if pid in baseline and baseline[pid] != p.enabled}
        if not changes:
            if show_message:
                messagebox.showinfo(APP_TITLE, T("独立 Profile 未更改任何插件开关。"))
            return True
        count, err = save_plugins_to_profile(profile, changes)
        if err:
            messagebox.showerror(APP_TITLE, f"{T('写入 profile 配置失败：\n')}{err}")
            return False
        self._plugin_baseline = {pid: p.enabled for pid, p in cache.items()}
        if show_message:
            messagebox.showinfo(
                APP_TITLE,
                f"{T('独立 Profile 的插件开关已写入该 profile 自身配置，启动命令无需 --patch。')}\n\n"
                + f"{T('已写入 ')}{count}{T(' 项。')}")
        return True

    def _write_preset_plugin_patch(self, name: str, show_message: bool = False) -> bool:
        """内置 profile：把当前勾选写成 configs/ 下的 patch 并挂到当前预设。返回是否成功。"""
        preset = self._current_preset()
        cache = getattr(self, "_plugin_cache", {})
        if not preset or not cache:
            return False
        filename = re.sub(r"[^\w\u4e00-\u9fff-]+", "_", name).strip("_") or "config"
        path = os.path.join(PATCH_DIR, filename + ".yml")
        payload = [
            {"id": p.pid, "name": p.package, "disabled": not p.enabled}
            for p in cache.values()
        ]
        comment = (
            T("# 由 DSH Web 配置启动器生成 —— 插件启用/禁用配置\n")
             + f"{T('# 配置名：')}{name}{T('    生成时间：')}{datetime.now():%Y-%m-%d %H:%M:%S}\n"
             + T("# 勾选状态见下方 disabled：false=启用，true=禁用\n")
        )
        try:
            write_patch(path, payload, comment)
        except Exception as exc:  # noqa: BLE001
            if show_message:
                messagebox.showerror(APP_TITLE, f"{T('保存配置失败：\n')}{exc}")
            return False

        # 若当前预设已引用同名旧配置则替换，否则追加
        existing = [p for p in preset.patches if os.path.abspath(resolve_patch(p) or p) == os.path.abspath(path)]
        if existing:
            idx = preset.patches.index(existing[0])
            preset.patches[idx] = os.path.relpath(path, HERE)
        else:
            preset.patches.append(os.path.relpath(path, HERE))
        save_presets(self.presets)
        self._on_select()
        if show_message:
            messagebox.showinfo(APP_TITLE,
                                f"{T('配置“')}{name}{T('”已保存并长期存储：\n')}{path}{T('\n\n已挂到预设“')}{preset.name}{T('”，下次启动自动叠加。')}")
        return True

    def _persist_toggles_auto(self) -> None:
        """点击“启用/禁用”后自动持久化：独立 profile 写自身配置，内置 profile 写 patch 挂当前预设。"""
        profile = self.profile_combo.get() if hasattr(self, "profile_combo") else ""
        if self._is_independent_profile(profile):
            self._persist_plugin_toggles()
            return
        preset = self._current_preset()
        if not preset:
            return
        # 文件名以预设名固定，重复点击覆盖同一文件，不累积
        base = re.sub(r"[^\w\u4e00-\u9fff-]+", "_", preset.name).strip("_") or "config"
        self._write_preset_plugin_patch(base + "_插件配置", show_message=False)

    def _save_plugin_config(self) -> None:
        """手动保存（保留按钮作为显式命名入口）：独立 profile 写自身配置；内置 profile 写 patch。"""
        preset = self._current_preset()
        cache = getattr(self, "_plugin_cache", {})
        if not preset or not cache:
            return
        if self._is_independent_profile(self.profile_combo.get() or preset.profile):
            self._persist_plugin_toggles(show_message=True)
            return
        name = self.config_name_var.get().strip() or "我的插件配置"
        self._write_preset_plugin_patch(name, show_message=True)

    # ---- 预设管理 ----
    def _new_preset(self) -> None:
        self._preset_dialog(T("新建预设"), Preset(T("新预设"), "", self.profile_combo.get() or "web", []), allow_new_profile=True)

    def _copy_preset(self) -> None:
        src = self._current_preset()
        if src:
            # 复制时也带上端口/浏览器选项；端口若已固定则留空，避免两个预设抢同一端口
            copy_port = src.port
            if copy_port and copy_port.lower() != "auto" and copy_port.isdigit():
                copy_port = ""  # 固定端口副本默认留空，提示用户重新指定
            self._preset_dialog(T("复制预设"), Preset(src.name + T(" - 副本"), src.description, src.profile,
                                                   list(src.patches), copy_port, src.no_open, src.show_console,
                                                   src.base_layer), allow_new_profile=False)

    @staticmethod
    def _preset_config_files(preset: "Preset") -> List[str]:
        """列出该预设在 configs/ 下、由本启动器生成的配置文件绝对路径。

        只处理 configs/ 目录内的文件，绝不触及 ~/.dsh/profiles 下的系统 profile。
        匹配两条：(a) 预设 patches 里指向 configs/ 的文件；(b) 文件头带本启动器
        标记且“配置名”包含预设名的文件（覆盖快照/插件配置等历史遗留）。
        """
        found = set()
        for p in preset.patches:
            if not p:
                continue
            ap = p if os.path.isabs(p) else os.path.join(HERE, p)
            ap = os.path.normpath(ap)
            try:
                if os.path.commonpath([ap, PATCH_DIR]) == PATCH_DIR and os.path.isfile(ap):
                    found.add(ap)
            except ValueError:
                pass
        try:
            for fn in os.listdir(PATCH_DIR):
                if not fn.lower().endswith((".yml", ".yaml")):
                    continue
                fp = os.path.normpath(os.path.join(PATCH_DIR, fn))
                if fp in found or not os.path.isfile(fp):
                    continue
                try:
                    with open(fp, "r", encoding="utf-8") as fh:
                        head = "".join(fh.readline() for _ in range(4))
                except Exception:  # noqa: BLE001
                    continue
                if "DSH Web 配置启动器" in head and preset.name in head:
                    found.add(fp)
        except Exception:  # noqa: BLE001
            pass
        return sorted(found)

    def _delete_preset(self) -> None:
        preset = self._current_preset()
        if not preset:
            return
        if len(self.presets) <= 1:
            messagebox.showwarning(APP_TITLE, T("至少保留一个预设。"))
            return
        # 其它预设仍在引用的配置文件要保留，避免误删共享 patch。
        keep = set()
        for other in self.presets:
            if other is preset:
                continue
            for fp in self._preset_config_files(other):
                keep.add(os.path.normcase(fp))
        targets = [fp for fp in self._preset_config_files(preset)
                   if os.path.normcase(fp) not in keep]
        # 独立 Profile：仅当没有其它预设引用、且不是系统内置 profile 时才一并删除。
        profile_used = any(o is not preset and o.profile == preset.profile for o in self.presets)
        plow = (preset.profile or "").lower()
        del_profile = (not profile_used and plow not in SHIPPED_PROFILE_NAMES
                       and plow != "rescue" and bool(preset.profile))
        msg = f"{T('确定删除预设“')}{preset.name}{T('”及其生成的配置文件？（不影响系统内置 web/desktop 等 profile）')}"
        if targets:
            msg += "\n" + T("将删除：") + "\n" + "\n".join(os.path.basename(f) for f in targets)
        if del_profile:
            msg += "\n" + f"{T('同时删除独立 Profile：')}{preset.profile}"
        if messagebox.askyesno(APP_TITLE, msg):
            for fp in targets:
                try:
                    os.remove(fp)
                except Exception as exc:  # noqa: BLE001
                    messagebox.showwarning(APP_TITLE, f"{T('删除配置文件失败：\n')}{exc}")
            if del_profile:
                ok, err = delete_isolated_profile(preset.profile)
                if not ok:
                    messagebox.showwarning(APP_TITLE, f"{T('删除独立 Profile 失败：\n')}{err}")
            self.presets.remove(preset)
            save_presets(self.presets)
            self.profiles = discover_profiles()
            # 先重建列表与 _real_indices，再刷新 profile。
            # _refresh_profiles 内部会调用 _on_select；若列表仍是删除前的，
            # <<ListboxSelect>> 会用失效索引访问已缩短的 presets → IndexError。
            self.preset_listbox.selection_clear(0, tk.END)
            self._populate_list()
            if hasattr(self, "profile_combo"):
                self._refresh_profiles()
            else:
                self._on_select()

    def _preset_dialog(self, title: str, preset: Preset, allow_new_profile: bool = True) -> None:
        dlg = tk.Toplevel(self)
        dlg.title(title)
        # 不再固定 320 高：内容 reqh 约 460，固定高度会把底部“确定”按钮挤扁到看不见文字。
        dlg.geometry("600x700")
        dlg.minsize(540, 600)
        dlg.transient(self)
        dlg.grab_set()

        ttk.Label(dlg, text=T("名称：")).pack(anchor=tk.W, padx=12, pady=(12, 2))
        name = tk.StringVar(value=preset.name)
        name_entry = ttk.Entry(dlg, textvariable=name, width=60)
        name_entry.pack(fill=tk.X, padx=12)
        name_entry.bind("<KeyRelease>", lambda _e: _refresh_preview())

        ttk.Label(dlg, text=T("说明：")).pack(anchor=tk.W, padx=12, pady=(10, 2))
        desc = tk.StringVar(value=preset.description)
        ttk.Entry(dlg, textvariable=desc, width=60).pack(fill=tk.X, padx=12)

        # ---- Profile 选择：使用现有 / 新建独立 Profile ----
        existing = [p.name for p in self.profiles]
        prof = tk.StringVar(value=preset.profile if preset.profile in existing else (existing[0] if existing else "web"))
        new_name = tk.StringVar(value="")
        template = tk.StringVar(value="web")
        # 默认沿用 v1.3.0 的“现有 Profile + 起始层(Patch/Home/...)”流程；
        # 新建独立 Profile 保留为可选项，不再抢占默认路径。
        default_mode = "existing"
        mode = tk.StringVar(value=default_mode)

        pf = ttk.LabelFrame(dlg, text="Profile", padding=8)
        pf.pack(fill=tk.X, padx=12, pady=(12, 0))
        ttk.Radiobutton(pf, text=T("使用现有 Profile"), variable=mode, value="existing",
                        command=lambda: (_toggle_profile(), _refresh_preview())).pack(anchor=tk.W)
        row_existing = ttk.Frame(pf)
        row_existing.pack(fill=tk.X, pady=(2, 4))
        prof_cb = ttk.Combobox(row_existing, textvariable=prof, values=existing,
                               state="readonly", width=30)
        prof_cb.pack(side=tk.LEFT)
        prof_cb.bind("<<ComboboxSelected>>", lambda _e: _refresh_preview())
        ttk.Radiobutton(pf, text=T("新建独立 Profile（与 web/desktop 完全隔离）"),
                        variable=mode, value="new",
                        command=lambda: (_toggle_profile(), _refresh_preview())).pack(anchor=tk.W, pady=(6, 0))
        row_new = ttk.Frame(pf)
        row_new.pack(fill=tk.X, pady=(2, 0))
        ttk.Label(row_new, text=T("新 Profile 名称：")).pack(side=tk.LEFT)
        new_name_entry = tk.Entry(row_new, textvariable=new_name, width=24)
        new_name_entry.pack(side=tk.LEFT, padx=4)
        new_name_entry.bind("<KeyRelease>", lambda _e: _refresh_preview())
        ttk.Label(row_new, text=T("模板来源：")).pack(side=tk.LEFT, padx=(10, 0))
        template_cb = ttk.Combobox(row_new, textvariable=template, values=PROFILE_TEMPLATE_NAMES,
                                   state="readonly", width=12)
        template_cb.pack(side=tk.LEFT, padx=4)
        template_cb.bind("<<ComboboxSelected>>", lambda _e: _refresh_preview())
        ttk.Label(pf, text=T("说明：新建的 Profile 拥有独立的 node_modules 与配置目录，与 web/desktop 互不干扰。"),
                  style="Sub.TLabel", wraplength=520, justify=tk.LEFT).pack(anchor=tk.W, pady=(4, 0))

        def _toggle_profile() -> None:
            state_existing = tk.NORMAL if mode.get() == "existing" else tk.DISABLED
            state_new = tk.NORMAL if mode.get() == "new" else tk.DISABLED
            for w in row_existing.winfo_children():
                try:
                    w.configure(state=state_existing)
                except Exception:  # noqa: BLE001
                    pass
            for w in row_new.winfo_children():
                try:
                    w.configure(state=state_new)
                except Exception:  # noqa: BLE001
                    pass
            try:
                _refresh_preview()
            except NameError:
                pass

        # ---- 起始配置层 ----
        ttk.Label(dlg, text=T("起始配置层（详见下方说明）：")).pack(anchor=tk.W, padx=12, pady=(12, 2))
        layer_vars = {k: layer_display(k) for k in LAYER_KEYS}
        layer_rev = {v: k for k, v in layer_vars.items()}
        layer = tk.StringVar(value=layer_vars.get(preset.base_layer, layer_vars["patch"]))
        layer_cb = ttk.Combobox(dlg, textvariable=layer, values=[layer_vars[k] for k in LAYER_KEYS],
                                state="readonly", width=30)
        layer_cb.pack(fill=tk.X, padx=12)
        layer_cb.bind("<<ComboboxSelected>>", lambda _e: _refresh_preview())
        help_text = tk.Text(dlg, height=4, wrap=tk.WORD, font=("Microsoft YaHei UI", 9))
        help_text.pack(fill=tk.X, padx=12, pady=(6, 0))
        help_text.insert("1.0", layer_help())
        help_text.configure(state=tk.DISABLED)

        # ---- patch 开关 + 启动命令预览 ----
        no_patch = tk.BooleanVar(value=False)
        ttk.Checkbutton(dlg, text=T("不使用 patch 启动（命令仅 dsh --profile，不生成配置快照）"),
                        variable=no_patch,
                        command=lambda: _refresh_preview()).pack(anchor=tk.W, padx=12, pady=(6, 0))
        ttk.Label(dlg, text=T("启动命令预览"), style="Section.TLabel").pack(anchor=tk.W, padx=12, pady=(8, 2))
        preview = tk.Text(dlg, height=2, font=("Consolas", 9), wrap=tk.WORD,
                          background="#f5f5f5", relief=tk.SOLID, borderwidth=1)
        preview.pack(fill=tk.X, padx=12)
        preview.configure(state=tk.DISABLED)

        def _refresh_preview() -> None:
            pv_prof = (new_name.get().strip() if mode.get() == "new" else prof.get()) or "web"
            parts = ["dsh", "--profile", pv_prof]
            if not no_patch.get():
                ly = layer_rev.get(layer.get(), "patch")
                safe = re.sub(r"[^\w\u4e00-\u9fff-]+", "_", name.get().strip() or T("新预设"))
                order = LAYER_KEYS[:LAYER_KEYS.index(ly) + 1]
                for lk in order:
                    parts += ["--patch", os.path.join("configs", safe + "_" + lk + ".yml")]
            try:
                preview.configure(state=tk.NORMAL)
                preview.delete("1.0", tk.END)
                preview.insert("1.0", " ".join(parts))
                preview.configure(state=tk.DISABLED)
            except tk.TclError:
                pass

        def save() -> None:
            n = name.get().strip()
            if not n:
                messagebox.showwarning(APP_TITLE, T("请填写名称。"), parent=dlg)
                return
            # Profile 解析
            if mode.get() == "new":
                ok, err = create_isolated_profile(new_name.get().strip(), template.get())
                if not ok:
                    messagebox.showerror(APP_TITLE, err, parent=dlg)
                    return
                preset.profile = new_name.get().strip()
                messagebox.showinfo(APP_TITLE,
                                    f"{T('已创建独立 Profile：')}{preset.profile}", parent=dlg)
                self.profiles = discover_profiles()
            else:
                preset.profile = prof.get()
            preset.name, preset.description = n, desc.get().strip()
            new_layer = layer_rev.get(layer.get(), "patch")
            preset.base_layer = new_layer
            if no_patch.get():
                # 用户明确要求“只 dsh --profile，不挂 patch”：不生成快照、清空叠加层。
                preset.patches = []
            else:
                # 真正按 dsh 四层机制：按起始层生成 bundle/profile/home/patch
                # 各层独立快照，并以多个 --patch 依次叠加（argv 顺序=优先级递增）。
                try:
                    snaps = save_layer_snapshots(n, preset.profile, new_layer)
                except Exception as exc:  # noqa: BLE001
                    messagebox.showerror(APP_TITLE, f"{T('生成配置快照失败：\n')}{exc}", parent=dlg)
                    return
                preset.patches = snaps + [p for p in preset.patches if p not in snaps]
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

        btnbar = ttk.Frame(dlg)
        btnbar.pack(fill=tk.X, pady=(10, 14))
        ttk.Button(btnbar, text=T("取消"), command=dlg.destroy).pack(side=tk.RIGHT, padx=(0, 6))
        ttk.Button(btnbar, text=T("确定"), command=save).pack(side=tk.RIGHT, padx=(0, 12))
        _toggle_profile()
        dlg.after(80, _refresh_preview)

    # ---- 配置整理 Tab ----
    def _config_refs(self, rel: str) -> List[str]:
        """返回引用该配置文件的预设名。"""
        try:
            target = os.path.normcase(os.path.abspath(os.path.join(HERE, rel)))
        except Exception:  # noqa: BLE001
            return []
        refs: List[str] = []
        for p in self.presets:
            for raw in p.patches:
                try:
                    rp = os.path.normcase(os.path.abspath(resolve_patch(raw) or raw))
                except Exception:  # noqa: BLE001
                    rp = ""
                if rp == target or os.path.normcase(raw.replace("/", "\\")) == os.path.normcase(rel.replace("/", "\\")):
                    refs.append(p.name)
                    break
        return refs

    def _refresh_organizer(self) -> None:
        if not hasattr(self, "organizer_tree"):
            return
        for row in self.organizer_tree.get_children():
            self.organizer_tree.delete(row)
        try:
            files = [f for f in os.listdir(PATCH_DIR)
                     if f.lower().endswith(".yml") and os.path.isfile(os.path.join(PATCH_DIR, f))]
        except Exception:  # noqa: BLE001
            files = []
        for fn in sorted(files):
            rel = os.path.join("configs", fn)
            abspath = os.path.join(PATCH_DIR, fn)
            layer = config_layer_of(abspath)
            src = ""
            try:
                with open(abspath, "r", encoding="utf-8") as fh:
                    head = "".join(fh.readline() for _ in range(8))
                m = re.search(r"来源\s*Profile[：:]\s*(\S+)", head)
                if m:
                    src = m.group(1)
            except Exception:  # noqa: BLE001
                pass
            refs = self._config_refs(rel)
            self.organizer_tree.insert("", tk.END, values=(
                LAYER_EN.get(layer, layer), fn, src or "-",
                ", ".join(refs) if refs else T("（无）"), rel))
        # 冗余独立 Profile：原生 dsh 的 profile 目录，不放在 configs/ 下，
        # 但确实由本启动器创建/使用；在这里列出以便清理，避免“提示已存在却找不到”。
        try:
            pdirs = sorted(os.listdir(os.path.join(DSH_HOME, "profiles")))
        except Exception:  # noqa: BLE001
            pdirs = []
        for pn in pdirs:
            low = pn.lower()
            if low in SHIPPED_PROFILE_NAMES or low == "rescue":
                continue
            pfull = os.path.join(DSH_HOME, "profiles", pn)
            if not os.path.isdir(pfull) or not os.path.isfile(os.path.join(pfull, "package.json")):
                continue
            marked = os.path.isfile(os.path.join(pfull, "dsh-launcher-created.json"))
            tag = T("本启动器创建") if marked else T("外部创建")
            refs = self._profile_refs(pn)
            self.organizer_tree.insert("", tk.END, values=(
                T("独立 Profile"), pn, tag,
                ", ".join(refs) if refs else T("（无）"), "@profile:" + pn))

    def _organizer_new(self) -> None:
        name = tk.simpledialog.askstring(APP_TITLE, T("新配置名称："), parent=self)
        if not name or not name.strip():
            return
        name = name.strip()
        prof = tk.simpledialog.askstring(APP_TITLE, "Profile:", parent=self)
        if not prof or not prof.strip():
            return
        layers = [f"{k}: {LAYER_ZH[k]}" for k in LAYER_KEYS]
        layer = tk.simpledialog.askstring(APP_TITLE,
                                         T("起始层") + " (" + ",".join(layers) + "):",
                                         parent=self)
        if not layer:
            return
        key = layer.split(":")[0].strip()
        if key not in LAYER_KEYS:
            messagebox.showwarning(APP_TITLE, T("起始层无效。"), parent=self)
            return
        try:
            save_layer_snapshot(name, prof.strip(), key)
            self._refresh_organizer()
            messagebox.showinfo(APP_TITLE, T("配置文件已创建。"), parent=self)
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror(APP_TITLE, f"{T('生成配置快照失败：\n')}{exc}", parent=self)

    def _organizer_rename(self) -> None:
        sel = self.organizer_tree.selection()
        if not sel:
            messagebox.showinfo(APP_TITLE, T("请先选中一个配置文件。"), parent=self)
            return
        rel = str(self.organizer_tree.item(sel[0], "values")[4])
        if rel.startswith("@profile:"):
            messagebox.showinfo(APP_TITLE, T("独立 Profile 不支持在此改名。"), parent=self)
            return
        old = os.path.join(HERE, rel)
        if not os.path.isfile(old):
            messagebox.showwarning(APP_TITLE, T("配置文件不存在。"), parent=self)
            return
        base = os.path.basename(old)
        new_base = tk.simpledialog.askstring(APP_TITLE, T("新配置名称："),
                                             initialvalue=base[:-4], parent=self)
        if not new_base or not new_base.strip():
            return
        new_base = re.sub(r"[^\w\u4e00-\u9fff-]+", "_", new_base.strip()) + ".yml"
        dest = os.path.join(PATCH_DIR, new_base)
        if os.path.abspath(dest) == os.path.abspath(old):
            return
        if os.path.exists(dest):
            messagebox.showwarning(APP_TITLE, T("配置文件已存在。"), parent=self)
            return
        try:
            os.rename(old, dest)
            for p in self.presets:
                p.patches = [("configs\\" + new_base) if (r.replace("/", "\\") == rel.replace("/", "\\"))
                             else r for r in p.patches]
            save_presets(self.presets)
            self._refresh_organizer()
            self._on_select()
            messagebox.showinfo(APP_TITLE, T("配置文件已重命名。"), parent=self)
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror(APP_TITLE, f"{T('重命名配置文件失败：\n')}{exc}", parent=self)

    def _profile_refs(self, name: str) -> List[str]:
        """返回引用该 profile 的预设名。"""
        return [p.name for p in self.presets if p.profile == name]

    def _organizer_delete(self) -> None:
        sel = self.organizer_tree.selection()
        if not sel:
            messagebox.showinfo(APP_TITLE, T("请先选中一个配置文件。"), parent=self)
            return
        rel = str(self.organizer_tree.item(sel[0], "values")[4])
        if rel.startswith("@profile:"):
            pname = rel.split(":", 1)[1]
            if pname.lower() in SHIPPED_PROFILE_NAMES or pname.lower() == "rescue":
                messagebox.showwarning(APP_TITLE, T("系统内置 profile 不允许删除。"), parent=self)
                return
            refs = self._profile_refs(pname)
            if refs:
                messagebox.showwarning(APP_TITLE,
                                       f"{T('该 Profile 仍被这些预设引用：')}{', '.join(refs)}", parent=self)
                return
            if not messagebox.askyesno(APP_TITLE,
                                       f"{T('确定删除独立 Profile：')}{pname}？", parent=self):
                return
            ok, err = delete_isolated_profile(pname)
            if ok:
                self.profiles = discover_profiles()
                self._refresh_organizer()
                messagebox.showinfo(APP_TITLE, T("独立 Profile 已删除。"), parent=self)
            else:
                messagebox.showerror(APP_TITLE, f"{T('删除独立 Profile 失败：\n')}{err}", parent=self)
            return
        abspath = os.path.join(HERE, rel)
        refs = self._config_refs(rel)
        msg = f"{T('确定删除配置文件')}{os.path.basename(abspath)}？"
        if refs:
            msg += "\n" + T("仍被这些预设引用：") + ", ".join(refs)
        if not messagebox.askyesno(APP_TITLE, msg, parent=self):
            return
        try:
            if os.path.isfile(abspath):
                os.remove(abspath)
            for p in self.presets:
                p.patches = [r for r in p.patches
                             if os.path.normcase(r.replace("/", "\\")) != os.path.normcase(rel.replace("/", "\\"))]
            save_presets(self.presets)
            self._refresh_organizer()
            self._on_select()
            messagebox.showinfo(APP_TITLE, T("配置文件已删除。"), parent=self)
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror(APP_TITLE, f"{T('删除配置文件失败：\n')}{exc}", parent=self)

    def _build_organizer_tab(self, parent: ttk.Frame) -> None:
        ttk.Label(parent, text=T("按四层维度整理 configs/ 下的配置文件。可新建、重命名、删除、打开。"),
                  style="Sub.TLabel", wraplength=620, justify=tk.LEFT).pack(anchor=tk.W, pady=(0, 8))
        box = ttk.Frame(parent)
        box.pack(fill=tk.BOTH, expand=True)
        cols = ("layer", "file", "profile", "refs", "path")
        self.organizer_tree = ttk.Treeview(box, columns=cols, show="headings", selectmode="browse")
        for key, label, width in (("layer", T("起始层"), 90), ("file", T("配置名"), 220),
                                  ("profile", T("来源 Profile："), 130),
                                  ("refs", T("被引用的预设"), 180), ("path", T("文件"), 220)):
            self.organizer_tree.heading(key, text=label)
            self.organizer_tree.column(key, width=width, anchor=tk.W)
        self.organizer_tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        osb = ttk.Scrollbar(box, orient=tk.VERTICAL, command=self.organizer_tree.yview)
        osb.pack(side=tk.RIGHT, fill=tk.Y)
        self.organizer_tree.configure(yscrollcommand=osb.set)
        bar = ttk.Frame(parent)
        bar.pack(fill=tk.X, pady=(8, 0))
        ttk.Button(bar, text=T("＋ 新建"), command=self._organizer_new).pack(side=tk.LEFT)
        ttk.Button(bar, text=T("重命名"), command=self._organizer_rename).pack(side=tk.LEFT, padx=(4, 0))
        ttk.Button(bar, text=T("删除"), command=self._organizer_delete).pack(side=tk.LEFT, padx=(4, 0))
        ttk.Button(bar, text=T("打开文件"), command=lambda: self._organizer_open()).pack(side=tk.LEFT, padx=(4, 0))
        ttk.Button(bar, text=T("刷新"), command=self._refresh_organizer).pack(side=tk.LEFT, padx=(4, 0))
        self._refresh_organizer()

    def _organizer_open(self) -> None:
        sel = self.organizer_tree.selection()
        if not sel:
            messagebox.showinfo(APP_TITLE, T("请先选中一个配置文件。"), parent=self)
            return
        rel = str(self.organizer_tree.item(sel[0], "values")[4])
        if rel.startswith("@profile:"):
            pname = rel.split(":", 1)[1]
            folder = os.path.join(DSH_HOME, "profiles", pname)
            if os.path.isdir(folder):
                self._open_file(folder)
            return
        self._open_file(os.path.join(HERE, rel))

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
            messagebox.showerror(APP_TITLE, f"{T('无法打开文件：\n')}{exc}")

    def _open_url(self, url: str) -> None:
        try:
            if sys.platform == "win32":
                os.startfile(url)  # type: ignore[attr-defined]
            else:
                import webbrowser
                webbrowser.open(url)
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror(APP_TITLE, f"{T('无法打开链接：\n')}{exc}")

    # ---- 启动 ----
    def launch(self) -> None:
        preset = self._current_preset()
        if not preset:
            return
        dsh_exe, is_electron = find_dsh()
        if not dsh_exe:
            messagebox.showerror(APP_TITLE, T("未在 PATH 中找到 dsh 命令。\n请确认 DSH CLI 已安装并加入 PATH，或从能运行 dsh 的终端启动本工具。"))
            return
        profile = self.profile_combo.get() or preset.profile
        # 启动前自愈：旧版独立 profile（克隆 bundle 但无 node_modules）会导致
        # 插件全部 skip；自动补一个指向 web 的 junction 共享已装插件。
        ensure_profile_plugin_access(profile)
        patches = self._current_patch_refs()
        port = self._current_port()
        # "auto"：启动时才真正向 OS 要一个空闲端口（避免预览与实际不一致的窗口期）
        if port.lower() == "auto":
            port = str(pick_free_port())
            self.port_var.set(port)
        no_open = self.no_open_var.get() if hasattr(self, "no_open_var") else False
        if is_electron and (port or no_open):
            messagebox.showwarning(APP_TITLE,
                T("当前 PATH 中的 dsh 是桌面版包装器，不支持自定义端口 / 不打开浏览器选项。\n")
                 + T("这些设置可能被忽略。建议安装真实的 DSH CLI 并放在 PATH 靠前位置。"))
        cmd = build_command(profile, patches, port, no_open)
        # 端口占用预检：dsh 默认 3080，多个实例争同一端口会静默失败
        effective_port = 3080 if (not port or port.lower() == "auto") else None
        if port and port.isdigit():
            effective_port = int(port)
        if effective_port is not None and port_in_use(effective_port):
            # 端口被占用必须换端口，否则 dsh 会静默失败（点启动没反应）
            choice = messagebox.askyesno(
                APP_TITLE,
                f"{T('端口 ')}{effective_port}{T(' 已被占用（可能已有 dsh 实例在跑）。\n\n')}"
                 + T("是否自动换一个空闲端口启动？\n")
                 + T("· 是(Y)：换端口启动（推荐）\n")
                 + T("· 否(N)：取消本次启动"))
            if not choice:
                return
            port = str(pick_free_port())
            self.port_var.set(port)
            no_open = self.no_open_var.get() if hasattr(self, "no_open_var") else False
            cmd = build_command(profile, patches, port, no_open)
        # 把当前端口/no-open 固化回预设并持久化，方便下次复用同一套启动参数
        preset.port, preset.no_open = port, no_open
        save_presets(self.presets)
        # Windows 上 dsh 是 .cmd 文件，CreateProcess 无法按裸名 "dsh" 找到它，
        # 必须用 shutil.which 返回的完整路径（含扩展名）启动。
        cmd[0] = dsh_exe
        missing = [raw for raw in patches if resolve_patch(raw) is None]
        if missing:
            ok = messagebox.askyesno(APP_TITLE, T("以下 patch 未找到，仍要继续吗？\n\n") + "\n".join(missing)
                                     + T("\n\n原样传给 dsh 可能导致启动失败。"))
            if not ok:
                return
        show_console = self.show_console_var.get() if hasattr(self, "show_console_var") else False
        try:
            if sys.platform == "win32" and show_console:
                # 用可见 PowerShell 窗口启动：-NoExit 让窗口在 dsh 退出后仍保持打开，
                # 便于阅读日志和手动关闭。dsh 是 .CMD，用 & 调用；参数逐个单引号包裹。
                inner = ("Set-Location " + ps_quote(LAUNCH_CWD) + "; "
                         "$host.UI.RawUI.WindowTitle = " + ps_quote("DSH Web - " + profile) + "; "
                         "& " + ps_quote(cmd[0]) + " " + " ".join(ps_quote(a) for a in cmd[1:]))
                subprocess.Popen(["powershell", "-NoProfile", "-NoExit", "-Command", inner],
                                 cwd=LAUNCH_CWD, creationflags=subprocess.CREATE_NEW_CONSOLE)
            else:
                # 关键修复：给 dsh 一个独立控制台。GUI 继承父句柄时没有控制台，
                # .CMD 子进程会静默失败（表现就是“点了启动没反应”）。
                flags = subprocess.CREATE_NEW_CONSOLE if sys.platform == "win32" else 0
                subprocess.Popen(cmd, cwd=LAUNCH_CWD, creationflags=flags)
            log = os.path.join(HERE, "launch_history.log")
            with open(log, "a", encoding="utf-8") as fh:
                mode = T("PowerShell窗口") if show_console else T("独立控制台")
                fh.write(f"{datetime.now():%Y-%m-%d %H:%M:%S}  [{mode}]  {subprocess.list2cmdline(cmd)}\n")
            port_hint = f"{T('，端口 ')}{port}" if port else T("（默认 3080）")
            if show_console:
                messagebox.showinfo(APP_TITLE,
                    f"{T('已在新 PowerShell 窗口启动 DSH Web')}{port_hint}。\n\n"
                     + T("窗口会保持打开，可查看日志；关闭该窗口即停止这个 dsh 实例。"))
            else:
                messagebox.showinfo(APP_TITLE,
                    f"{T('已启动 DSH Web 会话')}{port_hint}{T('。\n请查看新打开的控制台/浏览器窗口。\n\n')}"
                     + T("若没看到浏览器或怀疑启动失败，请在上方勾选“用可见 PowerShell 窗口启动”后重试，以查看具体错误。"))
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror(APP_TITLE, f"{T('启动失败：\n')}{exc}")


def run_preset_headless(name: str, port: str = "", no_open: bool = True) -> None:
    """开机启动/服务用的无 GUI 启动：按名字找预设，直接拉起 dsh 并等待。"""
    preset = next((p for p in load_presets() if p.name == name), None)
    if preset is None:
        preset = load_presets()[0] if load_presets() else Preset("web")
    profile = preset.profile
    # 与 GUI 启动一致：开机启动/服务拉起独立 profile 时也自愈 node_modules
    ensure_profile_plugin_access(profile)
    eff_port = port or preset.port
    if eff_port.lower() == "auto":
        eff_port = str(pick_free_port())
    cmd = build_command(profile, preset.patches, eff_port, no_open or preset.no_open)
    dsh_exe, _ = find_dsh()
    if dsh_exe:
        cmd[0] = dsh_exe
    try:
        subprocess.run(cmd, cwd=LAUNCH_CWD)
    except Exception:  # noqa: BLE001
        pass


def main() -> None:
    argv = sys.argv[1:]
    if "--autostart-config" in argv:
        idx = argv.index("--autostart-config")
        cfg_path = argv[idx + 1] if idx + 1 < len(argv) else ""
        cfg = {}
        try:
            with open(cfg_path, "r", encoding="utf-8-sig") as fh:
                cfg = json.load(fh)
        except Exception:  # noqa: BLE001
            pass
        run_preset_headless(cfg.get("preset", ""), cfg.get("port", ""),
                            cfg.get("no_open", True))
        return
    if "--run-preset" in argv:
        idx = argv.index("--run-preset")
        name = argv[idx + 1] if idx + 1 < len(argv) else ""
        port = ""
        no_open = True
        if "--port" in argv:
            pi = argv.index("--port")
            if pi + 1 < len(argv):
                port = argv[pi + 1]
        if "--no-open" in argv:
            no_open = True
        run_preset_headless(name, port, no_open)
        return
    LauncherApp().mainloop()


if __name__ == "__main__":
    main()
