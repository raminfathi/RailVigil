<#
.SYNOPSIS
    Launches the full RailVigil 3-service stack on Windows (Go Vital Engine + Python Perception Worker + React ETCS Cab DMI).

.EXAMPLE
    .\scripts\run_all.ps1
    .\scripts\run_all.ps1 -Source webcam
    .\scripts\run_all.ps1 -Source video -VideoPath sample_data\test.mp4
    .\scripts\run_all.ps1 -Source webcam -Engine yolo-onnx -OnnxWeights py-perception-worker\models\best.onnx
#>

param(
    [ValidateSet("replay", "webcam", "video")]
    [string]$Source = "replay",

    [string]$VideoPath = "",

    [ValidateSet("mediapipe", "yolo-onnx")]
    [string]$Engine = "mediapipe",

    [string]$OnnxWeights = "",

    [string]$DriverId = "default_driver",

    [switch]$RawView
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$PyExe = Join-Path $Root "py-perception-worker\.venv\Scripts\python.exe"
$GoDir = Join-Path $Root "go-vital-engine"
$WebDir = Join-Path $Root "web-cab-dmi"

if (-not (Test-Path $PyExe)) {
    Write-Error "Python venv not found at $PyExe. Run: python -m venv py-perception-worker\.venv && pip install -r py-perception-worker\requirements.txt"
}

$pyArgs = @(
    "-m", "app.main",
    "--source", $Source,
    "--engine", $Engine,
    "--driver-id", $DriverId,
    "--headless",
    "--ws-url", "ws://127.0.0.1:8080/ws/perception",
    "--api-url", "http://127.0.0.1:8080"
)
if (-not $RawView) { $pyArgs += "--privacy" }
if ($Source -eq "video") {
    if (-not $VideoPath) { Write-Error "Provide -VideoPath when using -Source video." }
    $pyArgs += @("--path", $VideoPath, "--loop")
}
if ($Engine -eq "yolo-onnx" -and $OnnxWeights) {
    $pyArgs += @("--onnx-weights", $OnnxWeights)
}
$pyArgLine = $pyArgs -join " "

Write-Host "[1/3] Starting Go Vital Safety Engine on http://127.0.0.1:8080 ..." -ForegroundColor Cyan
Start-Process powershell -ArgumentList "-NoExit", "-Command", "Set-Location '$GoDir'; go run ./cmd/server"

Start-Sleep -Seconds 2

Write-Host "[2/3] Starting Python CPU Perception Worker ($Source / $Engine) ..." -ForegroundColor Cyan
Start-Process powershell -ArgumentList "-NoExit", "-Command", "`$env:PYTHONPATH='$Root\py-perception-worker'; & '$PyExe' $pyArgLine"

Write-Host "[3/3] Starting React ETCS Cab DMI on http://127.0.0.1:5173 ..." -ForegroundColor Cyan
Start-Process powershell -ArgumentList "-NoExit", "-Command", "Set-Location '$WebDir'; npm run dev"

Start-Sleep -Seconds 2
Write-Host ""
Write-Host "RailVigil stack launched!" -ForegroundColor Green
Write-Host "  Cab DMI UI         : http://127.0.0.1:5173"
Write-Host "  Go Health API      : http://127.0.0.1:8080/api/health"
Write-Host "  Prometheus Metrics : http://127.0.0.1:8080/metrics"
