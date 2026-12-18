---
doc_id: "PLC_1/block/PID_1"
doc_type: "block"
title: "Technology object PID_1"
cpu: "PLC_1"
cpu_model: "6ES7 518-4AP00-0AB0"
tia_project: "SAMPLE_Project"
project_version: "2026.10-r3"
project_last_modified: "2026-10-09T18:55:02Z"
project_export_time: "2026-10-09T19:42:10Z"
tia_version: "V19"
block_name: "PID_1"
block_number: 4250
block_type: "DB"
block_language: "DB"
block_version: "3.1"
tag_table: null
export_timestamp: "2026-11-24T00:00:00Z"
export_timestamp_source: "xml:DocumentInfo/Created"
source_path: "PLC_1/technology_objects/PID_1.xml"
source_sha256: "0603cabb8a97297bf6e582c368b96737dd20ebac91d6e2c649535129736eaa13"
source_content_sha256: "cd5cb0dc42a25da92e90a3effd7e79d519423ef06ad47433b24cd5ebb1089cab"
generator: "tia2md 0.7.0"
knowledge_class: "Retrieved"
provenance_note: "Static offline TIA export; not live plant state."
db_kind: "TechnologicalInstanceDB"
instance_of: "PID_Compact"
to_type: "PID_Compact"
to_version: "3.1"
memory_layout: "Optimized"
network_ids: []
---

# Technology object 4250 "PID_1" (PID_Compact) - CPU PLC_1

<a id="pid-1"></a>

- **Block:** DB 4250 `PID_1`  
- **CPU:** PLC_1 (6ES7 518-4AP00-0AB0)  
- **Language:** DB; **Version:** 3.1; **Author:** n/a; **Family:** PID_Compact  
- **Instance of:** PID_Compact  
- **Technology object type:** PID_Compact  
- **Technology object version:** 3.1  
- **Memory layout:** Optimized  
- **TIA project:** SAMPLE_Project (project version 2026.10-r3, TIA V19)  
- **Title:** Demo PID technology object  

> Cite: doc_id `PLC_1/block/PID_1`, source `PLC_1/technology_objects/PID_1.xml` content-sha256 `cd5cb0dc42a2`, block version 3.1, exported 2026-11-24T00:00:00Z

**Block comment:** SAMPLE: invented PID_Compact-style technology object for converter tests; not plant code.

## DB 4250 "PID_1" @ CPU PLC_1 - Interface

<a id="pid-1-interface"></a>

| Section | Member | Datatype | Start value | Comment | Read in | Written in |
|---|---|---|---|---|---|---|
| Static | Setpoint | Real | 0.0 | PID setpoint (SAMPLE) | - | FC_Demo_PID#N1 |
| Static | Input | Real |  | process value (SAMPLE) | - | - |
| Static | Output | Real |  | manipulated value (SAMPLE) | - | - |
| Static | Disturbance | Real |  | disturbance input (SAMPLE) | - | - |

> Cite: doc_id `PLC_1/block/PID_1`, section `interface`, source `PLC_1/technology_objects/PID_1.xml` content-sha256 `cd5cb0dc42a2`, block version 3.1, exported 2026-11-24T00:00:00Z
