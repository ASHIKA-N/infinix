$ErrorActionPreference = 'Stop'
$backend = Join-Path $PSScriptRoot 'backend'
$frontend = Join-Path $PSScriptRoot 'frontend'
$python = Join-Path $backend '.venv\Scripts\python.exe'
if (!(Test-Path $python) -or !(Test-Path "$frontend\node_modules\vite\bin\vite.js")) {
    throw 'Install the backend and frontend dependencies first. See README.md.'
}
$ui = $null
$existingUI = Get-NetTCPConnection -LocalPort 5173 -State Listen -ErrorAction SilentlyContinue
if ($existingUI) {
    $source = Invoke-WebRequest -UseBasicParsing 'http://localhost:5173/src/App.jsx' -TimeoutSec 3
    if (!$source.Content.Contains('canteen_student_token')) { throw 'Port 5173 is occupied by another app.' }
}
if (Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue) {
    if ($existingUI -and (Invoke-RestMethod 'http://localhost:5173/api/menu' -TimeoutSec 3)) {
        Write-Output 'Already running at http://localhost:5173'
        return
    }
    throw 'Port 8000 is occupied. Check your backend terminal.'
}
Push-Location $backend
try {
    & $python -m alembic upgrade head
    if ($LASTEXITCODE) { throw 'Database migration failed.' }
    & $python -m app.seed
    if ($LASTEXITCODE) { throw 'Could not seed demo data.' }
} finally {
    Pop-Location
}
$api = Start-Process -FilePath $python -WorkingDirectory $backend -ArgumentList '-m uvicorn app.main:app --host 127.0.0.1 --port 8000' -WindowStyle Hidden -PassThru -RedirectStandardError "$backend\.venv\api.log"
try {
    if (!$existingUI) {
        $ui = Start-Process -FilePath 'node.exe' -WorkingDirectory $frontend -ArgumentList 'node_modules/vite/bin/vite.js --strictPort' -WindowStyle Hidden -PassThru -RedirectStandardError "$backend\.venv\vite.log"
    }
    foreach ($attempt in 1..20) {
        Start-Sleep -Seconds 1
        if ($api.HasExited -or $ui.HasExited) { break }
        try {
            $menu = Invoke-RestMethod 'http://localhost:5173/api/menu' -TimeoutSec 3
            if ($null -ne $menu) {
                Write-Output "Running at http://localhost:5173 (API PID $($api.Id))"
                if ($ui) { Write-Output "UI PID $($ui.Id)" }
                return
            }
        } catch { continue }
    }
    throw 'Startup failed. Check backend\.venv\api.log and vite.log.'
} catch {
    foreach ($process in @($api, $ui)) {
        if ($process -and !$process.HasExited) { taskkill.exe /PID $process.Id /T /F }
    }
    throw
}
