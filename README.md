# tia2md

**tia2md** turns a Siemens TIA Portal project into plain Markdown (plus a tag catalog, a manifest and an optional SQLite database) that people, search tools and AI assistants can read.

```
TIA Portal project (.ap19)
   -> TiaExport.exe (TIA Openness, read-only)  ->  SimaticML XML + hardware.json
   -> tia2md.py convert                        ->  Markdown (+ --sqlite, --lean)
```

- Block logic (LAD, FBD, SCL, STL), interfaces, tag tables, UDTs, technology objects and hardware become Markdown pages with stable `doc_id`s and per-section citations.
- `--sqlite` also writes `tia2md.db` (blocks, interfaces, tags and who-reads/writes/calls cross references).
- `--lean` writes compact Markdown (summary header per block, capped tables, same file names and `doc_id`s) for feeding to an AI with a small context window.
- The converter is **Python 3.8+, standard library only, offline**. It has no network modules.

## Requirements

- Python 3.8 or newer for `tia2md.py`, `tia_gui.py` (tkinter) and `tia_menu.py`.
- To export from a real project: Windows with TIA Portal V19 and TIA Openness, plus the .NET Framework 4.8 toolchain to build `exporter/`. On Windows, `.\exporter\build.ps1` is the one-shot build.
- To just try the converter: nothing else. `samples/input/` is a small synthetic export.

## Quick start

```
python3 tia2md.py convert --in samples/input --out my_output
python3 tia2md.py convert --in samples/input --out my_output_lean --lean --sqlite
python3 -m unittest discover -s tests
```

### Sample output

The first command writes the same kind of pages that are checked in under `samples/output/`. The index starts like this:

```markdown
---
doc_id: "index"
doc_type: "index"
title: "TIA export index"
tia_project: "SAMPLE_Project"
project_version: "2026.10-r3"
generator: "tia2md 0.7.0"
---

# TIA export index - SAMPLE_Project

## CPU PLC_1 (6ES7 518-4AP00-0AB0)

- [Hardware](cpus/PLC_1/hw.md) `PLC_1/hw`
- [DB 212 DB_Machine1](cpus/PLC_1/blocks/DB_Machine1.md) `PLC_1/block/DB_Machine1`
- [DB 213 DB_Machine1Recipe](cpus/PLC_1/blocks/DB_Machine1Recipe.md) `PLC_1/block/DB_Machine1Recipe`
- [FB 210 FB_Machine1_Seq](cpus/PLC_1/blocks/FB_Machine1_Seq.md) `PLC_1/block/FB_Machine1_Seq`
- [FC 901 FC_Demo_PID](cpus/PLC_1/blocks/FC_Demo_PID.md) `PLC_1/block/FC_Demo_PID`
- [FC 900 FC_Demo_Pump_Start](cpus/PLC_1/blocks/FC_Demo_Pump_Start.md) `PLC_1/block/FC_Demo_Pump_Start`
- [FC 211 FC_Machine1_Step](cpus/PLC_1/blocks/FC_Machine1_Step.md) `PLC_1/block/FC_Machine1_Step`
- [TO 4250 PID_1](cpus/PLC_1/technology_objects/PID_1.md) `PLC_1/block/PID_1`
- [Tag table Demo_IO](cpus/PLC_1/tags/Demo_IO.md) `PLC_1/tagtable/Demo_IO`
- [Tag table IO_1](cpus/PLC_1/tags/IO_1.md) `PLC_1/tagtable/IO_1`
- [UDT UDT_Machine1Timeouts](cpus/PLC_1/types/UDT_Machine1Timeouts.md) `PLC_1/udt/UDT_Machine1Timeouts`
```

For a real project, build and run the exporter on a copy of the project (see `RUNBOOK.md` and `exporter/README.md`), then point `convert --in` at the export folder.

## Disclaimer

tia2md is an independent project. It is not affiliated with, endorsed by or supported by Siemens AG. TIA Portal, SIMATIC and Openness are trademarks of Siemens AG. The exporter only reads a project (it does not save it or write to a PLC), but always run it on a copy and check the output against TIA Portal before relying on it. Use at your own risk; see `LICENSE` (MIT).

