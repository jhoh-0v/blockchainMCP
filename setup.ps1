$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$env:PYTHONUTF8 = '1'
$python = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $python)) {
    python -m venv .venv
    if ($LASTEXITCODE -ne 0) { throw 'Creating the Python environment failed.' }
}
& $python -m pip install -r requirements.txt
if ($LASTEXITCODE -ne 0) { throw 'Dependency installation failed.' }
& $python -m arb init
if ($LASTEXITCODE -ne 0) { throw 'Data indexing failed.' }
if ((Test-Path -LiteralPath 'data\HAMX_replay.zip') -and (Test-Path -LiteralPath 'data\Mriya_audit.zip')) {
    & $python -m arb report
    if ($LASTEXITCODE -ne 0) { throw 'Report build failed.' }
}
Write-Output 'MCP client configuration'
@{ mcpServers = @{ solana_research = @{ command = $python; args = @('-X','utf8',(Join-Path $PSScriptRoot 'server.py')) } } } | ConvertTo-Json -Depth 5
