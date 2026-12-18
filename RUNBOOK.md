# tia2md 0.7.0 - offline runbook (Windows with TIA Portal V19)

Short steps for a machine with TIA Portal V19.
Unpack this tree to C:\tia2md. Work only on a COPY of the TIA project.
Never point this at a production PLC or a plant network. The exporter does not save the project.

## 1. Python (converter)

    python --version

Need Python 3.x. tia2md.py uses the standard library only: no pip, no extra packages.

    cd C:\tia2md
    python -m unittest discover tests

Expected: 66 tests, all OK (Ran 66 tests ... OK).
If unittest is missing, the install is not a full Python. Fix that before converting.

## 2. Build the exporter (no NuGet)

On a machine with internet/NuGet or a normal setup, run .\exporter\build.ps1.

On a machine without internet access, "dotnet build" tries NuGet and fails with NU1301, so use the command below instead.

Compile with the .NET SDK's csc.dll and the .NET Framework reference DLLs, against that machine's
Siemens.Engineering.dll. Target is .NET Framework 4.8, x64, C# 7.3, five files under exporter\src,
plus App.config copied next to the exe as TiaExport.exe.config.

The command below compiles the five source files under exporter\src.
SDK folder names vary by installed version; the Get-ChildItem line picks the newest SDK.
If csc reports a missing assembly, add /r: for that DLL from the same $r folder.

    $src = "C:\tia2md\exporter"
    $out = "C:\tia2md\exporter-run"
    $tia = "C:\Program Files\Siemens\Automation\Portal V19\PublicAPI\V19"
    $fw  = "C:\Windows\Microsoft.NET\Framework64\v4.0.30319"
    $ref = "C:\Program Files (x86)\Reference Assemblies\Microsoft\Framework\.NETFramework\v4.8"
    $sdk = (Get-ChildItem "C:\Program Files\dotnet\sdk" -Directory |
            Sort-Object { [version]($_.Name -replace "-.*$","") } -Descending |
            Select-Object -First 1).FullName
    $csc = Join-Path $sdk "Roslyn\bincore\csc.dll"
    $r = if (Test-Path (Join-Path $ref "mscorlib.dll")) { $ref } else { $fw }
    New-Item -ItemType Directory -Force $out | Out-Null
    $refs = @(
      (Join-Path $tia "Siemens.Engineering.dll"),
      (Join-Path $r "mscorlib.dll"),
      (Join-Path $r "System.dll"),
      (Join-Path $r "System.Core.dll"),
      (Join-Path $r "System.Xml.dll")
    ) | ForEach-Object { "/r:$_" }
    & dotnet exec $csc /nologo /t:exe /platform:x64 /langversion:7.3 /nostdlib /out:"$out\TiaExport.exe" @refs "$src\src\Program.cs" "$src\src\Options.cs" "$src\src\ExportLog.cs" "$src\src\Json.cs" "$src\src\Exporter.cs"
    Copy-Item "$src\App.config" "$out\TiaExport.exe.config" -Force

Confirm TiaExport.exe and TiaExport.exe.config are in $out.

The Windows account must be in the local group "Siemens TIA Openness" (then log off and on).
Each new exe hash shows a TIA Openness approval prompt. Click Yes / Yes to all at the station.
A rebuilt exe asks again.

## 3. Export (always a project COPY)

--compile compiles in memory and does not save. --hash-project is read-only. --no-sources skips SCL GenerateSource. Technology objects (PID, axes, ...) are exported by default under `<CPU>/technology_objects/`; pass `--no-technology-objects` to skip them. When `--include-system-blocks` is omitted, the log states how many system block groups were not exported. Device and PLC discovery counts are also logged.

    cd C:\tia2md\exporter-run
    .\TiaExport.exe "D:\TIA\Copies\<YourProject>.ap19" --out C:\Users\<you>\tiaexp\export --compile --hash-project --no-sources

Typical flags: path to the .ap19 copy, --out, optional --compile, --hash-project, --no-sources, --no-technology-objects, --overwrite.
Close TIA first if you open the .ap19 from the command line, or attach to a running session and omit the path.

The last log line is:

    SUMMARY ok=N skipped=N error=N warning=N

Those counts are export items, not compiler messages. Exit code 0 = all items exported.
Exit code 1 = finished, but at least one item had an error (look at errors.txt; with --compile also compile_messages.json).
Exit code 2 = fatal (could not connect, no project, or the output folder was not empty).

## 4. Convert to Markdown

    cd C:\tia2md
    python tia2md.py convert --in C:\Users\<you>\tiaexp\export --out C:\Users\<you>\tiaexp\md

