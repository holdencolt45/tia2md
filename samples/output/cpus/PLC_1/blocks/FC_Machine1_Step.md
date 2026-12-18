---
doc_id: "PLC_1/block/FC_Machine1_Step"
doc_type: "block"
title: "FC_Machine1_Step FC211"
cpu: "PLC_1"
cpu_model: "6ES7 518-4AP00-0AB0"
tia_project: "SAMPLE_Project"
project_version: "2026.10-r3"
project_last_modified: "2026-10-09T18:55:02Z"
project_export_time: "2026-10-09T19:42:10Z"
tia_version: "V19"
block_name: "FC_Machine1_Step"
block_number: 211
block_type: "FC"
block_language: "SCL"
block_version: "2.0"
tag_table: null
export_timestamp: "2026-10-09T19:42:12.9020000Z"
export_timestamp_source: "xml:DocumentInfo/Created"
source_path: "PLC_1/Program blocks/Machine1/FC_Machine1_Step.xml"
source_sha256: "a1fe62edfdfdad53e406c35ff4867276b80c7557c53544258d36cbc3334826ae"
source_content_sha256: "930a2a88b62fb00eb26fc5879b13ab1d56bf2b1e1ae507150d890552e985879e"
generator: "tia2md 0.7.0"
knowledge_class: "Retrieved"
provenance_note: "Static offline TIA export; not live plant state."
memory_layout: "Optimized"
network_ids:
  - "FC_Machine1_Step#N1"
  - "FC_Machine1_Step#N2"
---

# FC 211 "FC_Machine1_Step" (SCL) - CPU PLC_1

<a id="fc-machine1-step"></a>

- **Block:** FC 211 `FC_Machine1_Step`  
- **CPU:** PLC_1 (6ES7 518-4AP00-0AB0)  
- **Language:** SCL; **Version:** 2.0; **Author:** SAMPLE; **Family:** Machine1  
- **Memory layout:** Optimized  
- **TIA project:** SAMPLE_Project (project version 2026.10-r3, TIA V19)  
- **Title:** Machine 1 step logic  

> Cite: doc_id `PLC_1/block/FC_Machine1_Step`, source `PLC_1/Program blocks/Machine1/FC_Machine1_Step.xml` content-sha256 `930a2a88b62f`, block version 2.0, exported 2026-10-09T19:42:12.9020000Z

**Block comment:** SAMPLE SCL step sequencer and watchdogs for machine 1.

## FC 211 "FC_Machine1_Step" @ CPU PLC_1 - Interface

<a id="fc-machine1-step-interface"></a>

| Section | Name | Datatype | Start value | Comment |
|---|---|---|---|---|
| Input | Reset_In | Bool |  | Fault reset request |
| Output | Step_Out | Int |  | Current step |
| Return | Ret_Val | Void |  |  |

> Cite: doc_id `PLC_1/block/FC_Machine1_Step`, section `interface`, source `PLC_1/Program blocks/Machine1/FC_Machine1_Step.xml` content-sha256 `930a2a88b62f`, block version 2.0, exported 2026-10-09T19:42:12.9020000Z

## FC 211 "FC_Machine1_Step" @ CPU PLC_1 - Network 1: Step sequencer

<a id="fc-machine1-step-n1"></a>

- **Network ID:** `FC_Machine1_Step#N1` (full: `PLC_1/block/FC_Machine1_Step#N1`)  
- **Block:** FC 211 `FC_Machine1_Step`, CPU `PLC_1`, language SCL  
- **Network title:** Step sequencer  
- **Network comment:** Steps: 0 idle -> 10 cut stroke (knife leaves home) -> 20 return home -> 0.

```scl
// Machine 1 step logic (SAMPLE)
IF #Reset_In AND NOT "DB_Machine1".Seq_Step = 10 THEN
    "DB_Machine1".Seq_Fault := FALSE;
    "DB_Machine1".Fault_Code := 16#0;
END_IF;
CASE "DB_Machine1".Seq_Step OF
    0:
        IF "Machine1_Cut_Request" AND "DB_Machine1".Seq_Ready THEN
            "DB_Machine1".Seq_Step := 10;
        END_IF;
    10:
        "Machine1_Cut_Cmd" := TRUE;
        IF NOT "Machine1_Home_Prox" THEN
            "DB_Machine1".Seq_Step := 20;
        END_IF;
    20:
        "Machine1_Cut_Cmd" := FALSE;
        IF "Machine1_Home_Prox" THEN
            "DB_Machine1".Cut_Count := "DB_Machine1".Cut_Count + 1;
            "DB_Machine1".Seq_Step := 0;
        END_IF;
END_CASE;
#Step_Out := "DB_Machine1".Seq_Step;
```

