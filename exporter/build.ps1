<#
.SYNOPSIS
  One-shot Windows build of TiaExport against the real TIA Portal V19 Openness API.

.DESCRIPTION
  Resolves the V19 PublicAPI directory, deletes stale exporter bin/obj output,
  and runs dotnet build -c Release with -p:TiaPublicApiDir set to that directory.
  Never passes UseOpennessStub.

  Resolution order:
    1. -TiaPublicApiDir, if given. A path that does not contain
       Siemens.Engineering.dll fails immediately. No fallback.
    2. C:\Program Files\Siemens\Automation\Portal V19\PublicAPI\V19
    3. Registry value Path under
       HKLM:\SOFTWARE\Siemens\Automation\_InstalledSW\TIAP19\Global
       and HKLM:\SOFTWARE\WOW6432Node\Siemens\Automation\_InstalledSW\TIAP19\Global,
       with PublicAPI\V19 appended.

  A candidate counts only when <dir>\Siemens.Engineering.dll exists.

  After a successful build the script checks:
    - exporter\bin\<Configuration>\TiaExport.exe exists
    - Siemens.Engineering.dll was not copied into that folder
    - the exe metadata has no type reference to
      Siemens.Engineering.EngineeringObject (that base class exists only in
      the fake compile-check assembly; a byte search is not used because the
      real interface name IEngineeringObject contains the same text)

.PARAMETER TiaPublicApiDir
  Folder that contains Siemens.Engineering.dll (the V19 PublicAPI directory).

.PARAMETER Configuration
  Build configuration passed to dotnet build -c. Default is Release.

.EXAMPLE
  .\build.ps1

.EXAMPLE
  .\build.ps1 -TiaPublicApiDir "D:\Program Files\Siemens\Automation\Portal V19\PublicAPI\V19"

.EXAMPLE
  .\build.ps1 -Configuration Release
#>
[CmdletBinding()]
param(
    [string]$TiaPublicApiDir,
    [string]$Configuration = 'Release'
)

$ErrorActionPreference = 'Stop'
if (Get-Variable -Name PSNativeCommandUseErrorActionPreference -ErrorAction SilentlyContinue) {
    $PSNativeCommandUseErrorActionPreference = $false
}

function Fail([string]$Message) {
    Write-Error -ErrorAction Continue $Message
    exit 1
}

function Test-ApiDir([string]$Dir) {
    if ([string]::IsNullOrWhiteSpace($Dir)) {
        return $false
    }
    $dll = Join-Path $Dir 'Siemens.Engineering.dll'
    return (Test-Path -LiteralPath $dll -PathType Leaf)
}

if ($env:OS -ne 'Windows_NT') {
    Fail "build.ps1 builds TiaExport on Windows against the TIA Portal V19 Openness API. This host is not Windows. On Linux or macOS the syntax check is: dotnet build TiaExport.csproj -c Release -p:UseOpennessStub=true (output goes to bin/stub, and that flag fails the build on Windows)."
}

$dotnetCmd = Get-Command dotnet -ErrorAction SilentlyContinue
if (-not $dotnetCmd) {
    Fail "The dotnet CLI was not found on PATH. Install the .NET SDK, then run .\build.ps1 again from the exporter folder."
}

$defaultApi = 'C:\Program Files\Siemens\Automation\Portal V19\PublicAPI\V19'
$resolvedDir = $null

