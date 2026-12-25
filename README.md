# `cua-driver-ru` — Русскоязычный MIT-дистрибутив и 152-ФЗ Privacy Proxy для Cua Driver (Windows / MCP)

[![License: MIT](https://img.shields.io/badge/License-MIT-b4e348.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B%20stdlib-38bdf8.svg)](pyproject.toml)
[![Merged in trycua/cua main](https://img.shields.io/badge/Merged%20in%20trycua%2Fcua%20main-PR%20%2310369%20(%609dcbcbd%60)-10b981.svg)](https://github.com/trycua/cua/pull/10369)
[![Upstream: trycua/cua](https://img.shields.io/badge/Upstream-trycua%2Fcua%20(MIT)-a78bfa.svg)](https://github.com/trycua/cua)
[![Paired with ru-open-skydive](https://img.shields.io/badge/Pairs%20with-ru--open--skydive%20v0.4.0-22c55e.svg)](https://github.com/uniteonline/ru-open-skydive)

> **Независимая русскоязычная MIT-обёртка поверх [Cua Driver (`trycua/cua`)](https://github.com/trycua/cua) от контрибьюторов официального ядра.**
> Наш патч исправления Windows-хоткеев для русской раскладки ЙЦУКЕН официально принят в `main` репозитория [`trycua/cua`](https://github.com/trycua/cua/pull/10369) (**PR #10369**, commit `9dcbcbd`, 123/123 CI-проверок пройдены).
> Позволяет Claude Code, Cursor, Codex и голосовому агенту **[ru-open-skydive v0.4.0](https://github.com/uniteonline/ru-open-skydive)** управлять Windows-приложениями **в фоне без захвата вашей физической мыши и фокуса**, при этом жёстко блокируя доступ ИИ к банкам РФ, Госуслугам и менеджерам паролей до того, как хоть один пиксель попадёт в LLM.
>
> **API без VPN в РФ (DeepSeek V4.1 / Claude 5.6 / GPT-6.2):** [Получить 200+ бесплатных тест-кредитов Modelseed →](https://console.modelseed.dev/sign-up?tool=cua-driver-ru&utm_source=github&utm_medium=readme&utm_campaign=cua-driver-ru)
> **Подробный гайд на русском (MCP, 1С, 152-ФЗ и связка с ru-open-skydive v0.4.0):** [cua-driver-ru: локальный MCP-сервер для Windows →](https://modelseed.dev/blog/cua-driver-ru-lokalnyy-mcp-server-upravlenie-windows-ii/?utm_source=github&utm_medium=readme&utm_campaign=cua-driver-ru)

---

## Зачем нужен `cua-driver-ru`, если есть оригинальный `cua-driver`?

Оригинальный [`cua-driver`](https://github.com/trycua/cua/tree/main/libs/cua-driver) — отличный Rust-драйвер для фонового Computer Use (собственный виртуальный курсор + Windows UI Automation), но в российской Windows-среде у него есть 4 практические проблемы:

1. **Нет фильтра российских банков и Госуслуг (152-ФЗ гигиена):** команда `apps {}` и `computer {}` видит и может захватить открытый **СберБанк, Т-Банк, Альфа-Банк, ВТБ, Госуслуги, КриптоПро, Bitwarden, KeePass, MetaMask, Инкогнито**.
2. **Нет стоп-фильтра опасных русскоязычных фоновых команд:** агент в фоне может без спроса ввести/подтвердить `оплатить`, `перевести`, `удалить навсегда`, `подписать эцп`, `rm -rf`.
3. **Нюансы русской Windows:** не-ASCII имена пользователей (`Администратор`, `Иван`, см. `trycua/cua#9392`), кодировка PowerShell (`cp866`/`cp1251` вместо UTF-8) и риск случайно поставить AGPL-плагин `cua-perception`.
4. **Нет готовой связки с русским голосовым управлением и API без VPN.**

**`cua-driver-ru` решает всё это в 0 внешних Python-зависимостей (чистый stdlib, 100% MIT):**

```mermaid
flowchart LR
    Host["Claude Code / Cursor / Codex / ru-open-skydive v0.4"] -->|"MCP stdio JSON-RPC 2.0"| Proxy["cua-driver-ru mcp (152-ФЗ Privacy Proxy)"]
    Proxy -->|"Блокирует Сбер / Госуслуги / Bitwarden / стоп-слова"| Deny["⛔ privacy_blocked (0 байт ушло)"]
    Proxy -->|"Только безопасные окна"| Bin["cua-driver.exe mcp (Rust · UIA · фон без мыши)"]
    Bin -->|"Редактирует apps{} и проверяет скриншоты"| Proxy
```

---

## Быстрая установка на Windows 10/11 (в 1 клик)

1. Скачайте или склонируйте репозиторий:
   ```powershell
   git clone https://github.com/uniteonline/cua-driver-ru.git
   cd cua-driver-ru
   ```
2. Запустите **`install-cua-driver-ru.bat`** (или `.\install-cua-driver-ru.ps1`):
   - Выставит UTF-8 в консоли;
   - Поставит официальный MIT `cua-driver.exe` (без AGPL `cua-perception`);
   - Прогонит `python -m cua_driver_ru doctor`;
   - Покажет готовый MCP-конфиг для Claude Code / Cursor / Codex.

---

## Подключение к Claude Code, Cursor и Codex (drop-in замена `cua-driver mcp`)

Сгенерируйте готовый JSON-фрагмент для вашей среды:

```bash
python -m cua_driver_ru config --client claude
python -m cua_driver_ru config --client cursor
python -m cua_driver_ru config --client codex
```

Пример для `claude_desktop_config.json` / `.mcp.json` / Cursor MCP:

```json
{
  "mcpServers": {
    "cua-driver-ru": {
      "command": "python",
      "args": ["-m", "cua_driver_ru", "mcp"],
      "env": {
        "PYTHONUTF8": "1",
        "CUA_RU_EXTRA_BLOCKED": "клиент-банк,1с:бухгалтерия"
      }
    }
  }
}
```

---

## Комбо с `ru-open-skydive v0.4.0`: голос + плавающий HUD + фон без захвата мыши

Связка **[`ru-open-skydive v0.4.0`](https://github.com/uniteonline/ru-open-skydive)** + **`cua-driver-ru`** даёт на Windows опыт, превосходящий OpenAI Skydive по приватности и многозадачности:

- Говорите голосом по-русски (VAD-автостоп) в плавающую панель **Skydive HUD**;
- Выбираете в верхней полоске HUD переключатель **`🖥 Фон (CUA)`** (или флаг `--backend cua --cua-target "Excel"`);
- Агент управляет Excel / Chrome / Notepad **в фоне** по дереву UIA, пока вы спокойно работаете своей мышью в другом окне;
- Если окно не поддерживает фоновый ввод (`background_unavailable`), `ru-open-skydive` автоматически и бесшовно откатывается на нативный Win32 `SendInput` + подсветку кликов;
- Все запросы к DeepSeek V4.1 Flash / Claude Sonnet 5.6 работают из РФ без VPN через [Modelseed](https://modelseed.dev/docs/ai-api-gateway/?utm_source=github&utm_medium=readme&utm_campaign=cua-driver-ru) или локальный Ollama.

```bash
python -m voice_pc_agent --preset modelseed --backend cua --hud
```

---

## Переменные окружения

| Переменная | Описание |
| --- | --- |
| `CUA_DRIVER_PATH` | Явный путь к `cua-driver.exe` (если не в `PATH`) |
| `CUA_RU_EXTRA_BLOCKED` | Дополнительные защищённые заголовки окон через запятую (например `клиент-банк,зарплата`) |
| `CUA_RU_EXTRA_RISKY` | Дополнительные стоп-слова для блокировки фоновых действий через запятую |
| `CUA_RU_ALLOW_RISKY` | `1` — отключить стоп-фильтр по ключевым словам (фильтр банков и Госуслуг остаётся активным всегда) |

---

## Тестирование (0 внешних зависимостей)

```bash
python -m unittest discover -s tests -v
python -m cua_driver_ru doctor
```

Лицензия: **MIT** (независимый открытый проект; Cua Driver upstream распространяется под MIT в [`trycua/cua`](https://github.com/trycua/cua)).
