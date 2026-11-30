param(
    [string]$Iscc = (Join-Path "${env:ProgramFiles(x86)}" 'Inno Setup 6\ISCC.exe')
)

$ErrorActionPreference = 'Stop'
$project = Split-Path -Parent $PSScriptRoot
$python = Join-Path $project '.venv\Scripts\python.exe'

if (-not (Test-Path -LiteralPath $python -PathType Leaf)) {
    throw 'Create the project .venv with Python 3.11 x64 before building.'
}
if (-not (Test-Path -LiteralPath $Iscc -PathType Leaf)) {
    throw 'Install Inno Setup 6.3+ or supply the full ISCC.exe path with -Iscc.'
}

Push-Location $project
try {
    $platform = & $python -c "import sys, sysconfig; print(f'{sys.version_info.major}.{sys.version_info.minor} {sysconfig.get_platform()}')"
    if ($LASTEXITCODE -ne 0 -or $platform -ne '3.11 win-amd64') {
        throw "Expected Windows x64 Python 3.11. Detected: $platform"
    }

    & $python -m unittest discover -s tests
    if ($LASTEXITCODE -ne 0) {
        throw 'The test suite failed.'
    }

    $version = & $python -c "from pathlib import Path; import tomllib; print(tomllib.loads(Path('pyproject.toml').read_text(encoding='utf-8'))['project']['version'])"
    if ($LASTEXITCODE -ne 0 -or $version -notmatch '^\d+\.\d+\.\d+$') {
        throw 'Use a numeric major.minor.patch version in pyproject.toml.'
    }

    & $python -m PyInstaller --clean --noconfirm --distpath dist --workpath build build\EngInventory.spec
    if ($LASTEXITCODE -ne 0) {
        throw 'PyInstaller failed.'
    }

    & $Iscc "/DAppVersion=$version" 'build\EngInventory.iss'
    if ($LASTEXITCODE -ne 0) {
        throw 'Inno Setup failed.'
    }

    $installer = Join-Path $project "dist\installer\EngInventory_Setup_$version.exe"
    Get-FileHash -LiteralPath $installer -Algorithm SHA256
} finally {
    Pop-Location
}
