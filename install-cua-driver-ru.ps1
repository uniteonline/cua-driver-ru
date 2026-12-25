$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$OutputEncoding = [System.Text.Encoding]::UTF8

Write-Host "========================================================================" -ForegroundColor Cyan
Write-Host "  cua-driver-ru (MIT) — Установщик Cua Driver для Windows + 152-ФЗ Proxy" -ForegroundColor Cyan
Write-Host "========================================================================" -ForegroundColor Cyan

# 1. Проверка уже установленного бинарника cua-driver (только MIT-ядро, без AGPL perception)
$existing = Get-Command cua-driver -ErrorAction SilentlyContinue
if (-not $existing) {
  Write-Host "`n[1/3] Устанавливаем официальный MIT-драйвер Cua Driver (Windows)..." -ForegroundColor Yellow
  irm https://cua.ai/driver/install.ps1 | iex
} else {
  Write-Host "`n[1/3] Cua Driver уже установлен: $($existing.Source)" -ForegroundColor Green
}

# 2. Проверка Python 3.10+ и диагностика cua-driver-ru
Write-Host "`n[2/3] Запускаем диагностику cua-driver-ru doctor (UTF-8, кириллица, 152-ФЗ)..." -ForegroundColor Yellow
$py = (Get-Command py -ErrorAction SilentlyContinue)
if ($py) {
  py -3 -m cua_driver_ru doctor
} else {
  python -m cua_driver_ru doctor
}

# 3. Вывод готовых конфигов MCP (Claude Code / Cursor) и связки с ru-open-skydive
Write-Host "`n[3/3] Готовый MCP-конфиг с защитой банков РФ и Госуслуг (Claude Code / Cursor):" -ForegroundColor Green
if ($py) {
  py -3 -m cua_driver_ru config --client claude
} else {
  python -m cua_driver_ru config --client claude
}

Write-Host "`nСвязка с голосовым агентом ru-open-skydive v0.4.0 (фоновый режим без захвата мыши):" -ForegroundColor Cyan
Write-Host "  python -m voice_pc_agent --preset modelseed --backend cua --hud" -ForegroundColor White
Write-Host "  Репозиторий: https://github.com/uniteonline/ru-open-skydive" -ForegroundColor Gray