if (-not [string]::IsNullOrWhiteSpace($TiaPublicApiDir)) {
    $passed = $TiaPublicApiDir.Trim().Trim('"')
    try {
        $passed = [System.IO.Path]::GetFullPath($passed)
    } catch {
        Fail "TiaPublicApiDir is not a valid path: '$TiaPublicApiDir'. Pass -TiaPublicApiDir `"C:\...\PublicAPI\V19`" (the folder that contains Siemens.Engineering.dll)."
    }
    if (-not (Test-ApiDir $passed)) {
        $checked = Join-Path $passed 'Siemens.Engineering.dll'
        Fail "TiaPublicApiDir was set to '$passed' but Siemens.Engineering.dll was not found at '$checked'. Pass -TiaPublicApiDir `"C:\...\PublicAPI\V19`". No other location was tried."
    }
    $resolvedDir = $passed
} else {
    if (Test-ApiDir $defaultApi) {
        $resolvedDir = $defaultApi
    } else {
        $regKeys = @(
            'HKLM:\SOFTWARE\Siemens\Automation\_InstalledSW\TIAP19\Global',
            'HKLM:\SOFTWARE\WOW6432Node\Siemens\Automation\_InstalledSW\TIAP19\Global'
        )
        foreach ($key in $regKeys) {
            try {
                if (-not (Test-Path -LiteralPath $key)) {
                    continue
                }
                $prop = Get-ItemProperty -LiteralPath $key -Name 'Path' -ErrorAction SilentlyContinue
                if ($null -eq $prop -or [string]::IsNullOrWhiteSpace([string]$prop.Path)) {
                    continue
                }
                $install = ([string]$prop.Path).Trim().TrimEnd('\')
                $candidate = Join-Path (Join-Path $install 'PublicAPI') 'V19'
                if (Test-ApiDir $candidate) {
                    $resolvedDir = [System.IO.Path]::GetFullPath($candidate)
                    break
                }
            } catch {
                continue
            }
        }
    }
}

if ([string]::IsNullOrWhiteSpace($resolvedDir)) {
    Fail "Could not find TIA Portal V19 PublicAPI (Siemens.Engineering.dll). Install TIA Portal V19 with the Openness component, or pass -TiaPublicApiDir `"C:\...\PublicAPI\V19`". Checked '$defaultApi' and registry value Path under HKLM:\SOFTWARE\Siemens\Automation\_InstalledSW\TIAP19\Global and HKLM:\SOFTWARE\WOW6432Node\Siemens\Automation\_InstalledSW\TIAP19\Global (Path + PublicAPI\V19)."
}

$stale = @(
    (Join-Path $PSScriptRoot 'bin'),
    (Join-Path $PSScriptRoot 'obj'),
    (Join-Path (Join-Path $PSScriptRoot 'compile-check') 'bin'),
    (Join-Path (Join-Path $PSScriptRoot 'compile-check') 'obj')
)
foreach ($dir in $stale) {
    if (Test-Path -LiteralPath $dir) {
        Remove-Item -LiteralPath $dir -Recurse -Force
    }
}

$csproj = Join-Path $PSScriptRoot 'TiaExport.csproj'
Write-Host "Building $csproj"
Write-Host "Configuration: $Configuration"
Write-Host "TIA PublicAPI: $resolvedDir"

& dotnet build "$csproj" -c $Configuration "-p:TiaPublicApiDir=$resolvedDir"
if ($LASTEXITCODE -ne 0) {
    $code = $LASTEXITCODE
    if (-not $code) { $code = 1 }
    Write-Error -ErrorAction Continue "dotnet build failed with exit code $code."
    exit $code
}

$outDir = Join-Path (Join-Path $PSScriptRoot 'bin') $Configuration
$exe = Join-Path $outDir 'TiaExport.exe'
if (-not (Test-Path -LiteralPath $exe -PathType Leaf)) {
    Fail "Build finished but TiaExport.exe was not found at '$exe'. The Windows output must be exporter\bin\$Configuration\TiaExport.exe."
}

$copiedDll = Join-Path $outDir 'Siemens.Engineering.dll'
if (Test-Path -LiteralPath $copiedDll) {
    Fail "Siemens.Engineering.dll was copied to '$outDir'. The Openness reference is Private=false and must not sit next to TiaExport.exe. Delete exporter\bin and exporter\obj and run .\build.ps1 again."
}

# Returns $true when the assembly's metadata has a TypeRef named
# Siemens.Engineering.EngineeringObject. That base class exists only in the fake
# compile-check assembly, so a real build never references it. A plain byte scan
# cannot be used: the real interface name IEngineeringObject contains the same
# text, and the metadata heap stores EngineeringObject as a suffix of it.
function Test-StubTypeReference([string]$Path) {
    $b = [System.IO.File]::ReadAllBytes($Path)
    $pe = [BitConverter]::ToInt32($b, 0x3c)
    if ([BitConverter]::ToUInt32($b, $pe) -ne 0x00004550) { throw "Not a PE file: $Path" }
    $nsec = [BitConverter]::ToUInt16($b, $pe + 6)
    $optsz = [BitConverter]::ToUInt16($b, $pe + 20)
    $opt = $pe + 24
    $magic = [BitConverter]::ToUInt16($b, $opt)
    if ($magic -eq 0x10b) { $dd = $opt + 96 } else { $dd = $opt + 112 }
    $cliRva = [BitConverter]::ToUInt32($b, $dd + 14 * 8)
    $sections = @()
    $so = $opt + $optsz
    for ($i = 0; $i -lt $nsec; $i++) {
        $s = $so + 40 * $i
        $sections += ,@([BitConverter]::ToUInt32($b, $s + 12), [BitConverter]::ToUInt32($b, $s + 8), [BitConverter]::ToUInt32($b, $s + 16), [BitConverter]::ToUInt32($b, $s + 20))
    }
    function RvaToOffset([uint32]$rva) {
        foreach ($sec in $sections) {
            $size = [Math]::Max($sec[1], $sec[2])
            if ($rva -ge $sec[0] -and $rva -lt ($sec[0] + $size)) { return [int]($sec[3] + $rva - $sec[0]) }
        }
        throw "RVA $rva not found in $Path"
    }
    $cli = RvaToOffset $cliRva
    $md = RvaToOffset ([BitConverter]::ToUInt32($b, $cli + 8))
    $vlen = [BitConverter]::ToUInt32($b, $md + 12)
    $off = $md + 16 + $vlen
    $nstreams = [BitConverter]::ToUInt16($b, $off + 2)
    $off += 4
    $streams = @{}
    for ($k = 0; $k -lt $nstreams; $k++) {
        $sOff = [BitConverter]::ToUInt32($b, $off)
        $e = $off + 8
        while ($b[$e] -ne 0) { $e++ }
        $name = [System.Text.Encoding]::ASCII.GetString($b, $off + 8, $e - ($off + 8))
        $streams[$name] = [int]($md + $sOff)
        $off = ($e + 1 + 3) -band (-bnot 3)
    }
    $t = $streams['#~']
    if ($null -eq $t) { $t = $streams['#-'] }
    $strBase = $streams['#Strings']
    $heapSizes = $b[$t + 6]
    if ($heapSizes -band 1) { $strSz = 4 } else { $strSz = 2 }
    if ($heapSizes -band 2) { $guidSz = 4 } else { $guidSz = 2 }
    if ($heapSizes -band 4) { $blobSz = 4 } else { $blobSz = 2 }
    $valid = [BitConverter]::ToUInt64($b, $t + 8)
    $p = $t + 24
    $rows = @{}
    for ($i = 0; $i -lt 64; $i++) {
        if (($valid -shr $i) -band 1) {
            $rows[$i] = [BitConverter]::ToUInt32($b, $p)
            $p += 4
        }
    }
    function RowCount([int]$tbl) {
        if ($rows.ContainsKey($tbl)) { return [int64]$rows[$tbl] }
        return [int64]0
    }
    function SimpleSize([int]$tbl) {
        if ((RowCount $tbl) -ge 65536) { return 4 }
        return 2
    }
    # ResolutionScope coded index: Module, ModuleRef, AssemblyRef, TypeRef (2 tag bits)
    $maxScope = [int64]0
    foreach ($tbl in @(0, 26, 35, 1)) { if ((RowCount $tbl) -gt $maxScope) { $maxScope = RowCount $tbl } }
    if ($maxScope -ge 16384) { $scopeSz = 4 } else { $scopeSz = 2 }
    # Table order puts Module (0) before TypeRef (1).
    $p += (RowCount 0) * (2 + $strSz + 3 * $guidSz)
    $typeRefRow = $scopeSz + 2 * $strSz
    function GetHeapString([int]$idx) {
        $o = $strBase + $idx
        $e = $o
        while ($b[$e] -ne 0) { $e++ }
        return [System.Text.Encoding]::UTF8.GetString($b, $o, $e - $o)
    }
    for ($r = 0; $r -lt (RowCount 1); $r++) {
        $q = $p + $r * $typeRefRow + $scopeSz
        if ($strSz -eq 2) {
            $nameIdx = [BitConverter]::ToUInt16($b, $q)
            $nsIdx = [BitConverter]::ToUInt16($b, $q + 2)
        } else {
            $nameIdx = [BitConverter]::ToUInt32($b, $q)
            $nsIdx = [BitConverter]::ToUInt32($b, $q + 4)
        }
        if ((GetHeapString $nsIdx) -eq 'Siemens.Engineering' -and (GetHeapString $nameIdx) -eq 'EngineeringObject') {
            return $true
        }
    }
    return $false
}

try {
    $stubRef = Test-StubTypeReference $exe
} catch {
    Fail "Could not read the metadata of '$exe' to check for stub contamination: $($_.Exception.Message)"
}
if ($stubRef) {
    Remove-Item -LiteralPath $exe -Force -ErrorAction SilentlyContinue
    Fail "TiaExport.exe at '$exe' references the type Siemens.Engineering.EngineeringObject. That type exists only in the fake compile-check assembly (stub contamination). Do not pass -p:UseOpennessStub=true on Windows. Delete exporter\bin and exporter\obj and run .\build.ps1 again."
}

$exeFull = [System.IO.Path]::GetFullPath($exe)
$apiFull = [System.IO.Path]::GetFullPath($resolvedDir)
Write-Host ""
Write-Host "TiaExport build succeeded."
Write-Host "Exe: $exeFull"
Write-Host "TIA PublicAPI: $apiFull"
exit 0
