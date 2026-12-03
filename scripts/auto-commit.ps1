param(
    [string]$Type,
    [string]$Scope,
    [string]$Summary,
    [string]$Why,
    [string]$How,
    [string]$Impact,
    [ValidateSet("none", "patch", "minor", "major")]
    [string]$Bump = "none",
    [switch]$Tag,
    [switch]$Push,
    [switch]$SkipChecks,
    [switch]$DryRun,
    [switch]$Interactive
)

$ErrorActionPreference = "Stop"
$ScriptPath = Join-Path $PSScriptRoot "auto_commit.py"

$ArgsList = @("-3.11", $ScriptPath, "--bump", $Bump)
if ($Type) { $ArgsList += @("--type", $Type) }
if ($Scope) { $ArgsList += @("--scope", $Scope) }
if ($Summary) { $ArgsList += @("--summary", $Summary) }
if ($Why) { $ArgsList += @("--why", $Why) }
if ($How) { $ArgsList += @("--how", $How) }
if ($Impact) { $ArgsList += @("--impact", $Impact) }
if ($Tag) { $ArgsList += "--tag" }
if ($Push) { $ArgsList += "--push" }
if ($SkipChecks) { $ArgsList += "--skip-checks" }
if ($DryRun) { $ArgsList += "--dry-run" }
if ($Interactive -or (-not $Type -and -not $Summary)) { $ArgsList += "--interactive" }

& py @ArgsList
exit $LASTEXITCODE
