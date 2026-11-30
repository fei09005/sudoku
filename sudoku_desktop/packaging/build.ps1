# 打包數獨成單一 exe。用法（在 sudoku_desktop 資料夾）：
#   powershell -ExecutionPolicy Bypass -File packaging\build.ps1
# 需要先安裝：python -m pip install pyinstaller pillow
$ErrorActionPreference = "Stop"
Set-Location (Split-Path $PSScriptRoot -Parent)

python packaging\make_icon.py

# 用絕對路徑：--specpath 會讓相對路徑改以 build 資料夾為基準
$ico = Join-Path (Get-Location) "assets\sudoku.ico"
python -m PyInstaller --noconfirm --clean `
    --onefile --windowed `
    --name Sudoku `
    --icon $ico `
    --add-data "$ico;assets" `
    --distpath dist --workpath build --specpath build `
    main.py

Write-Host ""
Write-Host "完成：dist\Sudoku.exe"
