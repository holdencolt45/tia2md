---
doc_id: "PLC_2/block/Valve1_DB"
doc_type: "block"
title: "Valve1_DB DB301"
cpu: "PLC_2"
cpu_model: "6ES7 516-3AN02-0AB0"
tia_project: "SAMPLE_Project"
project_version: "2026.10-r3"
project_last_modified: "2026-10-09T18:55:02Z"
project_export_time: "2026-10-09T19:42:10Z"
tia_version: "V19"
block_name: "Valve1_DB"
block_number: 301
block_type: "DB"
block_language: "DB"
block_version: "1.0"
tag_table: null
export_timestamp: "2026-11-30T12:00:02.0000000Z"
export_timestamp_source: "xml:DocumentInfo/Created"
source_path: "PLC_2/Program blocks/Valves/Valve1_DB.xml"
source_sha256: "053c52a251f8ae950cd7b13929ef5e4cb668ed35303c56fceda67ec698623123"
source_content_sha256: "2bf1d8a38ede3d1f2af7246179ab05086676c071b2f1cab4c5164a92408121bf"
generator: "tia2md 0.7.0"
knowledge_class: "Retrieved"
provenance_note: "Static offline TIA export; not live plant state."
db_kind: "InstanceDB"
instance_of: "FB_Demo_Valve"
memory_layout: "Optimized"
network_ids: []
---

# DB 301 "Valve1_DB" (DB) - CPU PLC_2

<a id="valve1-db"></a>

- **Block:** DB 301 `Valve1_DB`  
- **CPU:** PLC_2 (6ES7 516-3AN02-0AB0)  
- **Language:** DB; **Version:** 1.0; **Author:** SAMPLE; **Family:** Valves  
- **Instance of:** FB_Demo_Valve  
- **Memory layout:** Optimized  
- **TIA project:** SAMPLE_Project (project version 2026.10-r3, TIA V19)  
- **Title:** Demo valve 1 instance  

> Cite: doc_id `PLC_2/block/Valve1_DB`, source `PLC_2/Program blocks/Valves/Valve1_DB.xml` content-sha256 `2bf1d8a38ede`, block version 1.0, exported 2026-11-30T12:00:02.0000000Z

**Block comment:** SAMPLE instance DB of FB_Demo_Valve.

## DB 301 "Valve1_DB" @ CPU PLC_2 - Interface

<a id="valve1-db-interface"></a>

| Section | Member | Datatype | Start value | Comment | Read in | Written in |
|---|---|---|---|---|---|---|
| Input | Open_Cmd | Bool |  | Open command | - | - |
| Input | Close_Cmd | Bool |  | Close command | - | FC_Demo_Valves#N3 |
| Output | Is_Open | Bool |  | Valve is open | - | - |
| Output | Fault | Bool |  | Travel fault | - | - |
| Static | Travel_Timer | TON_TIME |  | Travel time monitor | - | - |
| Static | Travel_Timer.IN | Bool |  |  | - | - |
| Static | Travel_Timer.PT | Time | T#3S |  | - | - |
| Static | Travel_Timer.Q | Bool |  |  | - | - |
| Static | Travel_Timer.ET | Time |  |  | - | - |
| Static | Travel_ms | DInt | 3000 | Allowed travel time, ms | - | - |

> Cite: doc_id `PLC_2/block/Valve1_DB`, section `interface`, source `PLC_2/Program blocks/Valves/Valve1_DB.xml` content-sha256 `2bf1d8a38ede`, block version 1.0, exported 2026-11-30T12:00:02.0000000Z
