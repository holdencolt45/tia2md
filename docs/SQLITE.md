# tia2md SQLite export (`--sqlite`)

`python3 tia2md.py convert --in <export_root> --out <out_dir> --sqlite` writes
`<out_dir>/tia2md.db` next to the Markdown. It holds the same facts as the
Markdown and the tag catalog, in tables that tools and retrieval code can query
directly: blocks, block interfaces, tags, and the read/write/call
cross-reference graph.

- Python standard library only (`sqlite3`); no network access.
- Off by default. The Markdown, `tags_catalog.*` and the `revision_id` are the
  same with or without `--sqlite`.
- The file is rebuilt from scratch on every run: it is written to
  `tia2md.db.tmp` in one transaction and then replaces any existing
  `tia2md.db`. Close readers first on Windows, or the replace fails (exit 2).
- Rows are inserted in a fixed order and every row carries `row_hash`, so the
  table contents are identical for identical input. Only `meta.created_utc`
  changes between runs; set `SOURCE_DATE_EPOCH` to pin it.
- `tags` always uses the full in-memory catalog (every PLC tag, constant, DB
  and DB member, including UDT expansion). `--catalog-depth` only limits the
  CSV/JSON catalog files.
- `manifest.json` gets a `sqlite` entry (`path`, `schema`, `content_sha256`,
  row counts) when the file is written.

Schema id `tia2md.sqlite/2` (`PRAGMA user_version` = 2) since tia2md 0.7.0.
Schema 1 was tia2md 0.6.0; see "Migrating from schema 1" below.

## Slim storage (schema 2)

Large projects are dominated by instance DBs: every instance of an FB repeats
the FB's members. Schema 2 stores each FB interface once:

