# TiaExport: TIA Portal V19 Openness exporter (read-only)

TiaExport is a .NET Framework 4.8 console app. It exports a TIA Portal V19 project into the folder layout that `../tia2md.py` reads:

- SimaticML XML for blocks, tag tables, PLC data types, and technology objects
- generated SCL sources
- `hardware.json` and `export_info.json`

> **Status: tested against TIA Portal V19 Openness.** TiaExport has been run on TIA Portal V19, and tia2md has converted those exports. Coverage includes LAD, FBD, SCL, STL, DBs, UDTs, tag tables and hardware configuration.
>
> On Windows, the one-shot build is `.\build.ps1` in this folder (from the repo root, `.\exporter\build.ps1`). It locates the V19 PublicAPI, cleans `bin/` and `obj/`, builds Release against the real `Siemens.Engineering.dll`, and checks the exe. The manual command `dotnet build -c Release` still works. Do not pass `-p:UseOpennessStub=true` on Windows: the build fails on purpose.
>
> `-p:UseOpennessStub=true` is a Linux/macOS syntax check. Stub builds write only to `bin/stub/` and `obj/stub/` (for example `bin/stub/Release/`). They do not create or overwrite `bin/Release/`. The flag produces a fake `Siemens.Engineering.dll` from `compile-check/`. Never ship the fake DLL. A stub compile only shows that the C# matches the members the stub declares.
>
> Some call shapes in `src/` are still marked `UNVERIFIED` and are listed below. Run the exporter on a copy of the project. If GenerateSource misbehaves, pass `--no-sources`. Check `export_log.json` afterwards.

## What it does

1. **Connects to TIA Portal** in one of two ways:
   - **Attach** to a running TIA Portal (the default). Use `--pid` if more than one instance is running.
   - **Open an `.ap19`** given on the command line. TIA starts headless, or with its UI if you pass `--with-ui`.
2. **Finds every `PlcSoftware`.** It walks all devices, including grouped and ungrouped devices, and every nested device item, looking for a `SoftwareContainer`. The log reports how many devices came from `project.Devices`, `DeviceGroups`, and `UngroupedDevicesGroup` (plus the unique total) and then `PLC software found: N (...)`. A slave-CPU copy of a larger project can correctly report 1 PLC.
3. **Exports each PLC to `<out>/<PLC name>/`:**
   - **`Program blocks/<group path>/<Block>.xml`:** every OB/FB/FC/DB in every user group, recursively. Uses `Export(FileInfo, ExportOptions.WithDefaults | ExportOptions.WithReadOnly)`.
     - Know-how-protected blocks are **skipped and logged** as `skipped`.
     - Inconsistent blocks: without `--compile` they are **skipped** and logged as `block is inconsistent; skipped because compile was off (--compile not given)`. With `--compile`, a block still inconsistent after compiling is logged as a warning and the export is attempted.
     - System block groups are included only with `--include-system-blocks`. When that flag is off, the log records how many system block groups were not exported.
   - **`technology_objects/<group path>/<TO>.xml`:** every technology object under `PlcSoftware.TechnologicalObjectGroup` (the system group and its user groups, recursively). Same `Export(FileInfo, ExportOptions.WithDefaults | ExportOptions.WithReadOnly)` call and `<Name>.xml` file naming as blocks. Know-how-protected TOs are skipped; inconsistent TOs follow the same compile-on/off rules as blocks. Types or versions that throw from `Export` are logged as `error` and the walk continues. Turn this off with `--no-technology-objects` (export is on by default).
   - **`PLC tags/<group path>/<Table>.xml`:** every tag table. The tag-table export contains both the tags and the user constants (`SW.Tags.PlcUserConstant`), and tia2md reads both.
   - **`PLC data types/<group path>/<UDT>.xml`:** every PLC data type. Know-how-protected types are skipped and logged.
   - **`External sources/<group path>/<Block>.scl`:** `GenerateSource` output for SCL blocks (turn off with `--no-sources`). tia2md ignores these files. They are kept for people to read and diff.
