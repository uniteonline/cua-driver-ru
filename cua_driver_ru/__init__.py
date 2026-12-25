"""cua-driver-ru — Russian MIT distribution & 152-FZ MCP privacy proxy for Cua Driver."""

from cua_driver_ru.privacy import DEFAULT_BLOCKED_PATTERNS, RussianPrivacyPolicy
from cua_driver_ru.proxy import CuaPrivacyMCPProxy, find_upstream_cua_driver

__version__ = "0.1.0"
__all__ = [
    "__version__",
    "DEFAULT_BLOCKED_PATTERNS",
    "RussianPrivacyPolicy",
    "CuaPrivacyMCPProxy",
    "find_upstream_cua_driver",
]
