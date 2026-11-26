[CmdletBinding()]
param([string]$SkillsDirectory)

$ErrorActionPreference = 'Stop'
$checkout = Split-Path -Parent $PSScriptRoot
$sourceRoot = Join-Path $checkout '.agents/skills'
if (-not $SkillsDirectory) {
    $codexDirectory = if ($env:CODEX_HOME) { $env:CODEX_HOME } else { Join-Path $HOME '.codex' }
    $SkillsDirectory = Join-Path $codexDirectory 'skills'
}

# Check the whole family before creating any links.
$missing = foreach ($name in 'spritecut', 'spritecut-prepare', 'spritecut-prepare-views', 'spritecut-rig', 'spritecut-animate', 'spritecut-terrain') {
    $source = Join-Path $sourceRoot $name
    if (-not (Test-Path -LiteralPath (Join-Path $source 'SKILL.md') -PathType Leaf)) {
        throw "Missing skill in checkout: $source"
    }
    $destination = Join-Path $SkillsDirectory $name
    $entry = Get-Item -LiteralPath $destination -Force -ErrorAction SilentlyContinue
    if ($null -eq $entry) {
        $name
    } elseif ($entry.LinkType -ne 'Junction' -or $entry.Target -ne $source) {
        throw "Skill destination already in use: $destination"
    }
}

if ($missing) {
    New-Item -ItemType Directory -Path $SkillsDirectory -Force | Out-Null
    foreach ($name in $missing) {
        New-Item -ItemType Junction -Path (Join-Path $SkillsDirectory $name) -Target (Join-Path $sourceRoot $name) | Out-Null
    }
}
Write-Output "SpriteCut skills linked to $checkout in $SkillsDirectory"
