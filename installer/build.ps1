# Builds the Windows installer (setup.exe) for the defect detection agent.
#
#   powershell -ExecutionPolicy Bypass -File installer\build.ps1
#
# 1) copies the program into installer\build\app (no .git, outputs, videos *.mp4, virtual envs)
# 2) adds an embedded Python (python.org "embeddable package") + pip into installer\build\app\python
#    - PyTorch, the other libraries, Ollama and the Qwen model are NOT bundled:
#      the first-run setup screen (first_run/) downloads them on the user's PC.
# 3) compiles installer\setup.iss with Inno Setup 6 (ISCC.exe) -> installer\output\FactoryDefectDetection-Setup.exe
#    If Inno Setup is not installed, the build stops after step 2 and says how to finish.
param([string]$PythonVersion = '3.12.10', [switch]$SkipCompile)

$ErrorActionPreference = 'Stop'
$Root = Split-Path $PSScriptRoot -Parent
$Build = Join-Path $PSScriptRoot 'build'
$App = Join-Path $Build 'app'
$Cache = Join-Path $Build 'cache'
$Py = Join-Path $App 'python'

Write-Host "== 1. Copy program files -> $App" -ForegroundColor Cyan
if (Test-Path $App) { Remove-Item -Recurse -Force $App }
New-Item -ItemType Directory -Force $App, $Cache | Out-Null
robocopy $Root $App /E /NFL /NDL /NJH /NJS /NP `
    /XD (Join-Path $Root '.git') $PSScriptRoot (Join-Path $Root 'outputs') (Join-Path $Root 'check_output') `
        (Join-Path $Root '.venv') (Join-Path $Root 'venv') __pycache__ .claude .vscode .idea `
    /XF *.mp4 *.part *.pyc | Out-Null
if ($LASTEXITCODE -ge 8) { throw "robocopy failed ($LASTEXITCODE)" }

Write-Host "== 2. Embedded Python $PythonVersion + pip" -ForegroundColor Cyan
$zip = Join-Path $Cache "python-$PythonVersion-embed-amd64.zip"
if (-not (Test-Path $zip)) {
    Invoke-WebRequest "https://www.python.org/ftp/python/$PythonVersion/python-$PythonVersion-embed-amd64.zip" -OutFile $zip -UseBasicParsing
}
Expand-Archive $zip $Py -Force
$tag = ($PythonVersion -split '\.')[0..1] -join ''          # 3.12.10 -> 312
# ._pth: the program folder (..) must be importable, and 'import site' enables pip / site-packages
Set-Content -Path (Join-Path $Py "python$tag._pth") -Encoding ascii -Value @("python$tag.zip", '.', '..', 'import site')
$getpip = Join-Path $Cache 'get-pip.py'
if (-not (Test-Path $getpip)) { Invoke-WebRequest 'https://bootstrap.pypa.io/get-pip.py' -OutFile $getpip -UseBasicParsing }
& (Join-Path $Py 'python.exe') $getpip --no-warn-script-location --disable-pip-version-check
if ($LASTEXITCODE) { throw 'get-pip failed' }
& (Join-Path $Py 'python.exe') -c "import first_run.steps, launcher; print('[OK] launcher imports')"
if ($LASTEXITCODE) { throw 'launcher import check failed' }

$size = (Get-ChildItem -Recurse -File $App | Measure-Object Length -Sum).Sum
Write-Host ("[OK] staged {0:N0} MB in {1}" -f ($size / 1MB), $App)

if ($SkipCompile) { exit 0 }
Write-Host '== 3. Compile installer (Inno Setup 6)' -ForegroundColor Cyan
$iscc = @((Get-Command ISCC.exe -ErrorAction SilentlyContinue).Source,
          "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe",
          "$env:ProgramFiles\Inno Setup 6\ISCC.exe",
          "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe") | Where-Object { $_ -and (Test-Path $_) } | Select-Object -First 1
if (-not $iscc) {
    Write-Host '[!] Inno Setup 6 not found. Install it from https://jrsoftware.org/isdl.php and run this script again,' -ForegroundColor Yellow
    Write-Host '    or open installer\setup.iss in Inno Setup and press Compile.' -ForegroundColor Yellow
    exit 2
}
& $iscc (Join-Path $PSScriptRoot 'setup.iss')
if ($LASTEXITCODE) { throw 'ISCC failed' }
Write-Host "[OK] $(Join-Path $PSScriptRoot 'output\FactoryDefectDetection-Setup.exe')" -ForegroundColor Green