## Parts

| Part | What it is | Runs on |
|---|---|---|
| `exporter/` | **TiaExport**, a C# Openness console app (.NET Framework 4.8, TIA V19). It exports SimaticML, SCL sources, `hardware.json` and `export_info.json`. Read-only. See `exporter/README.md`. | Windows with TIA Portal V19 + Openness |
| `tia2md.py` | Converts the export into Markdown, `tags_catalog.csv/.json`, `manifest.json` and optionally `tia2md.db`. | Anywhere |
| `tia_gui.py` | Offline tkinter window for the exporter and the converter. See **GUI** below. | Windows (the converter half runs anywhere) |
| `tia_menu.py` | Numbered terminal menu for the same two tools. See **Easy menu** below. | Windows (the converter half runs anywhere) |
| `RUNBOOK.md` | Short offline steps: unpack, self-test, build the exporter, export, convert. | Windows with TIA |
| `run_pipeline.ps1` | Runs exporter, then tia2md, then a local Git commit. **Untested.** | Windows with TIA |

None of these tools write to a PLC, and none of them save the TIA project. The output is static engineering documentation, labelled `knowledge_class: Retrieved`. It is never live plant state.

## End-to-end flow

```
TIA Portal V19 project (.ap19, or the open session)
   |  1. exporter\bin\Release\TiaExport.exe  --out <tmp>\export      (Openness, read-only)
   v
<tmp>\export\  <CPU>\Program blocks\..  <CPU>\technology_objects\..  <CPU>\PLC tags\..  <CPU>\PLC data types\..
               <CPU>\External sources\..*.scl  hardware.json  export_info.json  export_log.json
   |  2. python tia2md.py convert --in <tmp>\export --out <tmp>\rag [--asset-map <repo>\asset_map.yaml]
   |        [--catalog-depth N] [--catalog-full] [--catalog-max-rows N] [--sqlite] [--lean]
   v
<tmp>\rag\     index.md  cpus\<CPU>\{blocks,tags,types}\*.md  cpus\<CPU>\hw.md  assets\*.md
               tags_catalog.csv/.json  manifest.json (revision_id)
   |  3. compare revision_id with <repo>\rag\manifest.json
   |       same    -> no engineering change: the repo is not touched
   |       differs -> mirror into <repo>\export and <repo>\rag, run `tia2md diff`,
   |                 git commit "TIA export rev-...", git tag rev-...   (local only, never pushed)
   v
Git repo (history of every engineering revision) -> index <repo>\rag in your search or AI tool,
                                                    and record revision_id with the index
```

`run_pipeline.ps1` does all three steps:

```powershell
git init C:\tia2md\docs-repo                                     # once; put your asset_map.yaml at its root
.\run_pipeline.ps1 -Repo C:\tia2md\docs-repo -Project C:\tia2md\<YourProject>.ap19 -ProjectVersion 2026.10-r3 -NoCommit   # dry run
.\run_pipeline.ps1 -Repo C:\tia2md\docs-repo                     # attach to the open TIA session and commit
```

Add `-Sqlite` to also write `rag\tia2md.db` and `-Lean` for compact Markdown (same file names and doc_ids).

Notes on step 3:

- **Why revisions are compared by content.** Openness stamps a new `DocumentInfo/Created` time on every exported file. So the raw `source_sha256` changes on every export. `revision_id` is built from `source_content_sha256` instead, which is the XML without `DocumentInfo` (and `hardware.json` without `exported_utc`). Re-exporting an unchanged project therefore gives the **same** revision, and the pipeline skips the commit.
- **What `tia2md diff` reports.** It lists added, removed and changed docs, with content, version and network-count changes. Docs whose only change is the export timestamp are counted in a single summary line.
- **Pushing is deliberate.** Push or sync the repo elsewhere as a separate step that someone chooses to run.
- **What goes into Git.** Commit both `export/` (raw SimaticML, the evidence) and `rag/` (what your search or AI tool indexes). `export/` lets anyone check a cited doc against the TIA source.

