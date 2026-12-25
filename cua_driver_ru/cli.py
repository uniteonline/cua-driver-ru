"""CLI for `cua-driver-ru` (`mcp`, `doctor`, `config`)."""

from __future__ import annotations

import argparse
import getpass
import importlib.util
import json
import platform
import subprocess
import sys
from typing import Any

from cua_driver_ru.privacy import RussianPrivacyPolicy
from cua_driver_ru.proxy import CuaPrivacyMCPProxy, find_upstream_cua_driver


def _configure_utf8() -> None:
    for stream in (sys.stdout, sys.stderr):
        reconf = getattr(stream, "reconfigure", None)
        if callable(reconf):
            try:
                reconf(encoding="utf-8", errors="replace")
            except Exception:
                pass


def _get_version(bin_path: str) -> str:
    try:
        proc = subprocess.run(
            [bin_path, "--version"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=5.0,
            check=False,
        )
        out = (proc.stdout or proc.stderr or "").strip()
        return out.splitlines()[0].strip() if out else "installed"
    except Exception:
        return "installed"


def run_doctor(*, json_output: bool = False, binary_path: str = "") -> int:
    cua_bin = find_upstream_cua_driver(binary_path)
    cua_ver = _get_version(cua_bin) if cua_bin else ""
    policy = RussianPrivacyPolicy.from_env()
    try:
        username = getpass.getuser()
    except Exception:
        username = ""
    non_ascii_user = any(ord(ch) > 127 for ch in username)
    has_skydive = importlib.util.find_spec("voice_pc_agent") is not None

    report: dict[str, Any] = {
        "os": f"{platform.system()} {platform.release()} ({sys.platform})",
        "python": platform.python_version(),
        "username": username,
        "non_ascii_username_warning": non_ascii_user,
        "cua_driver_installed": bool(cua_bin),
        "cua_driver_path": cua_bin or "",
        "cua_driver_version": cua_ver,
        "privacy_rules_count": len(policy.blocked_patterns),
        "risky_keywords_count": len(policy.risky_keywords),
        "ru_open_skydive_detected": has_skydive,
    }

    if json_output:
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0

    print("=== cua-driver-ru — Диагностика Windows / MCP (152-ФЗ Privacy Proxy) ===")
    print(f"ОС / Python       : {report['os']} · Python {report['python']}")
    print(
        f"Cua Driver (MIT)  : {'OK — ' + cua_ver + ' (' + cua_bin + ')' if cua_bin else 'НЕ УСТАНОВЛЕН (запустите install-cua-driver-ru.bat)'}"
    )
    print(
        f"PrivacyGuard 152-ФЗ: {report['privacy_rules_count']} правил банков/Госуслуг/паролей · "
        f"{report['risky_keywords_count']} стоп-слов"
    )
    print(
        f"Связка Skydive    : {'voice_pc_agent найден!' if has_skydive else 'опционально: github.com/uniteonline/ru-open-skydive'}"
    )
    if non_ascii_user:
        print(
            f"[!] Внимание: имя пользователя Windows «{username}» содержит кириллицу/не-ASCII. "
            "Используйте UTF-8 консоль (chcp 65001) при запуске cua-driver (см. trycua/cua#9392)."
        )
    print(
        "API без VPN в РФ  : Modelseed (200+ бесплатных кредитов, DeepSeek / Claude / GPT) -> "
        "https://console.modelseed.dev/sign-up?tool=cua-driver-ru&utm_source=github&utm_medium=cli&utm_campaign=cua-driver-ru"
    )
    return 0


def run_config(client: str) -> int:
    py_exe = sys.executable or "python"
    if client in {"claude", "cursor"}:
        snippet = {
            "mcpServers": {
                "cua-driver-ru": {
                    "command": py_exe,
                    "args": ["-m", "cua_driver_ru", "mcp"],
                    "env": {
                        "PYTHONUTF8": "1",
                        "CUA_RU_EXTRA_BLOCKED": "клиент-банк,1с:бухгалтерия",
                    },
                }
            }
        }
        print(json.dumps(snippet, ensure_ascii=False, indent=2))
        return 0

    if client == "codex":
        print("[mcp_servers.cua_driver_ru]")
        print(f'command = "{py_exe.replace(chr(92), "/")}"')
        print('args = ["-m", "cua_driver_ru", "mcp"]')
        print('env = { PYTHONUTF8 = "1" }')
        return 0

    # skydive pairing
    print("# Связка ru-open-skydive v0.4.0 + cua-driver-ru (фоновый режим без захвата мыши):")
    print("AGENT_PRESET=modelseed")
    print("MODELSEED_REGION=ru")
    print("AGENT_BACKEND=cua")
    print("# Запуск плавающей панели HUD с фоновым режимом:")
    print("python -m voice_pc_agent --preset modelseed --backend cua --hud")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="cua-driver-ru",
        description="cua-driver-ru — русскоязычная MIT-обёртка и 152-ФЗ Privacy Proxy для Cua Driver (Windows/MCP).",
    )
    sub = parser.add_subparsers(dest="command")

    p_mcp = sub.add_parser("mcp", help="Запустить MCP stdio-прокси с защитой банков РФ и Госуслуг.")
    p_mcp.add_argument("--cua-driver-path", default="", help="Явный путь к бинарнику cua-driver.exe.")
    p_mcp.add_argument("--allow-risky", action="store_true", help="Разрешить текстовые команды с рискованными словами.")

    p_doc = sub.add_parser("doctor", help="Проверить cua-driver, UTF-8, кириллицу и связку с ru-open-skydive.")
    p_doc.add_argument("--json", action="store_true", dest="json_output", help="Вывод в формате JSON.")
    p_doc.add_argument("--cua-driver-path", default="", help="Явный путь к бинарнику cua-driver.exe.")

    p_cfg = sub.add_parser("config", help="Показать готовый MCP-конфиг для Claude Code / Cursor / Codex / ru-open-skydive.")
    p_cfg.add_argument("--client", choices=("claude", "cursor", "codex", "skydive"), default="claude")

    return parser


def main(argv: list[str] | None = None) -> int:
    _configure_utf8()
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "mcp":
        proxy = CuaPrivacyMCPProxy(
            allow_risky=bool(args.allow_risky),
            binary_path=str(args.cua_driver_path or ""),
        )
        return proxy.serve_stdio()
    if args.command == "doctor":
        return run_doctor(json_output=bool(args.json_output), binary_path=str(args.cua_driver_path or ""))
    if args.command == "config":
        return run_config(str(args.client))

    parser.print_help()
    return 0
