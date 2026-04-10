$ErrorActionPreference = 'Continue'
$ProgressPreference = 'SilentlyContinue'

$ProjectRoot = 'C:\VyEliteAgent'
$PythonRoot = Join-Path $ProjectRoot 'python311'
$PyZip = Join-Path $ProjectRoot 'python-embed.zip'
$VenvRoot = Join-Path $ProjectRoot '.venv'
$DistRoot = Join-Path $ProjectRoot 'dist'
$BuildRoot = Join-Path $ProjectRoot 'build'
$AppName = 'EliteAgent'
$PythonUrl = 'https://www.python.org/ftp/python/3.11.9/python-3.11.9-embed-amd64.zip'
$TranscriptPath = Join-Path $ProjectRoot 'build_log.txt'
$DesktopBuildOk = $false

function Write-Section([string]$Text) {
    Write-Host "`n==== $Text ====" -ForegroundColor Cyan
}

function Fail([string]$Text) {
    Write-Host "ERROR: $Text" -ForegroundColor Red
    Stop-Transcript | Out-Null
    exit 1
}

New-Item -ItemType Directory -Force -Path $ProjectRoot | Out-Null
Set-Location $ProjectRoot

if (Test-Path $TranscriptPath) {
    Remove-Item $TranscriptPath -Force -ErrorAction SilentlyContinue
}

Start-Transcript -Path $TranscriptPath -Force | Out-Null

Write-Section 'EliteAgent rebuild started'
Write-Host "Project root: $ProjectRoot"
Write-Host "Log file: $TranscriptPath"

try {
    if (-not (Test-Path $PythonRoot)) {
        Write-Section 'Downloading Python 3.11 embedded runtime'
        Invoke-WebRequest -Uri $PythonUrl -OutFile $PyZip

        Write-Section 'Expanding embedded Python'
        Expand-Archive -Path $PyZip -DestinationPath $PythonRoot -Force
    }
    else {
        Write-Section 'Python embedded runtime already present'
        Write-Host 'Skipping download because python311 already exists.'
    }

    $PthFile = Get-ChildItem $PythonRoot -Filter 'python311._pth' | Select-Object -First 1
    if ($null -ne $PthFile) {
        $pth = Get-Content $PthFile.FullName
        $pth = $pth | Where-Object { $_ -notmatch '^#import site' }
        if ($pth -notcontains 'import site') {
            $pth += 'import site'
        }
        Set-Content -Path $PthFile.FullName -Value $pth -Encoding ASCII
    }

    $EmbeddedPython = Join-Path $PythonRoot 'python.exe'
    if (-not (Test-Path $EmbeddedPython)) {
        Fail 'Embedded python.exe was not found after extraction.'
    }

    if (-not (Test-Path (Join-Path $ProjectRoot 'get-pip.py'))) {
        Write-Section 'Downloading pip bootstrap'
        Invoke-WebRequest -Uri 'https://bootstrap.pypa.io/get-pip.py' -OutFile (Join-Path $ProjectRoot 'get-pip.py')
    }
    else {
        Write-Section 'Pip bootstrap already present'
    }

    Write-Section 'Ensuring pip exists in embedded runtime'
    & $EmbeddedPython (Join-Path $ProjectRoot 'get-pip.py')

    if (-not (Test-Path $VenvRoot)) {
        Write-Section 'Creating virtual environment'
        & $EmbeddedPython -m venv $VenvRoot
    }
    else {
        Write-Section 'Virtual environment already present'
        Write-Host 'Skipping venv creation because .venv already exists.'
    }

    $VenvPython = Join-Path $VenvRoot 'Scripts\python.exe'
    if (-not (Test-Path $VenvPython)) {
        Fail 'Virtual environment python.exe was not found.'
    }

    Write-Section 'Upgrading build tooling'
    & $VenvPython -m pip install --upgrade pip wheel setuptools
    if ($LASTEXITCODE -ne 0) {
        Fail 'Failed to upgrade pip, wheel, or setuptools.'
    }

    Write-Section 'Installing EliteAgent dependencies'
    & $VenvPython -m pip install -r (Join-Path $ProjectRoot 'requirements.txt')
    if ($LASTEXITCODE -ne 0) {
        Fail 'Dependency installation failed. Review build_log.txt and pip_install.log.'
    }

    Write-Section 'Verifying Open Interpreter import (non-blocking)'
    & $VenvPython (Join-Path $ProjectRoot 'verify_interpreter.py')
    if ($LASTEXITCODE -ne 0) {
        Write-Host 'WARNING: Open Interpreter verification failed, but the build will continue.' -ForegroundColor Yellow
    }

    Write-Section 'Attempting desktop-shell build first (non-blocking)'
    & $VenvPython -m streamlit_desktop_app build (Join-Path $ProjectRoot 'app.py') --name $AppName --pyinstaller-options --onefile --noconfirm --windowed
    if ($LASTEXITCODE -eq 0) {
        $DesktopBuildOk = $true
        Write-Host 'Desktop-shell build completed successfully.' -ForegroundColor Green
    }
    else {
        Write-Host 'WARNING: Desktop-shell build failed. Continuing to the direct PyInstaller fallback.' -ForegroundColor Yellow
    }

    Write-Section 'Preparing clean output folders for PyInstaller'
    if (Test-Path $DistRoot) {
        Remove-Item -Recurse -Force $DistRoot -ErrorAction SilentlyContinue
    }
    if (Test-Path $BuildRoot) {
        Remove-Item -Recurse -Force $BuildRoot -ErrorAction SilentlyContinue
    }

    Write-Section 'Running direct PyInstaller one-file build'
    & $VenvPython -m PyInstaller `
        --noconfirm `
        --clean `
        --onefile `
        --windowed `
        --name $AppName `
        --collect-all streamlit `
        --collect-all streamlit_desktop_app `
        --copy-metadata streamlit `
        --copy-metadata streamlit_desktop_app `
        --copy-metadata altair `
        --copy-metadata pyarrow `
        --add-data ((Join-Path $ProjectRoot 'app.py') + ';.') `
        --add-data ((Join-Path $ProjectRoot 'data') + ';data') `
        (Join-Path $ProjectRoot 'launcher.py')

    if ($LASTEXITCODE -ne 0) {
        Fail 'PyInstaller failed. Review build_log.txt for the exact error.'
    }

    $FinalExe = Join-Path $DistRoot "$AppName.exe"
    if (-not (Test-Path $FinalExe)) {
        Fail 'PyInstaller reported success, but EliteAgent.exe was not found in dist.'
    }

    Write-Section 'Build complete'
    Write-Host "Primary output: $FinalExe" -ForegroundColor Green
    if ($DesktopBuildOk) {
        Write-Host 'The optional desktop-shell build also succeeded earlier.' -ForegroundColor Green
    }
    Write-Host 'You can now double-click EliteAgent.exe.' -ForegroundColor Green
}
catch {
    Write-Host "Unexpected failure: $($_.Exception.Message)" -ForegroundColor Red
    Stop-Transcript | Out-Null
    exit 1
}

Stop-Transcript | Out-Null
exit 0
