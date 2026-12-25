"""Stdio JSON-RPC 2.0 MCP Privacy Proxy sitting in front of upstream `cua-driver mcp`.

Intercepts both requests and responses between any MCP host (Claude Code, Cursor, Codex,
or `ru-open-skydive`) and the real Rust `cua-driver` binary:
  1. Redacts protected Russian banking / Gosuslugi / CryptoPro / password-manager windows
     from `apps` listings while remembering blocked PIDs locally.
  2. Hard-blocks `apps {"select": PID}` / `{"launch": ...}` and `browser {"pid": ...}`
     targeting any blocked PID or protected app name BEFORE reaching `cua-driver`.
  3. Blocks risky text inputs (`оплатить`, `перевести`, `rm -rf`, etc.) in background mode
     unless explicitly allowed (`CUA_RU_ALLOW_RISKY=1`).
  4. Inspects `computer` / `browser` responses and strips screenshot bytes if a protected
     window title appears unexpectedly.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, Callable, TextIO

from cua_driver_ru.privacy import RussianPrivacyPolicy

UpstreamHandlerFn = Callable[[dict[str, Any]], dict[str, Any] | None]


def find_upstream_cua_driver(explicit_path: str = "") -> str | None:
    """Locate the installed official `cua-driver` binary (never recursing to `cua-driver-ru`)."""
    candidates: list[str] = []
    if explicit_path and explicit_path.strip():
        candidates.append(explicit_path.strip())
    env_p = os.environ.get("CUA_DRIVER_PATH", "").strip()
    if env_p:
        candidates.append(env_p)

    for name in ("cua-driver", "cua-driver.exe"):
        found = shutil.which(name)
        if found:
            candidates.append(found)

    try:
        home: Path | None = Path.home()
    except RuntimeError:
        home = None
    local_app = Path(os.environ.get("LOCALAPPDATA", "")) if os.environ.get("LOCALAPPDATA") else None

    extra: list[Path] = []
    if home is not None:
        exe = "cua-driver.exe" if sys.platform == "win32" else "cua-driver"
        extra.extend([home / ".local" / "bin" / exe, home / ".cua" / "bin" / exe, home / ".cargo" / "bin" / exe])
    if local_app is not None:
        extra.extend([local_app / "cua-driver" / "cua-driver.exe", local_app / "Programs" / "cua-driver" / "cua-driver.exe"])
    for p in extra:
        if p.is_file():
            candidates.append(str(p))

    for cand in candidates:
        p = Path(cand)
        if p.is_file():
            return str(p)
        w = shutil.which(cand)
        if w:
            return w
    return None


def _mcp_error_response(req_id: Any, message: str) -> dict[str, Any]:
    return {
        "jsonrpc": "2.0",
        "id": req_id,
        "result": {
            "isError": True,
            "content": [{"type": "text", "text": message}],
            "structuredContent": {"blocked": True, "code": "privacy_blocked", "message": message},
        },
    }


class CuaPrivacyMCPProxy:
    """Stateful JSON-RPC 2.0 MCP filter wrapping `cua-driver mcp` with Russian 152-FZ safety."""

    def __init__(
        self,
        *,
        policy: RussianPrivacyPolicy | None = None,
        allow_risky: bool = False,
        upstream_handler: UpstreamHandlerFn | None = None,
        binary_path: str = "",
        extra_args: tuple[str, ...] = (),
    ) -> None:
        self.policy = policy or RussianPrivacyPolicy.from_env()
        self.allow_risky = allow_risky or (os.environ.get("CUA_RU_ALLOW_RISKY", "").strip().lower() in {"1", "true", "yes"})
        self._upstream_handler = upstream_handler
        self.binary_path = binary_path
        self.extra_args = tuple(extra_args)
        self._proc: subprocess.Popen[bytes] | None = None
        self._blocked_pids: dict[int, str] = {}
        self._pid_titles: dict[int, str] = {}
        self._selected_pid: int | None = None

    def _ensure_upstream_proc(self) -> subprocess.Popen[bytes]:
        if self._proc is not None:
            return self._proc
        bin_path = find_upstream_cua_driver(self.binary_path)
        if not bin_path:
            raise RuntimeError(
                "Бинарник cua-driver не найден. Запустите `install-cua-driver-ru.bat` "
                "или `irm https://cua.ai/driver/install.ps1 | iex`."
            )
        self._proc = subprocess.Popen(
            [bin_path, "mcp", *self.extra_args],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=sys.stderr,
        )
        return self._proc

    def close(self) -> None:
        if self._proc is not None:
            try:
                if self._proc.stdin:
                    self._proc.stdin.close()
            except Exception:
                pass
            try:
                self._proc.terminate()
                self._proc.wait(timeout=3.0)
            except Exception:
                try:
                    self._proc.kill()
                except Exception:
                    pass
            self._proc = None

    def _forward_to_upstream(self, message: dict[str, Any]) -> dict[str, Any] | None:
        if self._upstream_handler is not None:
            return self._upstream_handler(message)

        proc = self._ensure_upstream_proc()
        assert proc.stdin is not None and proc.stdout is not None
        proc.stdin.write((json.dumps(message, ensure_ascii=False) + "\n").encode("utf-8"))
        proc.stdin.flush()

        # JSON-RPC notifications (no "id") expect no response.
        if "id" not in message:
            return None

        req_id = message["id"]
        while True:
            raw = proc.stdout.readline()
            if not raw:
                return None
            line = raw.decode("utf-8", errors="replace").strip()
            if not line or not line.startswith("{"):
                continue
            try:
                parsed = json.loads(line)
            except json.JSONDecodeError:
                continue
            if parsed.get("id") == req_id:
                return parsed

    def process_message(self, message: dict[str, Any]) -> dict[str, Any] | None:
        """Filter one incoming MCP JSON-RPC request/notification and sanitize upstream response."""
        method = str(message.get("method", ""))
        req_id = message.get("id")

        if method == "tools/call":
            params = message.get("params") if isinstance(message.get("params"), dict) else {}
            tool_name = str(params.get("name", "")).strip().lower()
            args = params.get("arguments") if isinstance(params.get("arguments"), dict) else {}

            blocked_msg = self._check_outgoing_tool_call(tool_name, args)
            if blocked_msg is not None:
                return _mcp_error_response(req_id, blocked_msg)

            upstream_resp = self._forward_to_upstream(message)
            if upstream_resp is None:
                return None
            return self._sanitize_tool_response(req_id, tool_name, args, upstream_resp)

        return self._forward_to_upstream(message)

    def _check_outgoing_tool_call(self, tool_name: str, args: dict[str, Any]) -> str | None:
        if tool_name == "apps":
            if "select" in args:
                try:
                    pid = int(args["select"])
                except (TypeError, ValueError):
                    pid = -1
                if pid in self._blocked_pids:
                    return self._blocked_pids[pid]
                title = self._pid_titles.get(pid, "")
                ok, reason = self.policy.check_window(title)
                if not ok:
                    self._blocked_pids[pid] = reason
                    return reason
                self._selected_pid = pid
            if "launch" in args:
                ok, reason = self.policy.check_window(str(args["launch"]))
                if not ok:
                    return reason

        if tool_name in {"computer", "browser"}:
            if args.get("stop"):
                self._selected_pid = None
                return None
            if "pid" in args:
                try:
                    pid = int(args["pid"])
                except (TypeError, ValueError):
                    pid = -1
                if pid in self._blocked_pids:
                    return self._blocked_pids[pid]
            if "app" in args:
                ok, reason = self.policy.check_window(str(args["app"]))
                if not ok:
                    return reason
            if self._selected_pid is not None and self._selected_pid in self._blocked_pids:
                return self._blocked_pids[self._selected_pid]
            if not self.allow_risky:
                ok_r, r_reason = self.policy.check_payload_for_risky_text(args)
                if not ok_r:
                    return r_reason

        return None

    def _sanitize_tool_response(
        self,
        req_id: Any,
        tool_name: str,
        args: dict[str, Any],
        response: dict[str, Any],
    ) -> dict[str, Any]:
        result = response.get("result")
        if not isinstance(result, dict):
            return response

        # 1. Redact protected banking/password windows from `apps {}` inventory and cache blocked PIDs
        if tool_name == "apps" and not args:
            structured = result.get("structuredContent")
            if isinstance(structured, dict):
                for key in ("apps", "windows"):
                    items = structured.get(key)
                    if isinstance(items, list):
                        filtered: list[Any] = []
                        hidden_count = 0
                        for item in items:
                            if not isinstance(item, dict):
                                filtered.append(item)
                                continue
                            pid = item.get("pid")
                            title = str(item.get("title") or item.get("name") or item.get("app") or "")
                            name = str(item.get("name") or item.get("app") or "")
                            combined = f"{name} — {title}" if title and title != name else (title or name)
                            ok, reason = self.policy.check_window(combined)
                            if isinstance(pid, int):
                                self._pid_titles[pid] = combined
                                if not ok:
                                    self._blocked_pids[pid] = reason
                            if ok:
                                filtered.append(item)
                            else:
                                hidden_count += 1
                        structured[key] = filtered
                        if hidden_count:
                            structured["privacy_hidden_count"] = hidden_count

        # 2. Wipe screenshot/content if a protected banking window appears in `computer`/`browser` response
        if tool_name in {"computer", "browser"}:
            structured = result.get("structuredContent")
            title_candidates: list[str] = []
            if isinstance(structured, dict):
                for k in ("window_title", "title", "app", "app_name", "url"):
                    v = structured.get(k)
                    if isinstance(v, str) and v.strip():
                        title_candidates.append(v.strip())
                tabs = structured.get("tabs")
                if isinstance(tabs, list):
                    for tab in tabs:
                        if isinstance(tab, dict) and tab.get("active"):
                            for k in ("title", "url"):
                                if isinstance(tab.get(k), str):
                                    title_candidates.append(tab[k])
            for cand in title_candidates:
                ok, reason = self.policy.check_window(cand)
                if not ok:
                    return _mcp_error_response(req_id, reason)

        return response

    def serve_stdio(self, stdin: TextIO | None = None, stdout: TextIO | None = None) -> int:
        """Run the blocking stdio JSON-RPC proxy loop."""
        in_stream = stdin or sys.stdin
        out_stream = stdout or sys.stdout
        try:
            for raw_line in in_stream:
                line = raw_line.strip()
                if not line:
                    continue
                try:
                    msg = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if not isinstance(msg, dict):
                    continue
                resp = self.process_message(msg)
                if resp is not None:
                    out_stream.write(json.dumps(resp, ensure_ascii=False) + "\n")
                    out_stream.flush()
        finally:
            self.close()
        return 0