## tia2md usage

```bash
python3 tia2md.py convert --in <export_root> --out <out_dir> \
    [--project NAME] [--project-version VER] [--cpu NAME] \
    [--asset-map asset_map.yaml] [--hardware hardware.json | --no-hardware] \
    [--catalog-depth N | --catalog-full] [--catalog-max-rows N] [--sqlite] [--lean]
python3 tia2md.py diff <old>/manifest.json <new>/manifest.json   # exit 1 if engineering content changed
python3 -m unittest discover -s tests                            # self-test (97 tests)
```

### Input layout (written by TiaExport)

```
<export_root>/
  export_info.json      project, project_path, project_version, project_last_modified,
                        tia_version, export_time, cpus{<CPU>: {model, device, ...}}
  hardware.json         optional: devices, items, IPs, PROFINET names, IO systems (tia-export.hardware/1)
  asset_map.yaml        optional, user-maintained (or pass --asset-map)
  <CPU>/Program blocks/**.xml     SW.Blocks.OB/FB/FC/GlobalDB/InstanceDB/ArrayDB
  <CPU>/technology_objects/**.xml SW.TechnologicalObjects.TechnologicalInstanceDB (and typo/alternate roots)
  <CPU>/PLC tags/**.xml           SW.Tags.PlcTagTable (tags + user constants)
  <CPU>/PLC data types/**.xml     SW.Types.PlcStruct (UDTs)
  <CPU>/External sources/**.scl   ignored by tia2md (kept for people and git diff)
```

- The first folder below the root is the CPU name. For a flat folder, pass `--cpu`.
- XML that isn't a block, technology object, tag table or UDT is skipped and listed in `manifest.json`.
- The project name and version come from `export_info.json`, or from `--project` / `--project-version`.
- The block version comes from `HeaderVersion`.
- The XML TIA version comes from `<Engineering version>`.
- The export timestamp comes from `DocumentInfo/Created`. If that is missing, the file's modification time is used, and `export_timestamp_source` says which one was used.

### Output

```
index.md
cpus/<CPU>/blocks/<Block>.md     one per block: interface + one section per network
cpus/<CPU>/technology_objects/<TO>.md  one per technology-object instance DB (members + type)
cpus/<CPU>/tags/<Table>.md       one per tag table, with read/write cross-references
cpus/<CPU>/types/<UDT>.md        one per PLC data type: members + "used by"
cpus/<CPU>/hw.md                 when hardware.json is present: CPU, interfaces/IPs/PROFINET names,
                                 modules, IO devices on its IO systems, other devices on its subnets
assets/<asset-id>.md             only when asset_map.yaml is present
tags_catalog.csv / .json         compact tag catalog (PLC tags + DB top-level members by default;
                                 use --catalog-full for every UDT/struct/array member)
manifest.json                    every doc, hashes, sources, export_info, revision_id, warnings
tia2md.db                        only with --sqlite: blocks, interface, tags, xrefs, meta tables
```

`--sqlite` (0.6.0) adds a SQLite database for tools and retrieval code: blocks and their interfaces, every global tag and DB member, and the read/write/call cross-reference graph, with a hash on every row. 0.7.0 (schema `tia2md.sqlite/2`): an FB's interface is stored once and its instance DBs link to it (`blocks.instance_of_id`); only instance members that differ from the FB (start values, extra members) get their own rows. Use the views `v_tags` and `v_interface` for the full per-instance picture (who-writes queries work as before). The xref graph also records box instructions (`target_kind='instruction'`, e.g. TON) and UDT usage (`access='uses_type'`). Schema, example queries and migration notes: [docs/SQLITE.md](docs/SQLITE.md).

### Lean Markdown (`--lean`, 0.7.0)