Operands in this network:

| Operand | Access | How | Address | Datatype | Comment |
|---|---|---|---|---|---|
| #Reset_In | R | expression | local | | |
| DB_Machine1.Seq_Step | RW | expression, assignment | "DB_Machine1".Seq_Step (optimized, symbolic only) | Int | Sequence step: 0 idle, 10 cutting, 20 return to home |
| DB_Machine1.Seq_Fault | W | assignment | "DB_Machine1".Seq_Fault (optimized, symbolic only) | Bool | Sequence fault latched |
| DB_Machine1.Fault_Code | W | assignment | "DB_Machine1".Fault_Code (optimized, symbolic only) | Word | 101 = home timeout, 102 = drive not ready during cut |
| Machine1_Cut_Request | R | expression | %I10.2 | Bool | Cut request from flying-cut length logic |
| DB_Machine1.Seq_Ready | R | expression | "DB_Machine1".Seq_Ready (optimized, symbolic only) | Bool | Machine 1 permissives OK |
| Machine1_Cut_Cmd | W | assignment | %Q20.1 | Bool | Cut command to machine 1 drive |
| Machine1_Home_Prox | R | expression | %I10.0 | Bool | Machine 1 tool at home position (prox, 1 = home) |
| DB_Machine1.Cut_Count | RW | assignment, expression | "DB_Machine1".Cut_Count (optimized, symbolic only) | DInt | Cuts since reset |
| #Step_Out | W | assignment | local | | |

> Cite: doc_id `PLC_1/block/FC_Machine1_Step`, network `FC_Machine1_Step#N1`, source `PLC_1/Program blocks/Machine1/FC_Machine1_Step.xml` content-sha256 `930a2a88b62f`, block version 2.0, exported 2026-10-09T19:42:12.9020000Z

## FC 211 "FC_Machine1_Step" @ CPU PLC_1 - Network 2: Sequence watchdogs

<a id="fc-machine1-step-n2"></a>

- **Network ID:** `FC_Machine1_Step#N2` (full: `PLC_1/block/FC_Machine1_Step#N2`)  
- **Block:** FC 211 `FC_Machine1_Step`, CPU `PLC_1`, language SCL  
- **Network title:** Sequence watchdogs  
- **Network comment:** Fault 101 (16#65): knife not home within Home_Timeout_ms. Fault 102 (16#66): drive not ready during cut.

```scl
// Home-return watchdog (SAMPLE)
IF "DB_Machine1".Seq_Step = 20 AND "DB_Machine1".Step_Time_ms > "DB_Machine1".Timeouts.Home_Timeout_ms THEN
    "DB_Machine1".Seq_Fault := TRUE;
    "DB_Machine1".Fault_Code := 16#0065;
    "DB_Machine1".Seq_Step := 0;
END_IF;
IF "DB_Machine1".Seq_Step = 10 AND NOT "Machine1_Drive_Ready" THEN
    "DB_Machine1".Seq_Fault := TRUE;
    "DB_Machine1".Fault_Code := 16#0066;
END_IF;
```

Operands in this network:

| Operand | Access | How | Address | Datatype | Comment |
|---|---|---|---|---|---|
| DB_Machine1.Seq_Step | RW | expression, assignment | "DB_Machine1".Seq_Step (optimized, symbolic only) | Int | Sequence step: 0 idle, 10 cutting, 20 return to home |
| DB_Machine1.Step_Time_ms | R | expression | "DB_Machine1".Step_Time_ms (optimized, symbolic only) | DInt | Time in current step, ms |
| DB_Machine1.Timeouts.Home_Timeout_ms | R | expression | "DB_Machine1".Timeouts.Home_Timeout_ms (optimized, symbolic only) | DInt | Max time to return home |
| DB_Machine1.Seq_Fault | W | assignment | "DB_Machine1".Seq_Fault (optimized, symbolic only) | Bool | Sequence fault latched |
| DB_Machine1.Fault_Code | W | assignment | "DB_Machine1".Fault_Code (optimized, symbolic only) | Word | 101 = home timeout, 102 = drive not ready during cut |
| Machine1_Drive_Ready | R | expression | %I10.1 | Bool | Machine 1 drive ready / no drive fault |

> Cite: doc_id `PLC_1/block/FC_Machine1_Step`, network `FC_Machine1_Step#N2`, source `PLC_1/Program blocks/Machine1/FC_Machine1_Step.xml` content-sha256 `930a2a88b62f`, block version 2.0, exported 2026-10-09T19:42:12.9020000Z
