# Builds dist\RephraseSetup.exe on Windows. Needs Python 3.10+ and Inno Setup 6.
$ErrorActionPreference = "Stop"
Set-Location "$PSScriptRoot\..\.."
python -m pip install -q -r requirements.txt pyinstaller==6.22.3
if ($LASTEXITCODE) { throw "pip failed" }
python -m PyInstaller --noconfirm --clean --windowed --onedir --name Rephrase --paths src `
  --icon "$PWD\data\rephrase.ico" --add-data "$PWD\data\rephrase.png;data" --exclude-module tkinter `
  --specpath build --distpath dist --workpath build src\rephrase_qt.py
if ($LASTEXITCODE) { throw "PyInstaller failed" }
$iscc = "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe"
if (-not (Test-Path $iscc)) { $iscc = "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe" }
if (-not (Test-Path $iscc)) { throw "Inno Setup 6 is missing. Run: winget install JRSoftware.InnoSetup" }
& $iscc /Qp packaging\windows\rephrase.iss
if ($LASTEXITCODE) { throw "Inno Setup failed" }
Write-Host "Built dist\RephraseSetup.exe"
