# Launch Streamlit UI against Azure using .env (DATABASE_CONNECTION_STRING).
# Usage (from anywhere; script cds to repo root):
#   .\run-streamlit-azure.ps1
#   .\run-streamlit-azure.ps1 -Port 8515

param(
  [int]$Port = 8502
)

$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

Get-Content .\.env | ForEach-Object {
  if ($_ -match '^\s*#' -or $_ -notmatch '=') { return }
  $n,$v = $_ -split '=',2
  Set-Item -Path ("Env:" + $n.Trim()) -Value $v.Trim()
}

$cs = $env:DATABASE_CONNECTION_STRING
if ($cs -match 'Pwd=([^;]+)') { $env:AZURE_SQL_PASSWORD = $Matches[1] }
if ($cs -match 'Uid=([^;]+)') { $env:AZURE_SQL_USER = $Matches[1] }
if ($cs -match 'Database=([^;]+)') { $env:AZURE_SQL_DATABASE = $Matches[1] }
if ($cs -match 'Server=tcp:([^,;]+)') { $env:AZURE_SQL_SERVER = $Matches[1] }
$env:V2G_DB_BACKEND = "azure"

Write-Host "PASSWORD_SET=$([bool]$env:AZURE_SQL_PASSWORD) BACKEND=$env:V2G_DB_BACKEND SERVER=$env:AZURE_SQL_SERVER DB=$env:AZURE_SQL_DATABASE PORT=$Port"
# Stay on repo root so paths like src\ui\... resolve; connection.py also reads DATABASE_CONNECTION_STRING.
python -m streamlit run src\ui\Dashboard.py --server.port $Port --server.fileWatcherType none
