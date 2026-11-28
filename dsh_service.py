#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""DSH Web Launcher 的 Windows 服务包装器（需 pywin32，需管理员安装）。

服务按 service-config.json 里的 profile/port/no-open 拉起 dsh，
停止服务时终止 dsh 进程树。用 dsh_web_launcher.py 的 GUI 管理安装/卸载/启停。
"""
import json
import os
import subprocess
import sys

import win32service
import win32serviceutil
import servicemanager

HERE = os.path.dirname(os.path.abspath(__file__))
CONFIG = os.path.join(HERE, "service-config.json")
SERVICE_NAME = "DshWebLauncher"
PROC = None


def _load_cfg():
    try:
        with open(CONFIG, "r", encoding="utf-8-sig") as fh:
            return json.load(fh)
    except Exception:
        return {}


class DshWebService(win32serviceutil.ServiceFramework):
    _svc_name_ = SERVICE_NAME
    _svc_display_name_ = "DSH Web Launcher"
    _svc_description_ = "按预设配置启动并托管一个 DSH Web 实例"

    def __init__(self, args):
        win32serviceutil.ServiceFramework.__init__(self, args)
        self._stop = False

    def SvcStop(self):
        self.ReportServiceStatus(win32service.SERVICE_STOP_PENDING)
        self._stop = True
        global PROC
        if PROC and PROC.poll() is None:
            subprocess.run(["taskkill", "/PID", str(PROC.pid), "/T", "/F"],
                           capture_output=True, timeout=15)
        self.ReportServiceStatus(win32service.SERVICE_STOPPED)

    def SvcDoRun(self):
        servicemanager.LogMsg(servicemanager.EVENTLOG_INFORMATION_TYPE,
                              servicemanager.PYS_SERVICE_STARTED,
                              (self._svc_name_, ""))
        cfg = _load_cfg()
        profile = cfg.get("profile") or "web"
        port = cfg.get("port") or ""
        no_open = cfg.get("no_open", True)
        dsh = cfg.get("dsh")
        launcher = os.path.join(HERE, "dsh_web_launcher.py")
        cmd = [sys.executable, launcher, "--run-preset", profile]
        if port and port.lower() != "auto":
            cmd += ["--port", str(port)]
        if no_open:
            cmd += ["--no-open"]
        global PROC
        while not self._stop:
            try:
                PROC = subprocess.Popen(cmd, cwd=HERE)
                PROC.wait()
            except Exception as exc:  # noqa: BLE001
                servicemanager.LogErrorMsg("DSH 进程异常: %s" % exc)
            if self._stop:
                break
            import time
            time.sleep(3)  # 崩溃后自动重启，直到服务被停止


if __name__ == "__main__":
    win32serviceutil.HandleCommandLine(DshWebService)