- An instance DB whose FB is in the same export gets `blocks.instance_of_id`
  (the FB's `block_id`), when its member list covers every FB member.
- For such an instance DB, `interface` and `tags` keep only the members that
  differ from the FB (other start value, data type or comment, or members the
  FB export does not list, such as expanded multi-instance timer members).
- The views `v_tags` and `v_interface` add the members taken from the FB, so
  they return the same rows as a schema-1 file. Use the views for lookups;
  use the tables when you want what is physically stored.
- Instance DBs of FBs that are not in the export (library or system FBs) are
  stored in full, as before.

In the views, `origin` is `own` for stored rows and `fb` for rows derived from
the FB. A derived row's `row_hash` is `<FB interface row_hash>:<instance DB
blocks.row_hash>`, so it changes when either side changes. Derived interface
rows carry the FB's `position`, so order within an instance DB is not the
export order.

## Tables

### meta

Key/value pairs: `schema`, `schema_version`, `generator`, `generator_version`,
`revision_id` (same as the manifest), `tia_project`, `project_version`,
`project_last_modified`, `project_export_time`, `cpus` (JSON list),
`cpu_models` (JSON object), `export_info` (JSON, as in the manifest),
`tags_source`, `xrefs_note`, `content_sha256` (hash over every row hash, stable
for identical content) and `created_utc`.

### blocks

One row per OB/FB/FC/DB (including technology-object DBs) and per PLC data
type (UDT).

| Column | Meaning |
|---|---|
| block_id | Primary key, same as the Markdown `doc_id`, e.g. `PLC_1/block/FB_Machine1_Seq` |
| plc | CPU / PLC software name |
| name | Block name |
| type | `OB`, `FB`, `FC`, `DB` or `UDT` |
| db_kind | `GlobalDB`, `InstanceDB`, `TechnologicalInstanceDB`, ... (DBs only) |
| number | Block number |
| language | `LAD`, `FBD`, `SCL`, `STL`, `DB`, ... |
| version | Block header version |
| title, comment | Block title and comment |
| instance_of | FB (or TO type) an instance DB belongs to |
| memory_layout | `Optimized` or `Standard` |
| interface_summary | Top-level members by section, e.g. `Input: Start (Bool); Output: Run (Bool)` |
| member_count | Rows in `interface` for this block |
| network_count | Number of networks |
| folder | Project folder of the block, e.g. `Program blocks/Machine1` |
| source_path | Export XML path relative to the export root |
| md_path | Markdown file relative to the output folder |
| content_sha256 | sha256 of the source XML without `DocumentInfo` (same as front matter `source_content_sha256`) |
| instance_of_id | Schema 2: FB `block_id` for a slim instance DB (see above), else NULL |
| row_hash | sha256 over the row's other columns |

### interface

One row per interface member (nested struct/UDT members flattened as `A.B`),
in export order. Slim instance DBs keep only their differing members here; use
`v_interface` for the full list.

| Column | Meaning |
|---|---|
| block_id, plc, block_name | Owning block (`blocks.block_id`) |
| position | 1-based order within the block (primary key with block_id) |
| section | `Input`, `Output`, `InOut`, `Static`, `Temp`, `Constant`, `Return`, ... |
| name, datatype, start_value, comment | Member details |
| row_hash | sha256 over the row's other columns |

### tags

One row per global symbol: PLC tags, user constants, DBs and DB members.
Slim instance DBs keep only their differing members here; `v_tags` has every
symbol (same columns plus `origin`).

| Column | Meaning |
|---|---|
| tag_id | Primary key `<plc>:<name>`, same as the tag catalog |
| plc, name | Symbol, e.g. `Start_PB` or `DB_Machine1.Seq_Step` |
| kind | `global_tag`, `global_constant`, `db`, `db_member` |
| datatype, address, comment, start_value | Symbol details (optimized DB members have a symbolic address) |
| tag_table | Tag table (PLC tags and constants only) |
| db_name | Owning DB (`db` / `db_member` only) |
| defined_in | `blocks.block_id` of the DB, or the tag table doc id |
| source_path | Export XML path |
| note | e.g. `expanded from UDT ...` |
| row_hash | sha256 over the row's other columns |

### xrefs

One row per distinct (source network, target, access, how). An operand that is
both read and written gives two rows. `uses_type` rows have no network.

| Column | Meaning |
|---|---|
| xref_id | Row number in the fixed sort order (not stable across exports; use row_hash) |
| plc | CPU |
| source_block, source_block_id | Block that contains the access |
| network, location | Network number and id, e.g. `3` and `FB_Machine1_Seq#N3`; for `uses_type` the network is NULL and location is `<block>.<member>` |
| target | Global symbol path as written in the logic, the called block, the instruction, or the UDT name |
| target_kind | `tag`, `block` (user block call), `instruction` (box or system instruction, schema 2) or `type` (UDT, schema 2) |
| access | `read`, `write`, `call` or `uses_type` (schema 2) |
| how | How it was classified: `coil:Coil`, `contact:Contact`, `assignment`, `stl:T`, `call:FB`, `box:TON`, `member:Static`, ... |
| instance | Instance of an FB call or of a box with an instance (`#Timer` for a multi-instance) |
| resolved | 1 when the target exists in this export (always 0 for instructions: library instructions are not exported) |
| resolved_id | `v_tags.tag_id` (tags), `blocks.block_id` (calls and UDTs) when resolved |
| row_hash | sha256 over the row's other columns (not xref_id) |

Read/write classification is the same static classification as the tag
catalog (see the README). Calls to blocks come from `CallInfo` elements in
LAD/FBD, SCL and STL networks. Instruction calls (schema 2) come from LAD/FBD
box parts (TON, TOF, TP, CTU, MOVE, comparators, ...; contacts and coils are
not instructions) and from `Instruction` elements in SCL/STL. Their operands are
still read/write rows (`box_input:` / `box_output:`). S5 timer starts in STL
(SD, SE, SP, SS, SF) are writes of the timer operand. `uses_type` rows come
from interface members typed by a UDT (block, DB or UDT uses UDT X). Local
(`#`) operands are not included.

## Indexes

`blocks(name, plc)`, `blocks(type)`, `interface(plc, block_name)`,
`interface(name)`, `tags(name, plc)`, `tags(tag_table)`, `tags(db_name)`,
`xrefs(target, plc)`, `xrefs(resolved_id)`, `xrefs(source_block, plc)`,
`xrefs(access)`, `interface(block_id, name)`, `blocks(instance_of_id)`.

## Example queries

Who writes a tag (resolved through the catalog, including member paths):

```sql
SELECT x.plc, x.location, x.how
FROM xrefs x JOIN v_tags t ON t.tag_id = x.resolved_id
WHERE t.name = 'DB_Machine1.Seq_Step' AND x.access = 'write'
ORDER BY x.location;
```

The same query works for an instance DB member such as `Valve1_DB.Close_Cmd`,
because `v_tags` includes the members served by the FB.

Who calls a block:

```sql
SELECT plc, source_block, location, instance
FROM xrefs
WHERE access = 'call' AND target = 'FC_Machine1_Step';
```

Which blocks use a timer instruction, and which blocks use a UDT:

```sql
SELECT plc, source_block, location, instance FROM xrefs
WHERE target_kind = 'instruction' AND target IN ('TON', 'TOF', 'TP');

SELECT plc, source_block, location FROM xrefs
WHERE access = 'uses_type' AND target = 'UDT_Machine1Timeouts';
```

Interface of a block:

```sql
SELECT i.section, i.name, i.datatype, i.start_value, i.comment
FROM v_interface i JOIN blocks b ON b.block_id = i.block_id
WHERE b.name = 'FC_Machine1_Step' AND b.plc = 'PLC_1'
ORDER BY i.position;
```

Everything one block touches, and references that did not resolve:

```sql
SELECT access, target, resolved, location FROM xrefs
WHERE source_block = 'FB_Machine1_Seq' ORDER BY network, access, target;

SELECT plc, target, COUNT(*) AS uses FROM xrefs
WHERE resolved = 0 GROUP BY plc, target ORDER BY uses DESC;
```

Incremental reindexing: compare `row_hash` (or `blocks.content_sha256`) with
the previous run and re-embed only the blocks whose rows changed.

## Migrating from schema 1

1. Check `PRAGMA user_version` (or `meta.schema`): 1 = tia2md 0.6.0, 2 = 0.7.0+.
2. Replace `tags` with `v_tags` and `interface` with `v_interface` in lookups
   and joins (who writes, interface lookup, identifier checks). Same columns,
   plus `origin`. Querying the tables directly misses instance members that
   are served by the FB.
3. `blocks` has a new column `instance_of_id`. Code that inserts or reads
   `blocks` by position must account for it; read by column name.
4. `xrefs` has new rows: `target_kind` `instruction` (access `call`) and
   `type` (access `uses_type`, network NULL). Filter on `target_kind = 'block'`
   where only block calls were expected, and on `target_kind = 'tag'` for
   operand reads/writes.
5. Row hashes of stored rows are computed the same way. Derived view rows use
   the composite `row_hash` described above. Plan one full reindex after the
   upgrade (the generator version and every hash change in 0.7.0 anyway).
