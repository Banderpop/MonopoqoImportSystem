param(
    [string]$ZBrushExe = ""
)

$ErrorActionPreference = "Stop"
$sourceTxt = Join-Path $PSScriptRoot "MonopoqoImport.txt"
if (-not (Test-Path -LiteralPath $sourceTxt)) {
    throw "MonopoqoImport.txt not found next to this installer."
}

$isAdmin = ([Security.Principal.WindowsPrincipal] [Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole(
    [Security.Principal.WindowsBuiltInRole]::Administrator
)
if (-not $isAdmin) {
    throw "Run this installer as Administrator (right-click > Run as administrator)."
}

$candidates = @(
    $ZBrushExe,
    $env:ZBRUSH_EXE,
    "D:\zbrush\ZBrush.exe",
    "C:\Program Files\Pixologic\ZBrush 2022\ZBrush.exe",
    "C:\Program Files\Maxon ZBrush 2022\ZBrush.exe",
    "C:\Program Files\Pixologic\ZBrush 2021\ZBrush.exe",
    "C:\Program Files\Maxon ZBrush 2021\ZBrush.exe"
) | Where-Object { $_ -and (Test-Path -LiteralPath $_) }

$candidates = @($candidates)
if ($candidates.Count -eq 0) {
    throw "ZBrush.exe not found. Run with -ZBrushExe 'D:\zbrush\ZBrush.exe'."
}

$zbrushExe = [string]$candidates[0]
$zbrushDir = Split-Path -Parent $zbrushExe
$scriptsDir = Join-Path $zbrushDir "ZScripts"
$plugsDir = Join-Path $zbrushDir "ZStartup\ZPlugs64"
$sourceZsc = Join-Path $scriptsDir "MonopoqoImport.zsc"

Write-Host "ZBrush: $zbrushExe"
Write-Host "Scripts: $scriptsDir"
Write-Host "Plugins: $plugsDir"

if (-not (Test-Path -LiteralPath $scriptsDir)) {
    throw "ZBrush ZScripts folder not found: $scriptsDir"
}
if (-not (Test-Path -LiteralPath $plugsDir)) {
    New-Item -ItemType Directory -Path $plugsDir -Force | Out-Null
}

if (Test-Path -LiteralPath $sourceZsc) {
    Copy-Item -LiteralPath $sourceZsc -Destination (Join-Path $plugsDir "MonopoqoImport.zsc") -Force
    Write-Host ""
    Write-Host "Installed: MonopoqoImport.zsc -> $plugsDir" -ForegroundColor Green
    Write-Host "Restart ZBrush. The button appears under ZPlugin > Monopoqo." -ForegroundColor Green
} else {
    Copy-Item -LiteralPath $sourceTxt -Destination (Join-Path $scriptsDir "MonopoqoImport.txt") -Force
    Write-Host ""
    Write-Host "Step 1 done: MonopoqoImport.txt copied to ZScripts." -ForegroundColor Green
    Write-Host "Now:"
    Write-Host "  1. Open ZBrush"
    Write-Host "  2. ZScript > Load > MonopoqoImport.txt"
    Write-Host "  3. ZBrush creates MonopoqoImport.zsc in ZScripts"
    Write-Host "  4. Close ZBrush and run this installer again"
    Write-Host ""
    Start-Process explorer.exe $scriptsDir
}

Write-Host ""
Write-Host "Public job folder: C:\Users\Public\Documents\MonopoqoHub"
