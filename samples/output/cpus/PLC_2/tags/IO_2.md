---
doc_id: "PLC_2/tagtable/IO_2"
doc_type: "tag_table"
title: "PLC tag table IO_2"
cpu: "PLC_2"
cpu_model: "6ES7 516-3AN02-0AB0"
tia_project: "SAMPLE_Project"
project_version: "2026.10-r3"
project_last_modified: "2026-10-09T18:55:02Z"
project_export_time: "2026-10-09T19:42:10Z"
tia_version: "V19"
block_name: null
block_number: null
block_type: null
block_language: null
block_version: null
tag_table: "IO_2"
export_timestamp: "2026-10-09T20:05:40.0000000Z"
export_timestamp_source: "xml:DocumentInfo/Created"
source_path: "PLC_2/PLC tags/IO_2.xml"
source_sha256: "49d3f36e8742e5d15f564dc6e597509a3c743ee73472236858f1c064ba181c60"
source_content_sha256: "c9fce7806063333715f6ebe42ba3f87fe91696198e057066603ff462ad57b3a5"
generator: "tia2md 0.7.0"
knowledge_class: "Retrieved"
provenance_note: "Static offline TIA export; not live plant state."
tag_count: 2
---

# PLC tag table "IO_2" - CPU PLC_2

> Cite: doc_id `PLC_2/tagtable/IO_2`, source `PLC_2/PLC tags/IO_2.xml` content-sha256 `c9fce7806063`, exported 2026-10-09T20:05:40.0000000Z

| Tag | Address | Datatype | Comment | Read in | Written in |
|---|---|---|---|---|---|
| Machine2_Ready | %I4.0 | Bool | Machine 2 drive ready | FC_Machine2_Perm#N1 | - |
| Machine2_Perm_Out | %Q8.0 | Bool | Machine 2 run permissive output | - | FC_Machine2_Perm#N1 |
