---
doc_id: "PLC_1/tagtable/Demo_IO"
doc_type: "tag_table"
title: "PLC tag table Demo_IO"
cpu: "PLC_1"
cpu_model: "6ES7 518-4AP00-0AB0"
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
tag_table: "Demo_IO"
export_timestamp: "2026-10-09T19:42:11.6000000Z"
export_timestamp_source: "xml:DocumentInfo/Created"
source_path: "PLC_1/PLC tags/Demo_IO.xml"
source_sha256: "a3b37aeab83d534039dacd529482b696c5444aafd835388d3a39154f16fc66b6"
source_content_sha256: "fa0a5a91fae630bda3e9f0cf87bdd81d0b0afa19f2973af1c98cb58b8cba5683"
generator: "tia2md 0.7.0"
knowledge_class: "Retrieved"
provenance_note: "Static offline TIA export; not live plant state."
tag_count: 5
---

# PLC tag table "Demo_IO" - CPU PLC_1

> Cite: doc_id `PLC_1/tagtable/Demo_IO`, source `PLC_1/PLC tags/Demo_IO.xml` content-sha256 `fa0a5a91fae6`, exported 2026-10-09T19:42:11.6000000Z

| Tag | Address | Datatype | Comment | Read in | Written in |
|---|---|---|---|---|---|
| Demo_Pump_Start_PB | %I30.0 | Bool | Demo pump start pushbutton | FC_Demo_Pump_Start#N1 | - |
| Demo_Pump_Stop_PB | %I30.1 | Bool | Demo pump stop pushbutton (NC) | FC_Demo_Pump_Start#N1 | - |
| Demo_Pump_Run | %Q30.0 | Bool | Demo pump run command | FC_Demo_Pump_Start#N1, FC_Demo_Pump_Start#N2, FC_Demo_Pump_Start#N3, FC_Demo_Pump_Start#N4 | FC_Demo_Pump_Start#N1 |
| Demo_Pump_Fault | %M30.0 | Bool | Demo pump fault flag | FC_Demo_Pump_Start#N1, FC_Demo_Pump_Start#N4 | FC_Demo_Pump_Start#N1 |
| Demo_Pump_Starts | %MW32 | Int | Demo pump start counter | FC_Demo_Pump_Start#N1 | FC_Demo_Pump_Start#N1 |
