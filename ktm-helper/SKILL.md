---
name: KTM 模具问题追踪表
description: >-
  This skill automates KTM (模具问题追踪表 / Mold Issue Tracking Table) workflows in Excel.
  Use when the user needs to create or fill a KTM table, record mold issues by T-phase (T0-T4),
  insert photos with auto-compression, track problems/causes/solutions in a 4-step cycle,
  or manage phased mold-trial tracking spreadsheets. Trigger keywords include:
  KTM表, 模具问题, 问题追踪, 问题点, 改善对策, T0/T1/T2/T3/T4阶段, 模具KTM, 试模问题记录,
  mold tracking, issue tracking sheet, 原因分析, 模具移产.
---

# KTM 模具问题追踪表 — AI 工作流

## Overview

This skill provides an AI-driven workflow for filling KTM (Kick-off Tracking Matrix) tables
used in mold manufacturing and trial tracking. Instead of manually navigating complex Excel
sheets with dozens of columns across multiple T-phases (T0-T4), the user describes issues in
natural language, and the skill writes them to the correct cells through a Python backend.

The core script (`scripts/ktm_helper.py`) handles all Excel operations: template cloning,
state persistence, image insertion with auto-compression, and 4-step problem logging.

## When to Use

Invoke this skill when the user:

- Says "开始做KTM表" or "create a new KTM table"
- Mentions recording mold trial issues (问题点 / 原因分析 / 改善对策)
- Refers to T-phase tracking (T0, T1, T2, T3, T4)
- Needs to insert photos into a tracking spreadsheet with auto-sizing
- Asks about mold issue tracking, 模具问题追踪, or similar

## Workflow

### Phase 1: Start a New KTM Table

When the user expresses intent to start a new KTM table, ask for the project name
(e.g., "F610S前位置灯配光镜"), then execute:

```bash
python scripts/ktm_helper.py <output.xlsx> start "<project_name>" [YYYYMMDD]
```

The script clones `assets/template.xlsx`, renames it, writes the project title into cell A1,
renames the sheet tab, and initializes the state file (`.ktm_state.json`) with `current: T0, row_T0: 1`.

After starting, remind the user of the initialization checklist:
1. Fill serial numbers (column A, from row 4)
2. Fill part names (column C)
3. Insert part images (column D)
4. Fill mold supplier (column E)
5. Fill T0 occurrence date (column F)
6. Sync the sheet tab name

### Phase 2: Set the T-Phase

Before recording issues, set the working T-phase:

```bash
python scripts/ktm_helper.py <output.xlsx> stage T0   # or T1, T2, T3, T4
```

This resets the row counter for that phase to 1. Each phase has independent row tracking.

### Phase 3: The 4-Step Problem Cycle

For each mold issue, walk the user through exactly 4 steps in order.
After each step completes, the script prints the next step hint.

**Step 1 — 问题点 (Problem Description):**

```bash
python scripts/ktm_helper.py <output.xlsx> problem "滑块卡滞，脱模困难"
```

**Step 2 — 图示 (Photo):**

Ask the user for a photo path, then:

```bash
python scripts/ktm_helper.py <output.xlsx> photo "C:/photos/mold_issue.jpg"
```

The script auto-resizes images to 5cm×5cm, converts RGBA/P to RGB, compresses to JPEG quality 60,
adjusts row height and column width, and reports the compression ratio.

**Step 3 — 原因分析 (Cause Analysis):**

```bash
python scripts/ktm_helper.py <output.xlsx> cause "模具间隙偏小，材料收缩率计算有误"
```

**Step 4 — 改善对策 (Solution):**

```bash
python scripts/ktm_helper.py <output.xlsx> solution "调整间隙+0.05mm，重新校核收缩率"
```

This auto-increments the row counter — the cycle is complete.

**Shortcut (skip steps 3+4 when cause/solution are known together):**

```bash
python scripts/ktm_helper.py <output.xlsx> text "间隙偏小" "加大间隙0.05mm"
```

### Phase 4: Switch T-Phase

When the user finishes T0 issues and moves to T1 (or any phase switch):

```bash
python scripts/ktm_helper.py <output.xlsx> stage T1
```

Repeat the 4-step cycle for the new phase. Each phase writes to different columns:

| Phase | Problem | Photo | Cause | Solution |
|-------|---------|-------|-------|----------|
| T0    | G       | H     | I     | J        |
| T1    | P       | Q     | R     | S        |
| T2    | Y       | Z     | AA    | AB       |
| T3    | AH      | AI    | AJ    | AK       |
| T4    | AQ      | AR    | AS    | AT       |

### Utility Commands

**Check progress:**

```bash
python scripts/ktm_helper.py <output.xlsx> status
```

**Skip current row (manually advance):**

```bash
python scripts/ktm_helper.py <output.xlsx> next
```

**Reset all state:**

```bash
python scripts/ktm_helper.py <output.xlsx> reset
```

**Format painter (copy row 11 formatting to rows 12-13):**

```bash
python scripts/ktm_helper.py <output.xlsx> paint 11 12 13
```

Copies font, border, fill, number format, protection, and alignment from the source row to target rows.

## State File

Each KTM Excel file has a companion `.ktm_state.json`:

```json
{"current": "T1", "row_T0": 3, "row_T1": 2}
```

- `current`: active T-phase
- `row_T0` through `row_T4`: how many rows have been filled for each phase

This file is critical — never delete it while work is in progress. It enables the assistant
to resume exactly where the user left off, even across sessions.

## Important Rules

1. **Never modify the template file** (`assets/template.xlsx`). Always use `start` to clone it.
2. **Follow the 4-step order strictly**: problem → photo → cause → solution.
3. **One issue per row**: each call to `solution` or `text` auto-advances to the next row.
4. **Images must exist on disk**: the `photo` command reads a local file path.
5. **T-phase must be set first**: all write commands require a prior `stage` command.

## Architecture

The system has three layers:

1. **User Layer**: natural language input via CodeBuddy chat
2. **AI Parsing Layer** (CodeBuddy): interprets intent, routes commands, extracts parameters
3. **Execution Layer** (Python): `ktm_helper.py` — template manager, state machine engine, Excel operator

Data flow:
```
Template (.xlsx, read-only) → State (.ktm_state.json) → Working File (.xlsx) → Final Deliverable
```

## Dependencies

Install before first use:

```bash
pip install openpyxl Pillow
```

## Diagrams

Reference diagrams are available in `assets/`:

- `01_workflow_overview.png` — 5-stage workflow overview
- `02_state_machine.png` — State machine transitions
- `03_four_step_cycle.png` — 4-step cycle detail with column mapping
- `04_architecture.png` — System architecture layers