`--lean` writes smaller Markdown for AI retrieval. File names, folders, `md_path` and `doc_id` stay identical to a normal run, so links and the pipeline keep working. Each block page starts with a short summary (name, type, language, Input/Output/InOut/Static/Temp counts, called-by, calls, instances, a one-line purpose from the block comment). Repeated boilerplate and empty networks are left out; network logic (LAD/FBD/SCL/STL) is kept. Interface, tag and UDT tables longer than 50 rows are cut with a pointer to `tia2md.db` (`--sqlite`) or a full run. `manifest.json` records `markdown_mode` (`lean` or `full`), `lean_max_rows` and `markdown_chars`, and the console prints `tia2md: markdown lean: N chars in M .md files`. Lean and full runs have different `revision_id`s, so switching modes is committed as a change. On `samples/input` lean output is 50,512 chars against 80,383 for a full run (-37%; block pages -48%).

### Front matter (on every `.md`)

The front matter contains:

- `doc_id`, `doc_type` (`block` | `tag_table` | `udt` | `hardware` | `asset` | `index`), `title`
- `cpu`, `cpu_model`
- `tia_project`, `project_version`, `project_last_modified`, `project_export_time`, `tia_version`
- `block_name`, `block_number`, `block_type` (OB/FB/FC/DB/UDT), `block_language`, `block_version`, `tag_table`
- `export_timestamp`, `export_timestamp_source`
- `source_path` (relative to the export root)
- `source_sha256` (raw file) and `source_content_sha256` (without export metadata)
- `generator`, `knowledge_class`, `provenance_note`

Some doc types add more fields:

- **Blocks:** `memory_layout`, `network_ids`
- **UDTs:** `member_count`, `used_by`
- **`hw.md`:** `device`, `io_systems`, `subnets`, `io_devices`, `peer_devices`

**IDs:**

- `doc_id` is stable across re-exports: `<CPU>/block/<Name>`, `<CPU>/tagtable/<Name>`, `<CPU>/udt/<Name>`, `<CPU>/hw`, `asset/<id>`.
- A network ID is `<Block>#N<n>`, or fully qualified `<doc_id>#N<n>`. Each network section also has an HTML anchor, for example `fb-machine1-seq-n3`.
- Network numbers are positions, as in TIA: inserting a network shifts the numbers after it, and `diff` reports this.

### Chunk-friendly sections

Every `##` section can stand alone as a chunk:

- **Heading:** repeats the block or UDT name, its type and number, the CPU, and for networks the network number and title.
- **Network sections** contain the network ID, title and comment, the decoded logic (SCL as text, LAD/FBD as parts with the operands on each pin), and an operand table (R/W/RW, how it was classified, address, datatype, comment).
- **Citation:** each section ends with a `> Cite:` line containing the doc_id, the section or network ID, the source path, a short content hash, the block version and the export time.

A retrieval tool should save `revision_id` from `manifest.json` when it indexes, and show it with each Retrieved answer.

### Tag catalog (`tags_catalog.csv` / `.json`)

The catalog is a compact list of observable signals (PLC tags and DB members). It is not a full symbol dump.

Default (`--catalog-depth 1`, "compact"): one row per PLC tag (tag tables) and one row per DB top-level member. Structured/UDT members are not expanded. Each structured row records `member_count`. Arrays record `array_bounds` (for example `0..3`) and are not expanded one row per element.

- `--catalog-depth N`: include nested members down to depth N. `0` = PLC tags + one row per DB name only (`kind` = `db`).
- `--catalog-full`: restore the old fully expanded catalog (every struct/UDT/array member, including UDT expansion with `note: expanded from UDT ...` when the export left a member unexpanded).
- `--catalog-max-rows N`: safety cap (default 200000). Writing stops at N rows, a warning is logged, and `truncated` is set true in the catalog and the manifest.

Files keep the names `tags_catalog.csv` and `tags_catalog.json`. Both are stream-written so a large `--catalog-full` run does not build one giant in-memory string. Schema is `tia2md.tags_catalog/2`. JSON is still a single object with a `tags` array (not JSON Lines).

Each row has these columns:

