$ErrorActionPreference = 'Stop'
Set-Location (Join-Path $PSScriptRoot '..')
$python = Join-Path (Get-Location) 'backend/.venv/Scripts/python.exe'
if (Test-Path 'backend/.venv311/Scripts/python.exe') {
    $python = Join-Path (Get-Location) 'backend/.venv311/Scripts/python.exe'
}
if (!(Test-Path $python)) { throw 'Create backend/.venv first; see IMPLEMENTATION.md.' }
$data = Join-Path (Get-Location) 'workspace-data'
$env:FINTRACK_TOKEN = 'fintrack-dev-local'
$worker = Start-Process -FilePath $python -ArgumentList @('backend/server.py', '--port', '8765', '--data', ('"' + $data + '"')) -WindowStyle Hidden -PassThru
try {
    npm.cmd run dev
} finally {
    if (!$worker.HasExited) { Stop-Process -Id $worker.Id }
    Remove-Item Env:FINTRACK_TOKEN -ErrorAction SilentlyContinue
}
