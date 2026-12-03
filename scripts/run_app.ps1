$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

if (-not (Test-Path ".env")) {
    Write-Error "Falta el archivo .env. Copia .env.example a .env y configura OPENWEBUI_API_KEY y OPENWEBUI_KB_ID."
}

$Python = Join-Path $Root ".venv\Scripts\python.exe"
if (-not (Test-Path $Python)) {
    Write-Host "Creando entorno virtual con uv..."
    uv sync --python 3.12
}

$Port = 8001
Get-Content ".env" | ForEach-Object {
    if ($_ -match "^APP_PORT=(.+)$") { $Port = $Matches[1].Trim() }
}

Write-Host "Iniciando Observatorio INE RAG en http://127.0.0.1:$Port"
& $Python -m uvicorn app.main:app --host 127.0.0.1 --port $Port
