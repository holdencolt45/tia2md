# Changelog

## 0.7.0

- `--lean`: compact Markdown. Summary header per block, no repeated boilerplate or empty networks, tables capped at 50 rows. File names and `doc_id`s are unchanged. The manifest records the mode and `markdown_chars`, and the console prints a "markdown lean|full: N chars" line. `run_pipeline.ps1` gained `-Lean`, `-Sqlite` and the exporter switches.
- STL: decoder fixes so Statement List networks in the observed TIA Portal V19 Openness XML format decode without warnings (CALL with sibling call info, labels, jump operands, absolute addresses, more mnemonics).
- SQLite (`--sqlite`, schema 2, slimmer): each FB interface is stored once and instance DBs link to it. Views `v_tags` and `v_interface` rebuild the full per-instance rows. About half the size of schema 1 on a large project. See `docs/SQLITE.md`.
- More cross references: instructions that appear as boxes are recorded as calls, and `uses_type` records UDT usage.
- GUI: hover tooltips on every option, field and button; `--lean` checkbox.
- 97 tests (adds `tests/test_lean.py`, `tests/test_sqlite.py`).

## 0.6.0

- `--sqlite`: optional `tia2md.db` with blocks, interfaces, tags and cross references (reads, writes, calls) for tools and AI retrieval.
- TiaExport 0.3.0: exports technology objects (PID and similar); the converter parses their SimaticML.
- Converter: STL `Assign`/`Rise`/`Fall` mapping, `CALL` instruction decoding, structured address formatting, bare DB-name reference resolution, and clearer labels for unresolved cross references.
- Faster compact tag catalog selection on large projects.
- `tia_menu.py` shows live progress; `--progress` added to `tia2md` and `TiaExport`.
- GUI: every TiaExport option has a control on the Export tab.
- Sample names are generic (PLC_1, PLC_2, Machine 1, Machine 2).

## 0.5.1 and earlier

- Initial exporter (TiaExport), converter, GUI and terminal menu, tag catalog, manifest with content-based `revision_id`, and `tia2md diff`.
