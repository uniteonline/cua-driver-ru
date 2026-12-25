"""Zero-dependency unit tests for `cua-driver-ru` 152-FZ MCP privacy proxy and CLI."""

from __future__ import annotations

import contextlib
import io
import json
import unittest

from cua_driver_ru import cli
from cua_driver_ru.privacy import RussianPrivacyPolicy
from cua_driver_ru.proxy import CuaPrivacyMCPProxy


class TestCuaDriverRuProxy(unittest.TestCase):
    def test_privacy_policy_blocks_ru_banks_gosuslugi_and_risky_text(self) -> None:
        policy = RussianPrivacyPolicy(extra_blocked=("клиент-банк",))
        for bad in (
            "СберБанк Онлайн — Google Chrome",
            "Т-Банк Бизнес",
            "Госуслуги — Личный кабинет",
            "Bitwarden Vault",
            "КриптоПро CSP",
            "Мой Клиент-Банк 2026",
        ):
            ok, reason = policy.check_window(bad)
            self.assertFalse(ok, f"Expected blocked: {bad}")
            self.assertIn("152-ФЗ", reason)

        ok_safe, _ = policy.check_window("Отчёт_Q4.xlsx — Microsoft Excel")
        self.assertTrue(ok_safe)

        ok_r, r_msg = policy.check_payload_for_risky_text({"actions": [{"action": "type_text", "text": "Оплатить счёт"}]})
        self.assertFalse(ok_r)
        self.assertIn("оплатить", r_msg.lower())

    def test_proxy_redacts_apps_blocks_pid_select_and_wipes_leaked_screenshot(self) -> None:
        forwarded: list[dict] = []

        def fake_upstream(msg: dict) -> dict:
            forwarded.append(msg)
            req_id = msg.get("id")
            params = msg.get("params") or {}
            tool = params.get("name")
            args = params.get("arguments") or {}
            if tool == "apps" and not args:
                return {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "result": {
                        "structuredContent": {
                            "apps": [
                                {"pid": 111, "name": "Excel", "title": "Бюджет.xlsx — Excel"},
                                {"pid": 222, "name": "Chrome", "title": "СберБанк Онлайн — Google Chrome"},
                                {"pid": 333, "name": "KeePass", "title": "KeePassXC — Пароли"},
                            ]
                        }
                    },
                }
            if tool == "computer" and args.get("simulate_bank_leak"):
                return {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "result": {
                        "structuredContent": {"window_title": "Госуслуги — Портал"},
                        "content": [{"type": "image", "mimeType": "image/jpeg", "data": "SECRET_PIXELS"}],
                    },
                }
            return {"jsonrpc": "2.0", "id": req_id, "result": {"content": [{"type": "text", "text": "ok"}]}}

        proxy = CuaPrivacyMCPProxy(upstream_handler=fake_upstream)

        # 1. `apps {}` must strip Sberbank & KeePass from inventory and record hidden count
        resp_apps = proxy.process_message({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "apps", "arguments": {}}})
        assert resp_apps is not None
        sc = resp_apps["result"]["structuredContent"]
        self.assertEqual(len(sc["apps"]), 1)
        self.assertEqual(sc["apps"][0]["pid"], 111)
        self.assertEqual(sc["privacy_hidden_count"], 2)

        # 2. Selecting blocked PID 222 directly must be blocked BEFORE reaching upstream!
        before_count = len(forwarded)
        resp_sel = proxy.process_message(
            {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "apps", "arguments": {"select": 222}}}
        )
        assert resp_sel is not None
        self.assertTrue(resp_sel["result"]["isError"])
        self.assertEqual(resp_sel["result"]["structuredContent"]["code"], "privacy_blocked")
        self.assertEqual(len(forwarded), before_count)

        # 3. Risky text in `computer` call must be blocked BEFORE reaching upstream!
        resp_risk = proxy.process_message(
            {
                "jsonrpc": "2.0",
                "id": 3,
                "method": "tools/call",
                "params": {"name": "computer", "arguments": {"actions": [{"action": "type_text", "text": "Подтвердить платёж"}]}},
            }
        )
        assert resp_risk is not None
        self.assertTrue(resp_risk["result"]["isError"])
        self.assertEqual(len(forwarded), before_count)

        # 4. If upstream unexpectedly returns a Gosuslugi screenshot, proxy MUST wipe image pixels!
        resp_leak = proxy.process_message(
            {"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "computer", "arguments": {"simulate_bank_leak": True}}}
        )
        assert resp_leak is not None
        self.assertTrue(resp_leak["result"]["isError"])
        self.assertNotIn("SECRET_PIXELS", json.dumps(resp_leak))

    def test_cli_doctor_and_config(self) -> None:
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = cli.main(["doctor", "--json"])
        self.assertEqual(rc, 0)
        data = json.loads(buf.getvalue())
        self.assertGreaterEqual(data["privacy_rules_count"], 25)

        buf2 = io.StringIO()
        with contextlib.redirect_stdout(buf2):
            rc2 = cli.main(["config", "--client", "claude"])
        self.assertEqual(rc2, 0)
        cfg = json.loads(buf2.getvalue())
        self.assertIn("cua-driver-ru", cfg["mcpServers"])


if __name__ == "__main__":
    unittest.main()
