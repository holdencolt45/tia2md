---
doc_id: "PLC_1/block/DB_Machine1"
doc_type: "block"
title: "DB_Machine1 DB212"
cpu: "PLC_1"
cpu_model: "6ES7 518-4AP00-0AB0"
tia_project: "SAMPLE_Project"
project_version: "2026.10-r3"
project_last_modified: "2026-10-09T18:55:02Z"
project_export_time: "2026-10-09T19:42:10Z"
tia_version: "V19"
block_name: "DB_Machine1"
block_number: 212
block_type: "DB"
block_language: "DB"
block_version: "1.2"
tag_table: null
export_timestamp: "2026-10-09T19:42:12.0010000Z"
export_timestamp_source: "xml:DocumentInfo/Created"
source_path: "PLC_1/Program blocks/Machine1/DB_Machine1.xml"
source_sha256: "5a3e183ed3b268edc84afec2678cdae317c933039e01ca11def6b09c6beb6c21"
source_content_sha256: "15eece9b19a4e0f5e0ca0c377089295fa042cf42b0e9199ebd990755cc1cd753"
generator: "tia2md 0.7.0"
knowledge_class: "Retrieved"
provenance_note: "Static offline TIA export; not live plant state."
db_kind: "GlobalDB"
memory_layout: "Optimized"
network_ids: []
---

# DB 212 "DB_Machine1" (DB) - CPU PLC_1

<a id="db-machine1"></a>

- **Block:** DB 212 `DB_Machine1`  
- **CPU:** PLC_1 (6ES7 518-4AP00-0AB0)  
- **Language:** DB; **Version:** 1.2; **Author:** SAMPLE; **Family:** Machine1  
- **Memory layout:** Optimized  
- **TIA project:** SAMPLE_Project (project version 2026.10-r3, TIA V19)  
- **Title:** Machine 1 sequence data  

> Cite: doc_id `PLC_1/block/DB_Machine1`, source `PLC_1/Program blocks/Machine1/DB_Machine1.xml` content-sha256 `15eece9b19a4`, block version 1.2, exported 2026-10-09T19:42:12.0010000Z

**Block comment:** SAMPLE data block for machine 1 sequence.

## DB 212 "DB_Machine1" @ CPU PLC_1 - Interface

<a id="db-machine1-interface"></a>

| Section | Member | Datatype | Start value | Comment | Read in | Written in |
|---|---|---|---|---|---|---|
| Static | Seq_Step | Int | 0 | Sequence step: 0 idle, 10 cutting, 20 return to home | FC_Machine1_Step#N1, FC_Machine1_Step#N2 | FC_Machine1_Step#N1, FC_Machine1_Step#N2 |
| Static | Seq_Ready | Bool |  | Machine 1 permissives OK | FB_Machine1_Seq#N2, FC_Machine1_Step#N1 | FB_Machine1_Seq#N1 |
| Static | Seq_Fault | Bool |  | Sequence fault latched | FB_Machine1_Seq#N1, FB_Machine1_Seq#N3 | FC_Machine1_Step#N1, FC_Machine1_Step#N2 |
| Static | Fault_Code | Word | 16#0 | 101 = home timeout, 102 = drive not ready during cut | - | FB_Machine1_Seq#N3, FC_Machine1_Step#N1, FC_Machine1_Step#N2 |
| Static | Last_Step | Int |  | Step reported by FC_Machine1_Step | - | FB_Machine1_Seq#N4 |
| Static | Step_Time_ms | DInt |  | Time in current step, ms | FC_Machine1_Step#N2 | - |
| Static | Cut_Count | DInt |  | Cuts since reset | FC_Machine1_Step#N1 | FC_Machine1_Step#N1 |
| Static | Timeouts | "UDT_Machine1Timeouts" |  | Sequence timeouts | - | - |
| Static | Timeouts.Home_Timeout_ms | DInt | 5000 | Max time to return home | FC_Machine1_Step#N2 | - |
| Static | Timeouts.Cut_Timeout_ms | DInt | 2000 | Max time for cut stroke | - | - |

> Cite: doc_id `PLC_1/block/DB_Machine1`, section `interface`, source `PLC_1/Program blocks/Machine1/DB_Machine1.xml` content-sha256 `15eece9b19a4`, block version 1.2, exported 2026-10-09T19:42:12.0010000Z
