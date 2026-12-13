# Сборка DiskLens: папка программы (PyInstaller) и установщик (Inno Setup 6).
# Запуск: powershell -File build.ps1
#   -Python путь   Python с установленным PyInstaller (по умолчанию .venv\Scripts\python.exe)
#   -NoInstaller   собрать только папку dist\DiskLens
param([string]$Python = '.venv\Scripts\python.exe', [switch]$NoInstaller)

$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
if (-not (Test-Path $Python)) {
    throw "Не найден $Python. Создайте окружение: py -m venv .venv; .venv\Scripts\pip install -r requirements-dev.txt"
}

& $Python -m unittest
if ($LASTEXITCODE -ne 0) { throw 'Тесты не прошли, сборка остановлена.' }

$version = (& $Python -c "from version import VERSION; print(VERSION)").Trim()
New-Item -ItemType Directory -Force build | Out-Null
$tuple = (($version.Split('.') + '0', '0')[0..3]) -join ', '
@"
VSVersionInfo(
  ffi=FixedFileInfo(filevers=($tuple), prodvers=($tuple)),
  kids=[StringFileInfo([StringTable('040904B0', [
    StringStruct('CompanyName', 'Fazilbek (Fazilbek-dev)'), StringStruct('FileDescription', 'DiskLens'),
    StringStruct('FileVersion', '$version'), StringStruct('ProductName', 'DiskLens'),
    StringStruct('ProductVersion', '$version'), StringStruct('OriginalFilename', 'DiskLens.exe')])]),
    VarFileInfo([VarStruct('Translation', [1033, 1200])])])
"@ | Set-Content -Encoding UTF8 build\version_info.txt

$ErrorActionPreference = 'Continue'     # PyInstaller пишет ход работы в stderr
& $Python -m PyInstaller --noconfirm --clean --onedir --windowed --name DiskLens `
    --specpath build --log-level WARN `
    --add-data "$PSScriptRoot\lang;lang" --add-data "$PSScriptRoot\app.ico;." --icon "$PSScriptRoot\app.ico" `
    --version-file "$PSScriptRoot\build\version_info.txt" app.pyw
$code = $LASTEXITCODE
$ErrorActionPreference = 'Stop'
if ($code -ne 0) { throw "PyInstaller завершился с ошибкой ($code)." }
foreach ($need in 'DiskLens.exe', '_internal\app.ico', '_internal\lang\en.json') {
    if (-not (Test-Path "dist\DiskLens\$need")) { throw "В сборку не попал файл $need." }
}
Write-Host "Готово: dist\DiskLens"
if ($NoInstaller) { return }

$iscc = @("${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe", "$env:ProgramFiles\Inno Setup 6\ISCC.exe",
    "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe") | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $iscc) { throw 'Не найден Inno Setup 6 (https://jrsoftware.org/isdl.php).' }
& $iscc /Q "/DAppVersion=$version" installer\DiskLens.iss
if ($LASTEXITCODE -ne 0) { throw "Inno Setup завершился с ошибкой ($LASTEXITCODE)." }
$setup = "dist\DiskLens-Setup-$version.exe"
Write-Host "Готово: $setup, $([math]::Round((Get-Item $setup).Length / 1MB, 1)) МБ"
