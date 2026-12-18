<#
.SYNOPSIS
  End-to-end: TiaExport.exe (Openness, read-only) -> tia2md.py -> local Git commit.
  Dry-run first with -NoCommit.

.DESCRIPTION
  1. Exports the project into a fresh temp folder (never into the repo directly).
  2. Runs tia2md on the temp export (asset_map.yaml is taken from the repo root if present).
  3. Compares revision_id with the repo's rag/manifest.json. If equal there were no engineering
     changes (only export timestamps): nothing in the repo is touched.
  4. Otherwise mirrors the raw export to <Repo>\export and the Markdown to <Repo>\rag,
     prints tia2md diff, commits locally and tags the commit with the revision_id.
  Never pushes. Push or sync to another machine is a separate, deliberate step.
  -Sqlite also writes rag\tia2md.db (tia2md --sqlite; binary, committed with the Markdown).
  -Lean writes compact Markdown (tia2md --lean): summary headers, no boilerplate, capped tables.
  Exporter switches (passed to TiaExport.exe, all off by default): -IncludeSystemBlocks,
  -NoTechnologyObjects, -NoHardware, -NoSources, -Compile, -HashProject, -WithUi.

.EXAMPLE
  .\run_pipeline.ps1 -Repo C:\tia2md\docs-repo -Project "D:\TIA\SampleProject\SampleProject.ap19" -ProjectVersion "2026.10-r3"
  .\run_pipeline.ps1 -Repo C:\tia2md\docs-repo            # attach to the running TIA Portal instead
#>
param(
    [Parameter(Mandatory = $true)][string]$Repo,
    [string]$Project,
    [string]$ProjectVersion,
    [int]$TiaPid,
    [string]$Exporter = (Join-Path $PSScriptRoot "exporter\bin\Release\TiaExport.exe"),
    [string]$Tia2Md = (Join-Path $PSScriptRoot "tia2md.py"),
    [string]$Python = "python",
    [switch]$NoCommit,
    [switch]$Sqlite,
    [switch]$Lean,
    [switch]$IncludeSystemBlocks,
    [switch]$NoTechnologyObjects,
    [switch]$NoHardware,
    [switch]$NoSources,
    [switch]$Compile,
    [switch]$HashProject,
    [switch]$WithUi
)
$ErrorActionPreference = "Stop"
if (-not (Test-Path (Join-Path $Repo ".git"))) { throw "$Repo is not a git working copy (git init it first)" }
$stamp = Get-Date -Format "yyyyMMdd_HHmmss"
$work = Join-Path $env:TEMP "tia_pipeline_$stamp"
$rawTmp = Join-Path $work "export"
$ragTmp = Join-Path $work "rag"

# 1. export
$exArgs = @("--out", $rawTmp)
if ($Project) { $exArgs = @($Project) + $exArgs }
if ($ProjectVersion) { $exArgs += @("--project-version", $ProjectVersion) }
if ($TiaPid) { $exArgs += @("--pid", "$TiaPid") }
if ($IncludeSystemBlocks) { $exArgs += "--include-system-blocks" }
if ($NoTechnologyObjects) { $exArgs += "--no-technology-objects" }
if ($NoHardware) { $exArgs += "--no-hardware" }
if ($NoSources) { $exArgs += "--no-sources" }
if ($Compile) { $exArgs += "--compile" }
if ($HashProject) { $exArgs += "--hash-project" }
if ($WithUi) { $exArgs += "--with-ui" }
& $Exporter @exArgs
$exitExport = $LASTEXITCODE
if ($exitExport -ge 2) { throw "TiaExport failed (exit $exitExport); repo untouched. See $rawTmp\export_log.txt" }
if ($exitExport -eq 1) { Write-Warning "TiaExport finished with item errors; see $rawTmp\export_log.json" }

# 2. convert
$t2m = @($Tia2Md, "convert", "--in", $rawTmp, "--out", $ragTmp)
$assetMap = Join-Path $Repo "asset_map.yaml"
if (Test-Path $assetMap) { $t2m += @("--asset-map", $assetMap) }
if ($Sqlite) { $t2m += "--sqlite" }
if ($Lean) { $t2m += "--lean" }
& $Python @t2m
if ($LASTEXITCODE -ne 0) { throw "tia2md failed; repo untouched" }
$newRev = (Get-Content (Join-Path $ragTmp "manifest.json") -Raw | ConvertFrom-Json).revision_id

# 3. compare
$oldManifest = Join-Path $Repo "rag\manifest.json"
if (Test-Path $oldManifest) {
    $oldRev = (Get-Content $oldManifest -Raw | ConvertFrom-Json).revision_id
    & $Python $Tia2Md diff $oldManifest (Join-Path $ragTmp "manifest.json")
    if ($oldRev -eq $newRev) {
        Write-Host "No engineering changes (revision $newRev). Repo left as is."
        Remove-Item $work -Recurse -Force
        exit 0
    }
}
if ($NoCommit) { Write-Host "-NoCommit: new revision $newRev left in $work"; exit 0 }

# 4. mirror + commit (robocopy /MIR deletes files no longer exported; history stays in git)
foreach ($pair in @(@($rawTmp, (Join-Path $Repo "export")), @($ragTmp, (Join-Path $Repo "rag")))) {
    robocopy $pair[0] $pair[1] /MIR /NFL /NDL /NJH /NJS /NP | Out-Null
    if ($LASTEXITCODE -ge 8) { throw "robocopy failed ($LASTEXITCODE) for $($pair[1])" }
}
git -C $Repo add -A -- export rag
git -C $Repo commit -m "TIA export $newRev" -m "Exported $stamp; TiaExport exit $exitExport (see export/export_log.json)."
if (-not (git -C $Repo tag --list $newRev)) { git -C $Repo tag $newRev }
Remove-Item $work -Recurse -Force
Write-Host "Committed and tagged $newRev in $Repo (not pushed)."
