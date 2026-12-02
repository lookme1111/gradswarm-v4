# gradswarm 一键启动图形界面（Windows PowerShell）。
# 未安装时自动先执行 install.ps1；参数透传给 server.py，例如： .\run.ps1 -Port 9000
param(
  [string]$Host_ = "127.0.0.1",
  [int]$Port = 8765
)
$ErrorActionPreference = "Stop"

$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $Root

if (-not (Test-Path ".venv")) {
  Write-Host "首次运行，先执行安装…"
  & (Join-Path $Root "install.ps1")
}

$venvPy = Join-Path $Root ".venv\Scripts\python.exe"
Write-Host "启动图形界面：http://$Host_`:$Port （Ctrl+C 停止）"
& $venvPy webapp\server.py --host $Host_ --port $Port
