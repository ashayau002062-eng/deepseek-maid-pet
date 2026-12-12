# 打包 DeepSeekMaidPet.exe (单文件, 无控制台窗口)
# 需先在项目根目录执行: python tools/prepare_sprites.py  (生成 assets/frames)
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
python -m PyInstaller --noconfirm --clean --onefile --windowed `
  --name DeepSeekMaidPet `
  --icon assets/app.ico `
  --add-data "config;config" `
  --add-data "assets/app.ico;assets" `
  --add-data "assets/frames;assets/frames" `
  main.py
if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed" }
Write-Host "完成: dist/DeepSeekMaidPet.exe"
