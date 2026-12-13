# Сборка DiskLens: папка программы (PyInstaller) и установщик (Inno Setup 6).
# Запуск: powershell -File build.ps1
#   -Python путь   Python с установленным PyInstaller (по умолчанию .venv\Scripts\python.exe)
#   -NoInstaller   собрать только папку dist\DiskLens
#   -Release       подписать обновление и опубликовать выпуск на GitHub
param([string]$Python = '.venv\Scripts\python.exe', [switch]$NoInstaller, [switch]$Release)

$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
if (-not (Test-Path $Python)) {
    throw "Не найден $Python. Создайте окружение: py -m venv .venv; .venv\Scripts\pip install -r requirements-dev.txt"
}

if ($Release) {
    if (git status --porcelain) { throw 'Есть незакоммиченные изменения.' }
    git fetch --quiet
    if ((git rev-parse HEAD) -ne (git rev-parse '@{u}')) { throw 'Сначала отправьте коммиты на GitHub: git push.' }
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
if (-not $Release) { return }

& $Python tools\release.py prepare $setup
if ($LASTEXITCODE -ne 0) { throw 'Не удалось подписать обновление.' }
# Программа ищет обновление в последнем выпуске, поэтому все файлы должны появиться сразу:
# сначала черновик, потом публикация.
$files = @($setup, 'dist\update.json', 'dist\update.json.sig') + (Get-ChildItem dist\release-notes.*.md).FullName
gh release create "v$version" $files --draft --target (git rev-parse HEAD) --title "DiskLens $version" --notes-file dist\release-notes.en.md
if ($LASTEXITCODE -ne 0) { throw 'Не удалось создать выпуск на GitHub.' }
gh release edit "v$version" --draft=false --latest
if ($LASTEXITCODE -ne 0) { throw 'Выпуск остался черновиком, опубликуйте его на GitHub.' }
Write-Host "Выпуск v$version опубликован."