- `tag_id`, `cpu`, `kind` (`global_tag` | `global_constant` | `db_member` | `db`), `name`, `container`
- `address`, `datatype`, `comment`, `start_value`
- `read_by_blocks`, `written_by_blocks`, `read_by_networks`, `written_by_networks`, `access_methods`
- `note`, `member_count`, `array_bounds`, `defined_in_doc`, `source_path`, `source_sha256`

List fields are `;`-separated in the CSV. In compact mode, readers/writers on a parent row include accesses to omitted child members.

`manifest.tag_count` is the number of rows written to the catalog files (same as `manifest.catalog_rows` and `tags_catalog.json` `count`). It is not the fully expanded member count. The manifest also records `catalog_mode` (`compact` or `full`), `catalog_depth` (integer, or `null` when `--catalog-full`), and `truncated`.

Block Markdown is unchanged: each DB still lists every interface member. Asset pages follow the written catalog, so compact mode lists fewer tags.

Read/write classification is static, from the export:

| Context | Classified as |
|---|---|
| LAD/FBD Coil, SCoil, RCoil, SR/RS operand | W (`coil`) |
| Box output pins (`out*`, `Q`, `ET`, `CV`, `ENO`, `RET_VAL`), e.g. MOVE `out1` | W (`box_output`) |
| Call parameter, Section=Output / InOut | W / RW (`call_output` / `call_inout`) |
| Edge-contact memory `bit`; timer/counter instance operand | RW |
| SCL `target := ...` / `param => target` | W (`assignment` / `call_output`) |
| Everything else (contacts, box inputs, SCL expressions, array indices) | R |

Limitations, which matter when the catalog seeds the read-only observation allowlist:

- **No absolute address for optimized DB members.** Their address is given symbolically.
- **Indirect access is not detected:** pointers, ANY, VARIANT, PEEK/POKE and computed DB numbers.
- **STL is decoded from the observed TIA Portal V19 Openness XML format. The source XML stays authoritative.** Shape: `StlStatement > [LineComment > Text] StlToken[Text] [Access Scope > Symbol > Component*]`; CALL = `StlToken CALL` + sibling `Access Scope="Call" > CallInfo > Parameter[Name,Section,Type] > Access`; `*Attribute` (Informative) elements are ignored. 0.4.2: TIA exports **internal token names**. The observed `StlToken Text` values produce no warning. Display names: `MUL_R` becomes `*R`, `GT_I` becomes `>I`, `A_BRACK`/`O_BRACK` become `A(`/`O(`, `BRACKET` becomes `)`, `NOP_0` becomes `NOP 0` and `ABS_R` becomes `ABS`. Each network note lists the internal-to-display mapping it used, and operand refs keep the internal name in `how`. `EMPTY_LINE` renders as a blank line; `COMMENT` renders as a `// text` line. 0.4.3: the jump operand form `Access Scope="Label" > Label[Name]` is **confirmed**. It renders as `JC M1` and is not a tag reference. 0.4.4: the label declaration `StlStatement > LabelDeclaration > Label[Name]` is **verified**. A direct `Label` child is accepted only as a tolerant fallback. Absolute addresses follow the observed format: `Access[Scope=GlobalVariable] > Symbol > Component* + Address[Area, Type, BlockNumber?, BitOffset (bits), Informative]`. They render as the symbol plus a bracketed address, e.g. `"Tank".Level [DB90.DBD18]` or `"Pump_Run" [M 0.6]`. An unmapped Area or Type renders as raw attributes and adds a warning. The address is not a separate ref; the catalog keeps the symbolic path. Still unconfirmed: constant operands, indirect access, the instance DB, and timer/counter ops. 0.7.0: S5 timer tokens `OnDelay`/`OffDelay` display as `SD`/`SF` (observed in that format); `Pulse`/`ExtendedPulse`/`RetentiveOnDelay` as `SP`/`SE`/`SS` are UNVERIFIED guesses. Timer/counter addresses render as `T n`/`C n` (BitOffset taken as the number, UNVERIFIED). The math family (`SIN COS TAN ASIN ACOS ATAN SQR SQRT EXP LN ABS`) is known; `<F>_R` variants map to `<F>` by analogy with `ABS_R` (UNVERIFIED). `OPEN_DB` displays as `OPN` (observed; `OPEN_DI` -> `OPN` is UNVERIFIED). Periphery byte/word/dword addresses render as `PIB/PIW/PID n` and `PQB/PQW/PQD n`; a periphery Bool renders as `I x.y:P` (UNVERIFIED). STL networks render as a ```` ```stl ```` block, one statement per line, with `LABEL: ` prefixes, `// comments`, and `CALL "FB", "Inst"` followed by `   Param := operand` lines. Refs: `=`, `S`, `R`, `T` -> W; `FP`/`FN` -> RW; everything else (`A`, `AN`, `O`, `L`, ...) -> R; CALL parameters by section (Input R, Output W, InOut RW). Unknown mnemonics are kept as-is with a warning; unknown elements become `/* undecoded: <names> */` plus a doc warning, and the network is never dropped. The summary line and `manifest.stl_networks` give how many STL networks were decoded and how many had warnings.
- **GRAPH networks are flagged, not decoded.**
- **Undefined symbols are reported, not added.** They go into `manifest.unresolved_references`.
- **"Written by" means the PLC program, never this tool.**