4. **Writes `hardware.json`** (schema `tia-export.hardware/1`). It contains:
   - every device with its items (order number, firmware, position, classification)
   - network nodes (IP address, subnet mask, PROFINET device name and whether it is auto-generated, subnet)
   - IO-system membership (controller or device)
   - a `plcs` list that maps each CPU folder to its device
5. **Writes `export_info.json`.** It contains the project name, project path, project version (from `--project-version`, otherwise the project's `Version` attribute if it has one), author, project last-modified time, TIA version, Openness assembly version, export time, a `cpus` map (`model` = order number), and counts.
6. **Writes logs:**
   - `export_log.txt` (readable; levels are padded, e.g. `[error  ]`). The last line is an unpadded, grep-friendly total: `SUMMARY ok=N skipped=N error=N warning=N` (export items only; compiler messages are not counted).
   - `errors.txt`: only the error lines (export item errors and error-level compiler messages), so `type errors.txt` is enough to see what failed.
   - `export_log.json` (one entry per item: `ok` / `skipped` / `error` / `warning`).
7. **Compile messages (only with `--compile`).** After `Compile()`, the `CompilerResult.Messages` tree (`CompilerResultMessage`: `State`, `Path`, `Description`, `ErrorCount`, `WarningCount`, child `Messages`) is walked depth-first. Each message becomes one `export_log.txt` line: `HH:mm:ss [<level>] <CPU> compile-msg <Path> :: <Description>`, level = `error` / `warning` / `info` (Success and Information map to `info`). At most `--max-compile-messages` (default 500) messages per PLC are logged; if there are more, an info line says `compile messages truncated, logged X of Y`. The same messages go to `compile_messages.json`:
   - `schema` (`tia-export.compile_messages/1`), `tool`, `max_compile_messages`
   - `plcs[]`: `cpu`, `plc_software`, `state`, `error_count`, `warning_count`, `message_total` (all messages in the tree), `message_logged`, `truncated`, `messages[]` (`level`, `state`, `depth`, `path`, `description`, `error_count`, `warning_count`). If `Compile()` throws: `state: "failed"` and `exception`.
8. **Writes `manifest.json`** in the output root (schema `tia-export.manifest/1`), also after a fatal error:
   - `tool_version` (e.g. `TiaExport 0.3.0`), `tia_version` (`V19`), `timestamp` and `started` (local time with UTC offset, e.g. `2026-11-04T12:11:00-06:00`)
   - `project_name` (placeholder field; `null` if no project was opened)
   - `compile`: `enabled` (true/false); when enabled also `max_messages`, `messages_file`, and per-PLC `cpu`, `state`, `error_count`, `warning_count`, `message_total`, `truncated`
   - `blocks[]`: `cpu`, `path` (relative target path), `name`, `type` (OB/FB/FC/GlobalDB/...), `language` (`null` if unknown), `status` (`ok` / `skipped` / `error`), `file` (relative exported XML, only for `ok`), `sha256` (of the exported XML, only for `ok`), `error` (error or skip reason)
   - `totals`: `blocks`, `blocks_ok`, `blocks_skipped`, `blocks_error`, and the whole log's `log_ok`, `log_skipped`, `log_errors`, `log_warnings`
   - `project_hash` **only with `--hash-project`**: `before` and `after` snapshots, each `when` (`before_open` / `after_close`, or `while_attached` in attach mode, where only one snapshot exists and `after` is `null`), `time`, `project_file`, `project_file_sha256`, `file_count`, `files[]` (`path`, `size`, `sha256`) for every file under the `.ap19` folder, and `tree_sha256` (sha256 of the sorted `path<TAB>size<TAB>sha256` lines). `unchanged` compares the two `tree_sha256` values. Files are opened read-only with sharing; nothing is written to the project folder. Hashing a large project folder takes time.
   tia2md only reads `*.xml`, `export_info.json` and `hardware.json`, so `manifest.json` and `compile_messages.json` in the export root are ignored by the converter (not to be confused with the converter's own output `manifest.json`).

Errors are handled one item at a time: a failed block, technology object, table, type, or source is logged and the export continues.

**Exit codes:**
- `0`: everything exported
- `1`: finished, but some items had errors
- `2`: fatal. Couldn't connect, no project, or the output folder isn't empty.

**Read-only behaviour:**
- The exporter **never calls `Project.Save()`**.
- It closes the project only if it opened it. When attached, it only detaches.
- `--compile` is the one exception: it runs `ICompilable.Compile()` on each PLC. That changes the in-memory project, and when attached, that is the user's open session. The project is still never saved. Leave `--compile` off unless inconsistent blocks keep failing to export.

## Prerequisites (Windows engineering station)

1. **TIA Portal V19, with the *TIA Openness* component** selected in the TIA installer. It provides `PublicAPI\V19\Siemens.Engineering.dll`.
2. **Membership in the local Windows group `Siemens TIA Openness`.** The installer creates the group. An administrator adds the user:
   ```
   net localgroup "Siemens TIA Openness" "DOMAIN\user" /add
   ```
   or uses `lusrmgr.msc`. **Log off and on again** so the token picks up the group. Without it, connecting fails with a security or permission exception.
3. **.NET Framework 4.8**, plus either Visual Studio 2019/2022 (".NET desktop development" workload) or the .NET SDK with the 4.8 targeting pack.
4. **A 64-bit process.** The project sets `PlatformTarget=x64`, because Openness only loads into 64-bit processes.

## First-connect approval (Openness firewall)

The first time `TiaExport.exe` attaches to or starts TIA Portal, TIA shows an **Openness access prompt**. The prompt names the application, its path, and (in recent versions) its hash. Choose **Yes** to allow it once, or **Yes to all** to remember it.

- The approval is stored per executable **and per file hash**, so every rebuild of the exe asks again. Approve it at the station each time, or keep one released build.
- Earlier versions keep approvals under `HKLM\SOFTWARE\Siemens\Automation\Openness\<ver>\Whitelist`. For V19 this is UNVERIFIED. Don't hand-edit it; use the prompt.
- Run interactively the first time, even for the headless `.ap19` mode, so someone is there to answer the prompt. A scheduled or non-interactive run will hang or fail until the exe has been approved.

## Build

```bat
cd exporter
.\build.ps1
REM PublicAPI not in the default location:
.\build.ps1 -TiaPublicApiDir "D:\Program Files\Siemens\Automation\Portal V19\PublicAPI\V19"
REM manual build (does not locate the API, clean bin/obj, or verify the exe):
dotnet build -c Release
dotnet build -c Release -p:TiaPublicApiDir="D:\Program Files\Siemens\Automation\Portal V19\PublicAPI\V19"
REM or open TiaExport.csproj in Visual Studio and build Release|x64
```

`.\build.ps1` is the primary Windows build (from the repo root, `.\exporter\build.ps1`). It resolves the V19 PublicAPI directory (`-TiaPublicApiDir` if passed, otherwise `C:\Program Files\Siemens\Automation\Portal V19\PublicAPI\V19`, otherwise the TIAP19 registry `Path` plus `PublicAPI\V19`), and it accepts a directory only when `Siemens.Engineering.dll` is in it. It refuses to run off Windows or when `dotnet` is not on PATH. It deletes stale `bin`, `obj`, `compile-check\bin` and `compile-check\obj` under this folder, then runs `dotnet build -c Release -p:TiaPublicApiDir=<resolved>`. It never passes `UseOpennessStub`. Afterwards it checks that `bin\<Configuration>\TiaExport.exe` exists (Release by default), that `Siemens.Engineering.dll` was not copied beside it, and that the exe metadata does not reference the stub-only base class `Siemens.Engineering.EngineeringObject` (a plain text search cannot tell it apart from the real interface `IEngineeringObject`). If that check fails, `build.ps1` deletes the exe and exits non-zero.

`dotnet build -c Release` is the manual command and uses the same real TIA Portal V19 `Siemens.Engineering.dll`. Do not pass `-p:UseOpennessStub=true` on Windows. That flag is a Linux/macOS syntax check, the build fails on Windows, and a stub build writes only under `bin/stub/` and `obj/stub/` (for example `bin/stub/Release/`). An older stub build may have left files in `bin/` or `obj/`; `.\build.ps1` deletes those before it compiles.

`Siemens.Engineering.dll` is referenced with `Private=false`, so it is **not** copied next to the exe.

At runtime, `Program.cs` registers an `AssemblyResolve` handler before any Openness type is touched. The handler loads `Siemens.Engineering*.dll` from the first of these that works:

1. `--api-dir`
2. the `TIA_OPENNESS_DIR` environment variable
3. the Openness registry key `HKLM\SOFTWARE\Siemens\Automation\Openness\19.0\PublicAPI\*` (value `Siemens.Engineering`)
4. `C:\Program Files\Siemens\Automation\Portal V19\PublicAPI\V19`

It also checks a `net48\` subfolder of that directory.

## Run

```bat
REM attach to the running TIA Portal (approve the prompt in TIA the first time)
bin\Release\TiaExport.exe --out C:\tia2md\export

REM open a project file (a copy is recommended), with a recorded version label
bin\Release\TiaExport.exe "C:\tia2md\<YourProject>.ap19" --out C:\tia2md\export --project-version 2026.10-r3

REM then
python ..\tia2md.py convert --in C:\tia2md\export --out C:\tia2md\md
```

Options: `--pid`, `--with-ui`, `--project-version`, `--api-dir`, `--include-system-blocks`, `--no-sources`, `--no-technology-objects`, `--no-hardware`, `--compile`, `--max-compile-messages <n>`, `--hash-project`, `--overwrite`, `--progress`. Run `--help` for details.

- The output folder must be empty unless you pass `--overwrite`. Even then, only each target file is replaced.
- Keep the path short, for example `C:\tia2md\export`. TIA's own `Export()` may reject paths longer than 260 characters.
- For the full flow (export, then tia2md, then Git), use `../run_pipeline.ps1`.

## Members to check against the TIA Portal V19 Openness API

TiaExport has been run against TIA Portal V19. Each row below was still written from the Openness documentation and earlier versions, and the matching code is marked `UNVERIFIED` in `src/`. If a Windows Release build fails, check the member in the Visual Studio Object Browser against `Siemens.Engineering.dll`. `compile-check/AssumedOpennessApi.cs` lists the members the Linux stub declares. A missing member shows up as a compile error on `dotnet build -c Release`, not on the stub build.

| # | Assumption | Where | If wrong |
|---|---|---|---|
| 1 | `PublicAPI\V19\Siemens.Engineering.dll` path and registry key layout `Openness\19.0\PublicAPI\<ver>` -> value `Siemens.Engineering` | csproj, `Program.ResolveApiDir` | pass `-p:TiaPublicApiDir` / `--api-dir` |
| 2 | `TiaPortal.GetProcesses()`, `TiaPortalProcess.Id/ProjectPath/Attach()`; `Dispose()` on an attached portal only detaches | `Exporter.Run` | adjust the attach code |
| 3 | `Projects.Open(FileInfo)` is enough. UMAC-protected projects need the `Open(FileInfo, UmacDelegate)` overload; projects from older versions need an upgrade first | `Exporter.Run` | open the project in TIA and use attach mode |
| 4 | `Project.Devices`, `DeviceGroups` (`DeviceUserGroup.Devices/Groups`), `UngroupedDevicesGroup.Devices` | `AllDevices` | devices may be missed or duplicated (deduplicated by reference) |
| 5 | `DeviceItem.GetService<SoftwareContainer>().Software as PlcSoftware` | `FindPlcs` | fewer than 6 PLCs found: check the log line "PLC software found" |
| 6 | `PlcBlockGroup` is the shared base of the system and user block groups, with `Blocks`/`Groups`; same for `PlcTagTableGroup` (`TagTables`) and `PlcTypeGroup` (`Types`) | export helpers | compile error with the real DLL: change the parameter types |
| 7 | `PlcSystemBlockGroup` derives from `PlcBlockGroup` (only with `--include-system-blocks`) | `ExportPlc` | system blocks are not exported; the skipped group count is still logged |
| 8 | `PlcBlock.IsKnowHowProtected`, `IsConsistent`, `ProgrammingLanguage`; `PlcType.IsKnowHowProtected`; `Export(FileInfo, ExportOptions)` throws if the file exists (handled) | export helpers | logged per item |
| 9 | `PlcExternalSourceSystemGroup.GenerateSource(IEnumerable<IGenerateSource>, FileInfo, GenerateOptions)`, with `PlcBlock` implementing `IGenerateSource` (namespace `SW.ExternalSources`) | `GenerateScl` | logged as a warning; use `--no-sources` |
| 10 | Hardware: `NetworkInterface` service with `Nodes`, `IoControllers[].IoSystem`, `IoConnectors[].ConnectedToIoSystem`, `InterfaceType`; `Node.ConnectedSubnet`; attribute names `Address`, `SubnetMask`, `PnDeviceName`, `PnDeviceNameAutoGeneration`, `OrderNumber`, `FirmwareVersion`; `DeviceItem.Classification/PositionNumber/TypeIdentifier` | `DescribeItem` | wrapped in try/catch, so missing values become `null` in `hardware.json` |
| 11 | `Project.GetAttribute("LastModified" / "Version" / "Author")` | `WriteExportInfo` | falls back to the `.ap19` file's write time, or `null` |
| 12 | TIA version = major version of the loaded `Siemens.Engineering` assembly (`V19`) | `WriteExportInfo` | cosmetic |
| 13 | The tag-table export contains user constants as `SW.Tags.PlcUserConstant`; UDT-typed DB members are expanded in `<Sections>` with `WithDefaults` | tia2md | tia2md also expands from the UDT doc and flags `note: expanded from UDT` |
| 14 | Behaviour of the access prompt and approval storage in V19 | README | - |
| 16 | `CompilerResult.Messages` / `CompilerResultMessage.Messages` enumerate as `IEnumerable<CompilerResultMessage>`; `CompilerResultMessage.State/Path/Description/ErrorCount/WarningCount` | `WalkCompileMessages` | compile error with the real DLL: adjust the walk |
| 15 | F-CPU safety blocks: exporting them may be refused | logged per item | expected; they are listed as errors or skips |
| 17 | `PlcSoftware.TechnologicalObjectGroup` is a `TechnologicalInstanceDBGroup` in namespace `Siemens.Engineering.SW.TechnologicalObjects`, with `TechnologicalObjects` (`TechnologicalInstanceDBComposition`) and `Groups` (`TechnologicalInstanceDBUserGroupComposition`). Types live in `Siemens.Engineering.dll` on V19 (V21 moved them to `Siemens.Engineering.Step7.dll`) | `ExportTechnologicalObjects` | compile error with the real DLL: adjust the using / types; or catch around the group read (already wrapped in `Try`) |
| 18 | `TechnologicalInstanceDBUserGroup` also has `TechnologicalObjects` and `Groups` (objects in a user group; analogous to `PlcBlockUserGroup.Blocks`, not shown as a snippet in the group docs) | `ExportTechnologicalObjectComposition` | TOs in user groups are missed |
| 19 | `TechnologicalInstanceDB` has `Name`, `Number`, `IsKnowHowProtected`, `IsConsistent`, and `Export(FileInfo, ExportOptions)`; only consistent TOs export; some TO types or versions throw | `ExportOneTechnologicalObject` | logged per item as `skipped` or `error`; the walk continues |

## compile-check/ (Linux syntax check only)

Do not run this on Windows. `UseOpennessStub=true` fails the build when `OS` is `Windows_NT`. Do not ship anything it produces.

```bash
dotnet build TiaExport.csproj -c Release -p:UseOpennessStub=true -warnaserror
```

Stub builds write only to `exporter/bin/stub/` and `exporter/obj/stub/` (for example `bin/stub/Release/TiaExport.exe`). They do not create or overwrite `bin/Release/`, `compile-check/bin`, or `compile-check/obj`.

`-p:UseOpennessStub=true` is strictly for a Linux/macOS syntax check. It builds a **fake** `Siemens.Engineering.dll` from `compile-check/AssumedOpennessApi.cs` and compiles the exporter against that fake assembly. The fake DLL does nothing. Never run this flag on Windows (the build errors), and never ship or load the fake DLL.

On Windows, run `.\build.ps1` (or `dotnet build -c Release`) against the real TIA Portal V19 `Siemens.Engineering.dll`. A missing member then shows up as a compile error against the real assembly.
