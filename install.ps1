# gradswarm 一键安装（Windows PowerShell），可重复执行。
# 用法：在仓库根目录右键“通过 PowerShell 运行”，或执行  .\install.ps1
$ErrorActionPreference = "Stop"

$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $Root

Write-Host "==> [1/4] 检查 Python（需要 3.10 及以上）"
$pyOk = $false
foreach ($cand in @("python", "py")) {
  $cmd = Get-Command $cand -ErrorAction SilentlyContinue
  if ($cmd) {
    & $cand -c "import sys; exit(0 if sys.version_info >= (3,10) else 1)"
    if ($LASTEXITCODE -eq 0) { $script:PyBin = $cand; $pyOk = $true; break }
  }
}
if (-not $pyOk) {
  Write-Host "未找到 Python 3.10+。请先到 https://www.python.org/downloads/ 安装，并勾选 Add to PATH。"
  exit 1
}
Write-Host "使用 $PyBin：$(& $PyBin --version)"

Write-Host "==> [2/4] 创建虚拟环境 .venv"
if (-not (Test-Path ".venv")) { & $PyBin -m venv .venv }
$venvPy = Join-Path $Root ".venv\Scripts\python.exe"
& $venvPy -m pip install --upgrade pip *> $null

Write-Host "==> [3/4] 安装 Python 依赖"
& $venvPy -m pip install -r requirements.txt

Write-Host "==> [4/4] 检测可选组件（不影响离线运行）"
$missing = @()
foreach ($tool in @("iverilog", "vvp", "yosys", "abc")) {
  if (-not (Get-Command $tool -ErrorAction SilentlyContinue)) { $missing += $tool }
}
if ($missing.Count -gt 0) {
  Write-Host "未检测到：$($missing -join ', ')"
  Write-Host "  不装也能跑：缺失时平台自动走确定性离线模拟并明确标注。"
  Write-Host "  需要真实仿真/综合时，可用 MSYS2/Scoop 安装 iverilog、yosys。"
} else {
  Write-Host "EDA 工具齐全：iverilog/vvp/yosys/abc"
}

if (-not (Test-Path "frontend\dist\index.html")) {
  if (Get-Command npm -ErrorAction SilentlyContinue) {
    Write-Host "前端产物缺失，使用 Node 构建…"
    Push-Location frontend
    npm install; npm run build
    Pop-Location
  } else {
    Write-Host "未检测到 npm 且 frontend/dist 缺失：界面无法启动；命令行仍可正常使用。"
  }
} else {
  Write-Host "前端产物已就绪，无需 Node。"
}

Write-Host ""
Write-Host "✅ 安装完成。下一步： .\run.ps1"