### hw.md (from hardware.json)

`hw.md` is generated automatically when `<export_root>/hardware.json` exists. You can also pass `--hardware` explicitly, or turn it off with `--no-hardware`. Each CPU's page shows:

- the CPU (order number, firmware)
- its own interfaces (IP, subnet mask, PROFINET name and whether it is auto-generated, subnet, IO system)
- its modules
- the IO devices on the CPU's IO systems, with their interfaces and modules
- other devices on the same subnets, such as HMIs

Devices that land on no CPU page are listed in `manifest.hardware_unassigned_devices`. These pages describe the **configured** hardware, not what is live on the network.

## asset_map.yaml (you fill this in)

tia2md never guesses which blocks or tags belong to an asset. **You maintain `asset_map.yaml`.** Copy `asset_map.sample.yaml`, either into the export root or into the Git repo root (where `run_pipeline.ps1` uses it). Each asset has:

- `name`, and optionally `id`, `line`, `description`, `notes`
- `cpus`: CPUs to search (leave empty for any CPU)
- `blocks`: block-name globs
- `tags`: tag globs; DB members are written as `DBName.Member`

Each asset produces `assets/<id>.md`, linking its blocks, networks (with anchors), other networks that touch its tags, and a tag table. If an asset matches nothing, a warning is logged. The YAML subset supported is: mappings, `- ` lists, `[flow]` lists, quoted and plain scalars, and comments.

## Easy menu

`tia_menu.py` is a numbered terminal menu for the same two tools. Python 3 standard library only; no packages and no network.

```bash
python tia_menu.py
```

1. Export TIA project (runs `TiaExport.exe`)
2. Convert export to Markdown (runs `tia2md.py`)
3. Export + Convert
4. Show last run status
5. Quit

Paths are typed or pasted (quotes are stripped). Enter reuses the last-used path. Settings go in `tia_menu_settings.json` next to the script; the last run log is `tia_menu_last_run.log`. Export starts when the project path looks like a copy (`copy`, `copies`, or `_r0`); otherwise the menu asks for a plain yes/no confirm. Non-empty output folders ask before overwrite. While a tool runs, one status line shows a text percentage bar (from `--progress` lines), elapsed time, and a spinner. Rebuild `TiaExport.exe` after pulling this change so the exporter understands `--progress` (see `RUNBOOK.md` section 2).

`python3 -m unittest discover -s tests` includes `tests/test_tia_menu.py`.

## GUI

`tia_gui.py` is a desktop window for the two command-line tools. It uses Python 3 and tkinter only, so it runs offline with no packages to install.

```bash
python tia_gui.py
```

The window starts `TiaExport.exe` and `python tia2md.py convert` as subprocesses, using the same Python that launched the window. It reads and writes local files. It does not connect to a PLC, and the exporter does not save the TIA project.