Default catalog is compact (PLC tags + DB top-level members). Optional flags:

    --catalog-depth 0          PLC tags + DB names only
    --catalog-depth N          include nested members down to depth N (default 1)
    --catalog-full             old fully expanded catalog (can be huge)
    --catalog-max-rows 200000  safety cap; truncated=true if hit
    --sqlite                   also write tia2md.db (schema 2; see docs\SQLITE.md)
    --lean                     compact Markdown, same files and doc_ids (see below)

Lean Markdown: to measure how much smaller it is, convert the same export twice
(different --out folders) and compare the "markdown ... chars" console lines,
or the markdown_chars value in each manifest.json:

    python tia2md.py convert --in C:\Users\<you>\tiaexp\export --out C:\Users\<you>\tiaexp\md_full
    python tia2md.py convert --in C:\Users\<you>\tiaexp\export --out C:\Users\<you>\tiaexp\md_lean --lean

Normal output in the --out folder:

    index.md
    manifest.json
    tags_catalog.csv
    tags_catalog.json
    cpus\<CPU>\blocks\*.md
    cpus\<CPU>\technology_objects\*.md   if technology objects were exported
    cpus\<CPU>\tags\*.md
    cpus\<CPU>\types\*.md
    cpus\<CPU>\hw.md           if hardware.json was exported

Console lines look like:

    tia2md: 21 docs, 55 tags (catalog compact depth=1), revision rev-... -> <out>
    tia2md: STL networks decoded: N, with warnings: M (observed TIA Portal V19 Openness XML format; XML authoritative)
    tia2md: markdown full: N chars in M .md files     ("lean" with --lean)

A large project can produce hundreds of docs.
The compact catalog default is much smaller than `--catalog-full`, which can be very large.
tag_count in manifest.json is the number of rows written to the catalog, not the fully expanded member count.

## 5. Common errors

- Inconsistent block not exported: only consistent (compiled) blocks export. Without --compile they are skipped.
  With --compile, a block that stays inconsistent is logged and export is attempted. The project is never saved.
- Know-how protected blocks/types are skipped and logged as skipped.
- NU1301 during build: do not use dotnet build. Use the csc.dll command in section 2.
- Exit code 1 after a finished export: something failed; the rest may be fine. Read errors.txt
  (and compile_messages.json if you passed --compile) before sharing. Those files may name blocks.
- Openness permission / access denied: not in "Siemens TIA Openness", or the approval prompt was not answered.
- Prompt appears again: the exe was rebuilt (new hash). Approve it once more.
- Output folder not empty: pass --overwrite, or use a new --out folder.
- Python test failures: you may have an incomplete copy of the tree. Re-unpack and rerun section 1.

## 6. Easy menu (optional)

From this folder:

    python tia_menu.py

Numbered choices: export, convert, export+convert, last-run status, quit. Paths are typed or pasted; Enter reuses the last value. Settings: `tia_menu_settings.json`. Log: `tia_menu_last_run.log`. Run section 1 first. Rebuild the exporter (section 2) so `TiaExport.exe` has `--progress` for the live percentage bar. TiaExport.exe itself only runs on a Windows machine with TIA Portal V19. The converter half of the menu works anywhere.

## 7. GUI (optional)

From this folder:

    python tia_gui.py

The window runs the same two programs as sections 3 and 4. Run section 1 first. The exporter still has to be built as in section 2. TiaExport.exe itself only runs on a Windows machine with TIA Portal V19.

- Pick TiaExport.exe, the .ap19 copy, and an output folder. Every TiaExport option has a control, all off or blank by default:
  - Checkboxes: --compile, --hash-project, --no-sources, --include-system-blocks, --no-technology-objects, --no-hardware, --with-ui, --overwrite.
  - Fields: --project-version (free text), --max-compile-messages (blank = 500), --api-dir (folder with Siemens.Engineering.dll; blank = auto).
  - Attach mode (--attach / --pid) is not offered in the GUI; it always opens the named .ap19 copy. Use the command line to attach.
  - Use --include-system-blocks when the converter reports unresolved system or technology block references.
- Export starts when the project path contains "copy", "copies", or "_r0" (any case). A folder named Copies counts. Otherwise tick "I confirm this is a copy".
- A non-empty output folder asks first. For the exporter, Yes passes --overwrite. With the --overwrite box ticked it does not ask.
- The log shows stdout and stderr while the UI stays responsive. Cancel kills the running program. On Windows it also stops child processes that program started.
- Exit code 1 means the export finished with export errors (see errors.txt). The status bar shows SUMMARY ok=N skipped=N error=N warning=N.
- Convert runs tia2md.py convert with this same Python. The export folder starts as the last exporter output. The status bar shows STL networks decoded: N, with warnings: M. The --sqlite and --lean checkboxes match the converter flags.
- Hover over any checkbox, field or button for about half a second to see what it does.
- Open output folder opens the chosen folder. Paths are saved in tia_gui_settings.json next to tia_gui.py.

Still no plant network and no PLC connection. The exporter does not save the project.
