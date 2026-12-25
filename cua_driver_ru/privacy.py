"""Russian 152-FZ banking, Gosuslugi, CryptoPro & password-manager privacy policy for Cua Driver."""

from __future__ import annotations

import os
import re
from typing import Any, Iterable

DEFAULT_BLOCKED_PATTERNS: tuple[str, ...] = (
    # Russian banks & payment apps
    "сбер",
    "сбербанк",
    "sberbank",
    "т-банк",
    "тинькофф",
    "t-bank",
    "tinkoff",
    "альфа-банк",
    "альфа банк",
    "alfabank",
    "втб",
    "райффайзен",
    "совкомбанк",
    "газпромбанк",
    # Russian government & electronic signature portals
    "госуслуги",
    "gosuslugi",
    "криптопро",
    "cryptopro",
    "налог.ру",
    "nalog.ru",
    "фнс",
    # Password managers & crypto wallets
    "bitwarden",
    "keepass",
    "1password",
    "lastpass",
    "metamask",
    "exodus",
    # Private chats & incognito windows
    "telegram — избранное",
    "telegram - избранное",
    "saved messages",
    "incognito",
    "инкогнито",
    "inprivate",
)

DEFAULT_RISKY_KEYWORDS: tuple[str, ...] = (
    "оплатить",
    "перевести",
    "отправить перевод",
    "подтвердить платеж",
    "подтвердить платёж",
    "подписать эцп",
    "удалить навсегда",
    "форматировать",
    "rm -rf",
    "del /f",
    "format ",
)

_SPACE_RE = re.compile(r"\s+")


def normalize_ru(text: str) -> str:
    return _SPACE_RE.sub(" ", (text or "").strip().casefold()).replace("ё", "е")


class RussianPrivacyPolicy:
    """Evaluates whether an app/window or action is permitted under Russian 152-FZ hygiene."""

    def __init__(
        self,
        blocked_patterns: Iterable[str] | None = None,
        extra_blocked: Iterable[str] = (),
        risky_keywords: Iterable[str] | None = None,
        extra_risky: Iterable[str] = (),
    ) -> None:
        base_blk = DEFAULT_BLOCKED_PATTERNS if blocked_patterns is None else tuple(blocked_patterns)
        self.blocked_patterns = tuple(p.strip() for p in (*base_blk, *extra_blocked) if p.strip())
        self._norm_blocked = tuple((p, normalize_ru(p)) for p in self.blocked_patterns)

        base_rsk = DEFAULT_RISKY_KEYWORDS if risky_keywords is None else tuple(risky_keywords)
        self.risky_keywords = tuple(k for k in (*base_rsk, *extra_risky) if k)
        self._norm_risky = tuple((k, k.casefold().replace("ё", "е")) for k in self.risky_keywords)

    @classmethod
    def from_env(cls) -> "RussianPrivacyPolicy":
        extra_blk = [s.strip() for s in os.environ.get("CUA_RU_EXTRA_BLOCKED", "").split(",") if s.strip()]
        extra_rsk = [s.strip() for s in os.environ.get("CUA_RU_EXTRA_RISKY", "").split(",") if s.strip()]
        return cls(extra_blocked=extra_blk, extra_risky=extra_rsk)

    def check_window(self, title_or_app: str) -> tuple[bool, str]:
        """Return `(True, 'OK')` if allowed, else `(False, Russian explanation)`."""
        raw = (title_or_app or "").strip()
        if not raw:
            return True, "OK"
        norm = normalize_ru(raw)
        for orig, pat in self._norm_blocked:
            if pat and pat in norm:
                return (
                    False,
                    f"Заблокировано cua-driver-ru (PrivacyGuard 152-ФЗ): окно/приложение «{raw}» совпало с правилом «{orig}».",
                )
        return True, "OK"

    def check_payload_for_risky_text(self, payload: Any) -> tuple[bool, str]:
        """Return `(True, 'OK')` if safe, else `(False, reason)` when destructive/payment keywords appear."""
        strings: list[str] = []

        def _walk(val: Any) -> None:
            if isinstance(val, str):
                strings.append(val)
            elif isinstance(val, dict):
                for v in val.values():
                    _walk(v)
            elif isinstance(val, (list, tuple)):
                for v in val:
                    _walk(v)

        _walk(payload)
        hay = " ".join(strings).casefold().replace("ё", "е")
        for orig, kw in self._norm_risky:
            if kw in hay:
                return (
                    False,
                    f"Заблокировано cua-driver-ru: обнаружено опасное ключевое слово «{orig.strip()}» в фоновой команде.",
                )
        return True, "OK"
