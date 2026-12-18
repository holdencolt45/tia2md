---
doc_id: "PLC_2/tagtable/Demo_S5"
doc_type: "tag_table"
title: "PLC tag table Demo_S5"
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
tag_table: "Demo_S5"
export_timestamp: "2026-11-30T12:00:00.0000000Z"
export_timestamp_source: "xml:DocumentInfo/Created"
source_path: "PLC_2/PLC tags/Demo_S5.xml"
source_sha256: "89cda8dba547340d644822817432994362daa141ab6eb1b64b5640607aa43c21"
source_content_sha256: "42249fe8bde05fbcf7d90064f8cde946cae366adf9811ce0d0cf2191760bb5e3"
generator: "tia2md 0.7.0"
knowledge_class: "Retrieved"
provenance_note: "Static offline TIA export; not live plant state."
tag_count: 13
---

# PLC tag table "Demo_S5" - CPU PLC_2

> Cite: doc_id `PLC_2/tagtable/Demo_S5`, source `PLC_2/PLC tags/Demo_S5.xml` content-sha256 `42249fe8bde0`, exported 2026-11-30T12:00:00.0000000Z

| Tag | Address | Datatype | Comment | Read in | Written in |
|---|---|---|---|---|---|
| Demo_T_Travel | %T326 | Timer | Demo S5 travel timer | FC_Demo_Valves#N5 | FC_Demo_Valves#N5 |
| Demo_T_Off | %T1001 | Timer | Demo S5 off-delay timer | - | - |
| Demo_C_Parts | %C12 | Counter | Demo S5 parts counter | FC_Demo_Valves#N5 | - |
| Demo_Valve1_Open_PB | %I5.0 | Bool | Demo valve 1 open pushbutton | FC_Demo_Valves#N1, FC_Demo_Valves#N5 | - |
| Demo_Valve2_Open_PB | %I5.1 | Bool | Demo valve 2 open pushbutton | FC_Demo_Valves#N2 | - |
| Demo_Valve_Close_All | %I5.2 | Bool | Demo close-all pushbutton | FC_Demo_Valves#N3, FC_Demo_Valves#N5 | - |
| Demo_Valve1_Open_Lamp | %Q9.0 | Bool | Demo valve 1 open lamp | - | FC_Demo_Valves#N1 |
| Demo_Valve2_Open_Lamp | %Q9.1 | Bool | Demo valve 2 open lamp | - | FC_Demo_Valves#N2 |
| Demo_Valve2_Travel_Done | %M40.0 | Bool | Demo valve 2 travel done | - | FC_Demo_Valves#N4, FC_Demo_Valves#N5 |
| Demo_Flow_Raw | %IW920:P | Word | Demo flow raw value (periphery) | FC_Demo_Valves#N5 | - |
| Demo_Flow_Out | %QW920:P | Word | Demo flow output (periphery) | - | FC_Demo_Valves#N5 |
| Demo_Angle | %MD44 | Real | Demo angle, rad | FC_Demo_Valves#N5 | - |
| Demo_Result | %MD48 | Real | Demo math result | - | FC_Demo_Valves#N5 |
