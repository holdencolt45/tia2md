---
doc_id: "PLC_1/block/FB_Machine1_Seq"
doc_type: "block"
title: "FB_Machine1_Seq FB210"
cpu: "PLC_1"
cpu_model: "6ES7 518-4AP00-0AB0"
tia_project: "SAMPLE_Project"
project_version: "2026.10-r3"
project_last_modified: "2026-10-09T18:55:02Z"
project_export_time: "2026-10-09T19:42:10Z"
tia_version: "V19"
block_name: "FB_Machine1_Seq"
block_number: 210
block_type: "FB"
block_language: "LAD"
block_version: "1.3"
tag_table: null
export_timestamp: "2026-10-09T19:42:12.4410000Z"
export_timestamp_source: "xml:DocumentInfo/Created"
source_path: "PLC_1/Program blocks/Machine1/FB_Machine1_Seq.xml"
source_sha256: "07fad0a24d943325f80c57e1427d82d2dfb89404733a63b5f2f3946e10b7c808"
source_content_sha256: "ae34915700c853dc3e7cfd8f12b8bf8566516f31f94902bd7be1b8300a3c96b7"
generator: "tia2md 0.7.0"
knowledge_class: "Retrieved"
provenance_note: "Static offline TIA export; not live plant state."
memory_layout: "Optimized"
network_ids:
  - "FB_Machine1_Seq#N1"
  - "FB_Machine1_Seq#N2"
  - "FB_Machine1_Seq#N3"
  - "FB_Machine1_Seq#N4"
---

# FB 210 "FB_Machine1_Seq" (LAD) - CPU PLC_1

<a id="fb-machine1-seq"></a>

- **Block:** FB 210 `FB_Machine1_Seq`  
- **CPU:** PLC_1 (6ES7 518-4AP00-0AB0)  
- **Language:** LAD; **Version:** 1.3; **Author:** SAMPLE; **Family:** Machine1  
- **Memory layout:** Optimized  
- **TIA project:** SAMPLE_Project (project version 2026.10-r3, TIA V19)  
- **Title:** Machine 1 sequence  

> Cite: doc_id `PLC_1/block/FB_Machine1_Seq`, source `PLC_1/Program blocks/Machine1/FB_Machine1_Seq.xml` content-sha256 `ae34915700c8`, block version 1.3, exported 2026-10-09T19:42:12.4410000Z

**Block comment:** SAMPLE: permissives, drive enable, fault indication and step-logic call for machine 1.

## FB 210 "FB_Machine1_Seq" @ CPU PLC_1 - Interface

<a id="fb-machine1-seq-interface"></a>

| Section | Name | Datatype | Start value | Comment |
|---|---|---|---|---|
| Static | Spare | Bool |  | Unused |

> Cite: doc_id `PLC_1/block/FB_Machine1_Seq`, section `interface`, source `PLC_1/Program blocks/Machine1/FB_Machine1_Seq.xml` content-sha256 `ae34915700c8`, block version 1.3, exported 2026-10-09T19:42:12.4410000Z

## FB 210 "FB_Machine1_Seq" @ CPU PLC_1 - Network 1: Machine 1 ready permissive

<a id="fb-machine1-seq-n1"></a>

- **Network ID:** `FB_Machine1_Seq#N1` (full: `PLC_1/block/FB_Machine1_Seq#N1`)  
- **Block:** FB 210 `FB_Machine1_Seq`, CPU `PLC_1`, language LAD  
- **Network title:** Machine 1 ready permissive  
- **Network comment:** Machine 1 is ready when the tool is home, drive is ready and no sequence fault is latched.

Logic (decoded LAD parts; pin = connected operands):

```text
Contact NO[2]: in = <power rail>; operand = "Machine1_Home_Prox"
Contact NO[6]: in = Contact NO[2].out; operand = "Machine1_Drive_Ready"
Contact NC[10]: in = Contact NO[6].out; operand (negated) = "DB_Machine1".Seq_Fault
Coil[14]: in = Contact NC[10].out; operand = "DB_Machine1".Seq_Ready
```

Operands in this network:

| Operand | Access | How | Address | Datatype | Comment |
|---|---|---|---|---|---|
| Machine1_Home_Prox | R | contact:Contact | %I10.0 | Bool | Machine 1 tool at home position (prox, 1 = home) |
| Machine1_Drive_Ready | R | contact:Contact | %I10.1 | Bool | Machine 1 drive ready / no drive fault |
| DB_Machine1.Seq_Fault | R | contact:Contact | "DB_Machine1".Seq_Fault (optimized, symbolic only) | Bool | Sequence fault latched |
| DB_Machine1.Seq_Ready | W | coil:Coil | "DB_Machine1".Seq_Ready (optimized, symbolic only) | Bool | Machine 1 permissives OK |

> Cite: doc_id `PLC_1/block/FB_Machine1_Seq`, network `FB_Machine1_Seq#N1`, source `PLC_1/Program blocks/Machine1/FB_Machine1_Seq.xml` content-sha256 `ae34915700c8`, block version 1.3, exported 2026-10-09T19:42:12.4410000Z

