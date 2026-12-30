$ErrorActionPreference = "Stop"

$Repo = if ($env:AGS_REPO) { $env:AGS_REPO } else { "Effizienzal/agent-search" }
$Version = if ($env:AGS_VERSION) { $env:AGS_VERSION } else { "latest" }
$InstallDir = if ($env:AGS_INSTALL_DIR) { $env:AGS_INSTALL_DIR } else { Join-Path $env:LOCALAPPDATA "Programs\agent-search\bin" }

$Arch = [System.Runtime.InteropServices.RuntimeInformation]::OSArchitecture
if ($Arch -ne [System.Runtime.InteropServices.Architecture]::X64) {
    throw "Unsupported Windows architecture: $Arch (prebuilt Blood 0.0.25 binaries currently target Windows x86_64 only)."
}

$Target = "windows-x86_64"
if ($Version -eq "latest") {
    $BaseUrl = "https://github.com/$Repo/releases/latest/download"
    $Archive = "agent-search-$Target.zip"
} else {
    $Tag = if ($Version.StartsWith("v")) { $Version } else { "v$Version" }
    $BaseUrl = "https://github.com/$Repo/releases/download/$Tag"
    $Archive = "agent-search-$Tag-$Target.zip"
}

if ($env:AGS_BASE_URL) {
    $BaseUrl = $env:AGS_BASE_URL
}

$Tmp = Join-Path ([System.IO.Path]::GetTempPath()) ("ags-install-" + [Guid]::NewGuid().ToString("N"))
New-Item -ItemType Directory -Path $Tmp | Out-Null

try {
    $ArchivePath = Join-Path $Tmp $Archive
    $SumsPath = Join-Path $Tmp "SHA256SUMS.txt"

    Write-Host "Downloading $Archive from $BaseUrl..."
    Invoke-WebRequest -UseBasicParsing -Uri "$BaseUrl/$Archive" -OutFile $ArchivePath
    Invoke-WebRequest -UseBasicParsing -Uri "$BaseUrl/SHA256SUMS.txt" -OutFile $SumsPath

    $Expected = $null
    foreach ($Line in Get-Content $SumsPath) {
        $Parts = ($Line.Trim() -split "\s+")
        if ($Parts.Length -ge 2) {
            $Name = $Parts[1].TrimStart("*")
            if ($Name -eq $Archive) {
                $Expected = $Parts[0].ToLowerInvariant()
                break
            }
        }
    }
    if (-not $Expected) {
        throw "Checksum entry not found for $Archive"
    }

    $Actual = (Get-FileHash -Algorithm SHA256 -Path $ArchivePath).Hash.ToLowerInvariant()
    if ($Actual -ne $Expected) {
        throw "SHA-256 mismatch for $Archive (expected $Expected, got $Actual)"
    }

    $ExtractDir = Join-Path $Tmp "extract"
    Expand-Archive -Path $ArchivePath -DestinationPath $ExtractDir -Force

    $SrcExe = Join-Path $ExtractDir "agent-search.exe"
    if (-not (Test-Path $SrcExe)) {
        throw "Archive missing agent-search.exe"
    }

    New-Item -ItemType Directory -Path $InstallDir -Force | Out-Null
    $DestExe = Join-Path $InstallDir "agent-search.exe"
    $DestAgs = Join-Path $InstallDir "ags.exe"
    Copy-Item -Force $SrcExe $DestExe
    Copy-Item -Force $SrcExe $DestAgs

    $UserPath = [Environment]::GetEnvironmentVariable("Path", "User")
    $Entries = if ($UserPath) { $UserPath -split ";" } else { @() }
    if ($Entries -notcontains $InstallDir) {
        $NewPath = if ($UserPath) { "$UserPath;$InstallDir" } else { $InstallDir }
        [Environment]::SetEnvironmentVariable("Path", $NewPath, "User")
        Write-Host "Added $InstallDir to user PATH (open a new terminal to pick it up)."
    }

    & $DestAgs --version
    Write-Host "Installed agent-search.exe and ags.exe to $InstallDir"
} finally {
    if (Test-Path $Tmp) {
        Remove-Item -Recurse -Force $Tmp
    }
}
