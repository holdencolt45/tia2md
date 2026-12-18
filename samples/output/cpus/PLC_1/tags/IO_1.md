---
doc_id: "PLC_1/tagtable/IO_1"
doc_type: "tag_table"
title: "PLC tag table IO_1"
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
tag_table: "IO_1"
export_timestamp: "2026-10-09T19:42:11.5120000Z"
export_timestamp_source: "xml:DocumentInfo/Created"
source_path: "PLC_1/PLC tags/IO_1.xml"
source_sha256: "ee13d97ded855b003fe534f0743736f4145990373a959588edcaff0114872717"
source_content_sha256: "f718d038e2127a69355984b0797888882a9d76d6d463315e44ff6f5de2419fb2"
generator: "tia2md 0.7.0"
knowledge_class: "Retrieved"
provenance_note: "Static offline TIA export; not live plant state."
tag_count: 9
---

# PLC tag table "IO_1" - CPU PLC_1

> Cite: doc_id `PLC_1/tagtable/IO_1`, source `PLC_1/PLC tags/IO_1.xml` content-sha256 `f718d038e212`, exported 2026-10-09T19:42:11.5120000Z

| Tag | Address | Datatype | Comment | Read in | Written in |
|---|---|---|---|---|---|
| Machine1_Home_Prox | %I10.0 | Bool | Machine 1 tool at home position (prox, 1 = home) | FB_Machine1_Seq#N1, FC_Machine1_Step#N1 | - |
| Machine1_Drive_Ready | %I10.1 | Bool | Machine 1 drive ready / no drive fault | FB_Machine1_Seq#N1, FC_Machine1_Step#N2 | - |
| Machine1_Cut_Request | %I10.2 | Bool | Cut request from flying-cut length logic | FC_Machine1_Step#N1 | - |
| Machine1_Fault_Reset_PB | %I10.3 | Bool | Operator desk fault reset pushbutton | FB_Machine1_Seq#N4 | - |
| EStop_Chain_OK | %I0.0 | Bool | Exit section E-stop chain healthy (monitor only) | FB_Machine1_Seq#N2 | - |
| Machine1_Drive_Enable | %Q20.0 | Bool | Enable command to machine 1 drive | - | FB_Machine1_Seq#N2 |
| Machine1_Cut_Cmd | %Q20.1 | Bool | Cut command to machine 1 drive | - | FC_Machine1_Step#N1 |
| Machine1_Fault_Lamp | %Q20.2 | Bool | Machine 1 fault lamp at operator desk | - | FB_Machine1_Seq#N3 |
| Strip_Speed_mpm | %IW100 | Int | Exit strip speed, m/min | - | - |