## FB 210 "FB_Machine1_Seq" @ CPU PLC_1 - Network 2: Machine 1 drive enable

<a id="fb-machine1-seq-n2"></a>

- **Network ID:** `FB_Machine1_Seq#N2` (full: `PLC_1/block/FB_Machine1_Seq#N2`)  
- **Block:** FB 210 `FB_Machine1_Seq`, CPU `PLC_1`, language LAD  
- **Network title:** Machine 1 drive enable  
- **Network comment:** Drive enable requires ready permissive and healthy E-stop chain.

Logic (decoded LAD parts; pin = connected operands):

```text
Contact NO[23]: in = <power rail>; operand = "DB_Machine1".Seq_Ready
Contact NO[27]: in = Contact NO[23].out; operand = "EStop_Chain_OK"
Coil[31]: in = Contact NO[27].out; operand = "Machine1_Drive_Enable"
```

Operands in this network:

| Operand | Access | How | Address | Datatype | Comment |
|---|---|---|---|---|---|
| DB_Machine1.Seq_Ready | R | contact:Contact | "DB_Machine1".Seq_Ready (optimized, symbolic only) | Bool | Machine 1 permissives OK |
| EStop_Chain_OK | R | contact:Contact | %I0.0 | Bool | Exit section E-stop chain healthy (monitor only) |
| Machine1_Drive_Enable | W | coil:Coil | %Q20.0 | Bool | Enable command to machine 1 drive |

> Cite: doc_id `PLC_1/block/FB_Machine1_Seq`, network `FB_Machine1_Seq#N2`, source `PLC_1/Program blocks/Machine1/FB_Machine1_Seq.xml` content-sha256 `ae34915700c8`, block version 1.3, exported 2026-10-09T19:42:12.4410000Z

## FB 210 "FB_Machine1_Seq" @ CPU PLC_1 - Network 3: Sequence fault indication

<a id="fb-machine1-seq-n3"></a>

- **Network ID:** `FB_Machine1_Seq#N3` (full: `PLC_1/block/FB_Machine1_Seq#N3`)  
- **Block:** FB 210 `FB_Machine1_Seq`, CPU `PLC_1`, language LAD  
- **Network title:** Sequence fault indication  
- **Network comment:** Latched sequence fault lights the desk lamp and writes fault code 101.

Logic (decoded LAD parts; pin = connected operands):

```text
Contact NO[43]: in = <power rail>; operand = "DB_Machine1".Seq_Fault
Coil[44]: in = Contact NO[43].out; operand = "Machine1_Fault_Lamp"
Move[45]: en = Contact NO[43].out; in = 101 (Word); out1 = "DB_Machine1".Fault_Code
```

Operands in this network:

| Operand | Access | How | Address | Datatype | Comment |
|---|---|---|---|---|---|
| DB_Machine1.Seq_Fault | R | contact:Contact | "DB_Machine1".Seq_Fault (optimized, symbolic only) | Bool | Sequence fault latched |
| Machine1_Fault_Lamp | W | coil:Coil | %Q20.2 | Bool | Machine 1 fault lamp at operator desk |
| DB_Machine1.Fault_Code | W | box_output:Move.out1 | "DB_Machine1".Fault_Code (optimized, symbolic only) | Word | 101 = home timeout, 102 = drive not ready during cut |

> Cite: doc_id `PLC_1/block/FB_Machine1_Seq`, network `FB_Machine1_Seq#N3`, source `PLC_1/Program blocks/Machine1/FB_Machine1_Seq.xml` content-sha256 `ae34915700c8`, block version 1.3, exported 2026-10-09T19:42:12.4410000Z

## FB 210 "FB_Machine1_Seq" @ CPU PLC_1 - Network 4: Run machine 1 step logic

<a id="fb-machine1-seq-n4"></a>

- **Network ID:** `FB_Machine1_Seq#N4` (full: `PLC_1/block/FB_Machine1_Seq#N4`)  
- **Block:** FB 210 `FB_Machine1_Seq`, CPU `PLC_1`, language LAD  
- **Network title:** Run machine 1 step logic  
- **Network comment:** Calls the SCL step logic every scan; reset input from desk pushbutton.

Logic (decoded LAD parts; pin = connected operands):

```text
CALL FC "FC_Machine1_Step"[59]: Reset_In = "Machine1_Fault_Reset_PB"; Step_Out = "DB_Machine1".Last_Step
```

Operands in this network:

| Operand | Access | How | Address | Datatype | Comment |
|---|---|---|---|---|---|
| Machine1_Fault_Reset_PB | R | call_input:FC_Machine1_Step.Reset_In | %I10.3 | Bool | Operator desk fault reset pushbutton |
| DB_Machine1.Last_Step | W | call_output:FC_Machine1_Step.Step_Out | "DB_Machine1".Last_Step (optimized, symbolic only) | Int | Step reported by FC_Machine1_Step |

> Cite: doc_id `PLC_1/block/FB_Machine1_Seq`, network `FB_Machine1_Seq#N4`, source `PLC_1/Program blocks/Machine1/FB_Machine1_Seq.xml` content-sha256 `ae34915700c8`, block version 1.3, exported 2026-10-09T19:42:12.4410000Z
