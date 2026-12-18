param([switch]$Installer)
$ErrorActionPreference = 'Stop'
Set-Location (Join-Path $PSScriptRoot '..')
if (!(Get-Command cargo -ErrorAction SilentlyContinue)) {
    throw 'Rust/Cargo with the Windows MSVC toolchain is required for the desktop build.'
}
$iscc = $null
if ($Installer) {
    $iscc = Get-Command ISCC.exe -ErrorAction SilentlyContinue
    if (!$iscc) { throw 'Inno Setup ISCC.exe is required when -Installer is specified.' }
}
$python = Join-Path (Get-Location) 'backend/.venv/Scripts/python.exe'
if (Test-Path 'backend/.venv311/Scripts/python.exe') {
    $python = Join-Path (Get-Location) 'backend/.venv311/Scripts/python.exe'
}
if (!(Test-Path $python)) { throw 'Create backend/.venv first; see IMPLEMENTATION.md.' }
& $python -m pip install -r backend/requirements.txt pyinstaller
if ($LASTEXITCODE) { throw 'Python dependency installation failed.' }
$modelData = (Resolve-Path 'backend/ocr_models').Path + ';ocr_models'
& $python -m PyInstaller --noconfirm --clean --onefile --name fintrack-worker --additional-hooks-dir backend/hooks --collect-data rapidocr --add-data $modelData --hidden-import uvicorn.logging --hidden-import uvicorn.loops.auto --hidden-import uvicorn.protocols.http.auto --hidden-import uvicorn.lifespan.on --distpath backend/dist --workpath backend/build --specpath backend backend/server.py
if ($LASTEXITCODE) { throw 'Worker packaging failed.' }
npm.cmd run bundle
if ($LASTEXITCODE) { throw 'Desktop build failed.' }
$release = Join-Path (Get-Location) 'src-tauri/target/release'
Copy-Item 'backend/dist/fintrack-worker.exe' (Join-Path $release 'fintrack-worker.exe') -Force
Write-Output "Desktop executable and worker are in $release. Keep both files together."
if ($Installer) {
    & $iscc.Source 'scripts/fintrack.iss'
    if ($LASTEXITCODE) { throw 'Installer compilation failed.' }
    Write-Output 'Installer created in release/Fintrack-V2-Setup.exe.'
}
