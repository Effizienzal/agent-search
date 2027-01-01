param(
    [switch]$InstallSkill,
    [switch]$NoInstallSkill,
    [switch]$UpdateAgentsMd,
    [switch]$NoAgentsMd
)

$ErrorActionPreference = "Stop"

$ShouldInstallSkill = -not $NoInstallSkill
$AgentsMdMode = if ($NoAgentsMd) { "no" } elseif ($UpdateAgentsMd) { "yes" } else { "ask" }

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

    if ($ShouldInstallSkill) {
        $SkillSrc = Join-Path $ExtractDir "skills\ags\SKILL.md"
        if (-not (Test-Path $SkillSrc)) {
            $AltSkill = Join-Path $ExtractDir "SKILL.md"
            if (Test-Path $AltSkill) { $SkillSrc = $AltSkill }
        }
        if (Test-Path $SkillSrc) {
            $Targets = @()
            foreach ($Pair in @(
                @(".agents", "skills\ags"),
                @(".claude", "skills\ags"),
                @(".opencode", "skills\ags"),
                @(".cursor", "skills\ags"),
                @((Join-Path $env:USERPROFILE ".agents"), "skills\ags"),
                @((Join-Path $env:USERPROFILE ".claude"), "skills\ags"),
                @((Join-Path $env:USERPROFILE ".hermes"), "skills\ags"),
                @((Join-Path $env:USERPROFILE ".config\opencode"), "skills\ags"),
                @((Join-Path $env:USERPROFILE ".cursor"), "skills\ags"),
                @((Join-Path $env:USERPROFILE ".gemini"), "skills\ags"),
                @((Join-Path $env:USERPROFILE ".gemini\config"), "skills\ags")
            )) {
                if (Test-Path $Pair[0] -PathType Container) {
                    $Targets += (Join-Path $Pair[0] $Pair[1])
                }
            }
            if ($Targets.Count -eq 0) {
                $Targets += (Join-Path $env:USERPROFILE ".agents\skills\ags")
            }
            foreach ($Dest in $Targets) {
                New-Item -ItemType Directory -Path $Dest -Force | Out-Null
                Copy-Item -Force $SkillSrc (Join-Path $Dest "SKILL.md")
                Write-Host "Installed SKILL.md to $(Join-Path $Dest 'SKILL.md')"
            }
        } else {
            Write-Warning "SKILL.md not found in release archive; skipping skill install."
        }
    }

    if ($AgentsMdMode -ne "no") {
        $DoAgents = ($AgentsMdMode -eq "yes")
        if (-not $DoAgents -and [Environment]::UserInteractive -and -not [Console]::IsInputRedirected) {
            $Reply = Read-Host "Add recommended ags instructions to AGENTS.md? [Y/n]"
            $DoAgents = ($Reply -eq "" -or $Reply -match "^(y|yes)$")
        } elseif (-not $DoAgents) {
            Write-Host "Skipped AGENTS.md (non-interactive shell; pass -UpdateAgentsMd to add recommended ags guidance)."
        }
        if ($DoAgents) {
            $Block = @(
                "<!-- ags:begin -->",
                "## Code Search & Reading: Use ``ags`` (agent-search)",
                "",
                "Prefer ``ags`` over ``rg``/``grep``/``fd``/``find``/``ls``/``cat``/``head``/``tail``/``sed``:",
                "- ``ags glob [PAT...] [--depth MIN..MAX] [--tree-summary] [--tokens] [--code-only|--docs-only] --format text``",
                "- ``ags grep PAT [-e PAT ...] [--patterns-file PATH] [--loc|--counts|--scope --kind|--snippet] [--filter-kind K] [PATH...] --format text``",
                "- ``ags read PATH:A-B [PATH2:C-D ...] [--raw] [--outline] [--history[=N]] --format text`` (or ``--stdin [--trace]``)",
                "- ``ags find [WORDS...] [--name GLOB --path GLOB --content PAT --modified-since SPEC --changed] --format text``",
                "- ``ags graph index|symbol|callers|callees|impact|path SYM`` (``[optional]``; run ``graph index`` first)",
                "Load the ``ags`` skill (``SKILL.md``) for exit codes (``0``/``1``/``2``), ``--spill auto|off``, and traps.",
                "<!-- ags:end -->"
            ) -join "`n"
            $AgentsPath = "AGENTS.md"
            $Existing = ""
            if (Test-Path $AgentsPath) {
                $Raw = Get-Content -Raw $AgentsPath
                $Raw = [regex]::Replace($Raw, "(?ms)^<!-- ags:begin -->.*?^<!-- ags:end -->\r?\n?", "")
                $Existing = $Raw.TrimEnd()
                if ($Existing.Length -gt 0) { $Existing += "`n`n" }
            }
            Set-Content -Path $AgentsPath -Value ($Existing + $Block + "`n") -Encoding utf8
            Write-Host "Updated AGENTS.md with ags guidance"
        }
    }
} finally {
    if (Test-Path $Tmp) {
        Remove-Item -Recurse -Force $Tmp
    }
}
