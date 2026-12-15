# Klavyeli fan deneyi: f = fren, d = durdurma, q = bitir ve raporla.
# Kullanim: .\deney.ps1   (normal deney icin: .\deney.ps1 -Normal)
param([switch]$Normal)
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
$python = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if ($Normal) { & $python -m analysis.run_experiment } else { & $python -m analysis.run_experiment --serbest }
