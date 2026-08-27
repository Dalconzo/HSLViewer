[CmdletBinding()]
param(
    [string] $Python = "py",
    [string] $IsccPath = "",
    [switch] $Bootstrap,
    [switch] $SkipDependencyInstall,
    [switch] $PortableOnly
)

$ErrorActionPreference = "Stop"
Set-StrictMode -Version Latest

$ProjectRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$BuildRoot = Join-Path $ProjectRoot "build\windows"
$DistRoot = Join-Path $ProjectRoot "dist\windows"
$BundleRoot = Join-Path $DistRoot "HSLViewer"
$InstallerScript = Join-Path $ProjectRoot "packaging\windows\HSLViewer.iss"

function Invoke-Checked {
    param(
        [Parameter(Mandatory = $true)] [string] $FilePath,
        [string[]] $Arguments = @()
    )

    & $FilePath @Arguments
    if ($LASTEXITCODE -ne 0) {
        throw "Command failed with exit code ${LASTEXITCODE}: $FilePath $($Arguments -join ' ')"
    }
}

function Find-Iscc {
    param([string] $RequestedPath)

    if ($RequestedPath) {
        if (-not (Test-Path -LiteralPath $RequestedPath -PathType Leaf)) {
            throw "ISCC.exe was not found at: $RequestedPath"
        }
        return (Resolve-Path -LiteralPath $RequestedPath).Path
    }

    $FromPath = Get-Command ISCC.exe -ErrorAction SilentlyContinue
    if ($FromPath) {
        return $FromPath.Source
    }

    $Candidates = @(
        (Join-Path $env:LOCALAPPDATA "Programs\Inno Setup 7\ISCC.exe"),
        (Join-Path $env:LOCALAPPDATA "Programs\Inno Setup 6\ISCC.exe"),
        (Join-Path ${env:ProgramFiles(x86)} "Inno Setup 7\ISCC.exe"),
        (Join-Path ${env:ProgramFiles(x86)} "Inno Setup 6\ISCC.exe"),
        (Join-Path $env:ProgramFiles "Inno Setup 7\ISCC.exe"),
        (Join-Path $env:ProgramFiles "Inno Setup 6\ISCC.exe")
    )
    foreach ($Candidate in $Candidates) {
        if (Test-Path -LiteralPath $Candidate -PathType Leaf) {
            return (Resolve-Path -LiteralPath $Candidate).Path
        }
    }
    return ""
}

function Install-InnoSetup {
    $Winget = Get-Command winget.exe -ErrorAction SilentlyContinue
    if (-not $Winget) {
        throw "Inno Setup is missing and winget is unavailable. Install Inno Setup 6 or 7, then rerun this command."
    }
    Invoke-Checked -FilePath $Winget.Source -Arguments @(
        "install",
        "--id", "JRSoftware.InnoSetup",
        "--exact",
        "--source", "winget",
        "--scope", "user",
        "--silent",
        "--accept-source-agreements",
        "--accept-package-agreements"
    )
}

if ($env:OS -ne "Windows_NT") {
    throw "The Windows release builder must run on Windows."
}
if (-not [Environment]::Is64BitProcess) {
    throw "Use a 64-bit Python and PowerShell process to build the x64 release."
}
if (-not (Get-Command $Python -ErrorAction SilentlyContinue)) {
    throw "Python command not found: $Python"
}

