---
doc_id: "PLC_2/block/Valve2_DB"
doc_type: "block"
title: "Valve2_DB DB302"
cpu: "PLC_2"
cpu_model: "6ES7 516-3AN02-0AB0"
tia_project: "SAMPLE_Project"
project_version: "2026.10-r3"
project_last_modified: "2026-10-09T18:55:02Z"
project_export_time: "2026-10-09T19:42:10Z"
tia_version: "V19"
block_name: "Valve2_DB"
block_number: 302
block_type: "DB"
block_language: "DB"
block_version: "1.0"
tag_table: null
export_timestamp: "2026-11-30T12:00:03.0000000Z"
export_timestamp_source: "xml:DocumentInfo/Created"
source_path: "PLC_2/Program blocks/Valves/Valve2_DB.xml"
source_sha256: "4ca512cf3bcb7e2ce43c60f9b352b1d7f48d06e7a745d395fd6e4ff6954e1a83"
source_content_sha256: "fad966c2786d62d740f74d2fb4b95a4d2ad15143baeae5feb572ec9e540e78a0"
generator: "tia2md 0.7.0"
knowledge_class: "Retrieved"
provenance_note: "Static offline TIA export; not live plant state."
db_kind: "InstanceDB"
instance_of: "FB_Demo_Valve"
memory_layout: "Optimized"
network_ids: []
---

# DB 302 "Valve2_DB" (DB) - CPU PLC_2

<a id="valve2-db"></a>

- **Block:** DB 302 `Valve2_DB`  
- **CPU:** PLC_2 (6ES7 516-3AN02-0AB0)  
- **Language:** DB; **Version:** 1.0; **Author:** SAMPLE; **Family:** Valves  
- **Instance of:** FB_Demo_Valve  
- **Memory layout:** Optimized  
- **TIA project:** SAMPLE_Project (project version 2026.10-r3, TIA V19)  
- **Title:** Demo valve 2 instance  

> Cite: doc_id `PLC_2/block/Valve2_DB`, source `PLC_2/Program blocks/Valves/Valve2_DB.xml` content-sha256 `fad966c2786d`, block version 1.0, exported 2026-11-30T12:00:03.0000000Z

**Block comment:** SAMPLE instance DB of FB_Demo_Valve.

## DB 302 "Valve2_DB" @ CPU PLC_2 - Interface

<a id="valve2-db-interface"></a>

| Section | Member | Datatype | Start value | Comment | Read in | Written in |
|---|---|---|---|---|---|---|
| Input | Open_Cmd | Bool |  | Open command | - | - |
| Input | Close_Cmd | Bool |  | Close command | - | - |
| Output | Is_Open | Bool |  | Valve is open | - | - |
| Output | Fault | Bool |  | Travel fault | - | - |
| Static | Travel_Timer | TON_TIME |  | Travel time monitor | - | - |
| Static | Travel_Timer.IN | Bool |  |  | - | - |
| Static | Travel_Timer.PT | Time | T#5S |  | - | - |
| Static | Travel_Timer.Q | Bool |  |  | FC_Demo_Valves#N4 | - |
| Static | Travel_Timer.ET | Time |  |  | - | - |
| Static | Travel_ms | DInt | 5000 | Allowed travel time, ms | - | - |

> Cite: doc_id `PLC_2/block/Valve2_DB`, section `interface`, source `PLC_2/Program blocks/Valves/Valve2_DB.xml` content-sha256 `fad966c2786d`, block version 1.0, exported 2026-11-30T12:00:03.0000000Z
