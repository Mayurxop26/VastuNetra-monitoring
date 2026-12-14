# VastuNetra - start the app (after setup.ps1 has been run once).
#   Run from the project folder:   powershell -ExecutionPolicy Bypass -File .\start.ps1
# Opens the backend, the AI worker (if the AI part is installed) and the website in their own windows.
# Keep those windows open while using the app; close them to stop it.
$Root = $PSScriptRoot
$Py = Join-Path $Root ".venv\Scripts\python.exe"
if (-not (Test-Path $Py) -or -not (Test-Path (Join-Path $Root ".env"))) {
    Write-Host "Run setup.ps1 first:  powershell -ExecutionPolicy Bypass -File .\setup.ps1" -ForegroundColor Red
    exit 1
}
$Backend = Join-Path $Root "backend"
$Frontend = Join-Path $Root "frontend"

Start-Process powershell -WorkingDirectory $Backend -ArgumentList @(
    "-NoExit", "-Command", "`$Host.UI.RawUI.WindowTitle = 'VastuNetra backend'; & '$Py' -m flask run")

& $Py -c "import torch, vastunetra_ai" 2>$null
if ($LASTEXITCODE -eq 0) {
    Start-Process powershell -WorkingDirectory $Backend -ArgumentList @(
        "-NoExit", "-Command", "`$Host.UI.RawUI.WindowTitle = 'VastuNetra AI worker'; & '$Py' -m flask ai-worker")
} else {
    Write-Host "AI part not installed - skipping the AI worker (photos wait in 'AI analysis')." -ForegroundColor Yellow
}

Start-Process powershell -WorkingDirectory $Frontend -ArgumentList @(
    "-NoExit", "-Command", "`$Host.UI.RawUI.WindowTitle = 'VastuNetra website'; npm run dev")

Write-Host "Starting... the website opens in your browser in a few seconds." -ForegroundColor Green
Start-Sleep -Seconds 8
Start-Process "http://localhost:5173"