Push-Location $ProjectRoot
try {
    if (-not $SkipDependencyInstall) {
        if ($Bootstrap) {
            Invoke-Checked -FilePath $Python -Arguments @(
                "-m", "pip", "install", "--disable-pip-version-check", "-e", ".[build]"
            )
        }
        else {
            Invoke-Checked -FilePath $Python -Arguments @("-c", "import PyInstaller")
        }
    }

    $VersionMatch = Select-String -LiteralPath "pyproject.toml" -Pattern '^version\s*=\s*"([^"]+)"$'
    if (-not $VersionMatch) {
        throw "Project version not found in pyproject.toml"
    }
    $Version = $VersionMatch.Matches[0].Groups[1].Value
    $ReleaseVersion = $Version.Split("+", 2)[0].Split("-", 2)[0]
    $VersionParts = @($ReleaseVersion.Split("."))
    if ($VersionParts.Count -gt 4 -or $VersionParts.Count -eq 0) {
        throw "Unsupported Windows version: $Version"
    }
    foreach ($Part in $VersionParts) {
        $Number = 0
        if (-not [int]::TryParse($Part, [ref] $Number) -or $Number -gt 65535) {
            throw "Unsupported Windows version: $Version"
        }
    }
    while ($VersionParts.Count -lt 4) {
        $VersionParts += "0"
    }
    $NumericVersion = $VersionParts -join "."

    Invoke-Checked -FilePath $Python -Arguments @(
        "scripts/package_exe.py",
        "--name", "HSLViewer",
        "--mode", "onedir",
        "--dist-dir", $DistRoot,
        "--build-dir", $BuildRoot,
        "--clean"
    )
    if (-not (Test-Path -LiteralPath (Join-Path $BundleRoot "HSLViewer.exe") -PathType Leaf)) {
        throw "PyInstaller did not produce the expected desktop executable."
    }

    $PortableArchive = Join-Path $DistRoot "HSLViewer-$Version-windows-x64-portable.zip"
    Compress-Archive -LiteralPath $BundleRoot -DestinationPath $PortableArchive -CompressionLevel Optimal -Force

    if (-not $PortableOnly) {
        $Compiler = Find-Iscc $IsccPath
        if (-not $Compiler -and $Bootstrap) {
            Install-InnoSetup
            $Compiler = Find-Iscc ""
        }
        if (-not $Compiler) {
            throw "ISCC.exe was not found. Install Inno Setup 6/7 or rerun with -Bootstrap."
        }

        $PreviousVersion = $env:HSLVIEWER_VERSION
        $PreviousNumericVersion = $env:HSLVIEWER_NUMERIC_VERSION
        $PreviousAppDir = $env:HSLVIEWER_APP_DIR
        $PreviousOutputDir = $env:HSLVIEWER_OUTPUT_DIR
        try {
            $env:HSLVIEWER_VERSION = $Version
            $env:HSLVIEWER_NUMERIC_VERSION = $NumericVersion
            $env:HSLVIEWER_APP_DIR = $BundleRoot
            $env:HSLVIEWER_OUTPUT_DIR = $DistRoot
            Invoke-Checked -FilePath $Compiler -Arguments @($InstallerScript)
        }
        finally {
            $env:HSLVIEWER_VERSION = $PreviousVersion
            $env:HSLVIEWER_NUMERIC_VERSION = $PreviousNumericVersion
            $env:HSLVIEWER_APP_DIR = $PreviousAppDir
            $env:HSLVIEWER_OUTPUT_DIR = $PreviousOutputDir
        }
    }

    $Artifacts = Get-ChildItem -LiteralPath $DistRoot -File | Where-Object {
        $_.Name -like "HSLViewer-$Version-windows-x64-*"
    } | Sort-Object Name
    if (-not $Artifacts) {
        throw "No versioned Windows artifacts were produced."
    }

    $ChecksumPath = Join-Path $DistRoot "SHA256SUMS.windows.txt"
    $ChecksumLines = foreach ($Artifact in $Artifacts) {
        $Hash = (Get-FileHash -LiteralPath $Artifact.FullName -Algorithm SHA256).Hash.ToLowerInvariant()
        "$Hash  $($Artifact.Name)"
    }
    Set-Content -LiteralPath $ChecksumPath -Value $ChecksumLines -Encoding ascii

    Write-Host "Windows release artifacts:"
    $Artifacts | ForEach-Object { Write-Host "  $($_.FullName)" }
    Write-Host "  $ChecksumPath"
}
finally {
    Pop-Location
}