- **Export.** Choose `TiaExport.exe` (default `exporter\bin\Release\TiaExport.exe`, or `TiaExport.exe` in this folder when that file is the one present), the `.ap19` path, and an output folder. Every TiaExport option has a control, off or blank by default: checkboxes for `--compile`, `--hash-project`, `--no-sources`, `--include-system-blocks`, `--no-technology-objects`, `--no-hardware`, `--with-ui` and `--overwrite`, and fields for `--project-version`, `--max-compile-messages` (blank = exporter default 500) and `--api-dir`. Attach mode (`--attach`/`--pid`) is command-line only, because the GUI always opens a named `.ap19` copy.
- Export starts when the project path contains `copy`, `copies`, or `_r0` (any case), so a `Copies` folder counts. Otherwise tick **I confirm this is a copy**. That tick is cleared every time the window opens.
- A non-empty output folder asks before the tool starts. Continuing the export adds `--overwrite`. With the `--overwrite` box ticked it does not ask.
- Stdout and stderr stream into the log. **Cancel** kills the running program (on Windows, child processes it started as well). Exit code 1 is reported as finished with export errors. The status bar shows `SUMMARY ok=N skipped=N error=N warning=N` (from the process output, or from `export_log.txt`, which is where TiaExport writes that line).
- **Convert.** The export folder defaults to the last exporter output. Optional fields are `--project`, `--cpu`, and `--asset-map`. `--catalog-depth` is a spinbox (default 1). `--catalog-full`, `--catalog-max-rows`, `--sqlite` and `--lean` match the converter. The status bar shows `STL networks decoded: N, with warnings: M`.
- **Tooltips.** Hover over any checkbox, field or button for about half a second to see a plain-English explanation of what it does.
- **Open output folder** uses `os.startfile` on Windows, and `open` or `xdg-open` elsewhere.
- Last-used paths and options are stored in `tia_gui_settings.json` next to the script.

`python3 -m unittest discover tests` includes `tests/test_tia_gui.py`. Those tests build the command lines and apply the copy-name guard, check that every option has tooltip text, and convert `samples/input`. One test opens a hidden window to check that every checkbox, field and button has a tooltip; it is skipped when no display is available.

## Samples

- `samples/build_sample_inputs.py` writes `samples/input/`. These are **synthetic** exports in the layout TiaExport produces, for two invented CPUs, with a UDT, an unexpanded UDT member, an invented PID-style technology object (`PID_1`), `hardware.json` and `export_info.json`. They are not plant code.
- `samples/output/` is the result of `python3 tia2md.py convert --in samples/input --out samples/output`. A test keeps it current.
- `samples/diff_example.txt` is a re-export where only timestamps changed, plus one real block change.

## Validation status

TiaExport and tia2md have been tested against TIA Portal V19 Openness exports covering LAD, FBD, SCL, STL, DBs, UDTs, tag tables and hardware configuration. The files under `samples/` are synthetic.

- **tia2md:** 42 unit tests in `tests/test_tia2md.py` on synthetic Openness-shaped XML (STL cases follow the observed TIA Portal V19 Openness XML format, including a mixed LAD/SCL/STL block; catalog depth/array/row-cap tests; technology-object parse and typo-root tests). The full suite (`python3 -m unittest discover -s tests`) is 97 tests including SQLite, lean Markdown, the menu and GUI. Some STL operand forms (indirect access, constants, and a few guessed mnemonics) stay UNVERIFIED; the source XML stays authoritative. See the STL notes above.
- **TiaExport:** tested against TIA Portal V19 with Siemens.Engineering.dll. On Windows, the primary build is `.\exporter\build.ps1`. The manual command, from `exporter/`, is `dotnet build -c Release`. The Linux `compile-check/` stub is a syntax check only (output under `exporter/bin/stub/`). See `exporter/README.md`.
- **run_pipeline.ps1:** untested.

After an export, check `export_log.json`, `manifest.warnings`, `skipped_files`, `unresolved_references` and `hardware_unassigned_devices`.
