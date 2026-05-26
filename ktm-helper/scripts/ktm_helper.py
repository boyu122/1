"""
KTM表辅助工具 v4 — 固定工作流
========================================
【启动新表】：
  start "项目名" → 从模板另存为新文件，自动改标题+页面标签

【初始化阶段】（每个新文件首次使用）：
  1. 填入序号（A列，从第4行开始）
  2. 填入零件名称（C列）
  3. 插入零件图片（D列）
  4. 填入模具供应商（E列）
  5. 填入发生时间（只填当前阶段，T0填F列、T1填O列…，不提前填其他阶段）
  6. 同步页面标签名称

【逐问题记录】（每个阶段4步一个循环）：
  1. problem "问题点描述"   → 问题点列
  2. photo <图片路径>       → 图示列
  3. cause "原因分析"       → 原因分析列
  4. solution "改善对策"    → 改善对策列（自动跳到下一行）

【每个问题严格按4步走，每步询问用户，用户回答后执行】

命令：
  stage T0     → 设置当前T阶段
  problem ".." → 填写问题点
  photo <路径>  → 插入图片（自动压缩至5cm）
  cause ".."   → 填写原因分析
  solution ".."→ 填写改善对策
  text "原因" "方案" → 快捷：同时填原因+方案
  next         → 手动跳到下一行
  status       → 查看当前进度
  reset        → 重置状态
  paint 11 12 13 → 格式刷：把第11行格式复制到12-13行

图片自动压缩至 5cm x 5cm，格子同步调整。
"""

import sys
import os
import json
import tempfile
import shutil
from datetime import datetime
from openpyxl import load_workbook
from openpyxl.drawing.image import Image as XLImage
from PIL import Image as PILImage

# ============================================================
# 模板路径（优先从 Skill assets 目录读取，兼容独立使用）
# ============================================================
_SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
_skill_template = os.path.join(_SCRIPT_DIR, "..", "assets", "template.xlsx")
_legacy_template = os.path.join(_SCRIPT_DIR, "xxx-模具KTM表-2023-11-27.xlsx")
if os.path.exists(_skill_template):
    TEMPLATE_FILE = os.path.normpath(_skill_template)
elif os.path.exists(_legacy_template):
    TEMPLATE_FILE = _legacy_template
else:
    TEMPLATE_FILE = _skill_template  # 报错时给出清晰路径

# ============================================================
# T阶段 → 列号映射
# ============================================================
T_COLUMNS = {
    "T0": {"图示": "H", "问题点": "G", "原因分析": "I", "改善对策": "J"},
    "T1": {"图示": "Q", "问题点": "P", "原因分析": "R", "改善对策": "S"},
    "T2": {"图示": "Z", "问题点": "Y", "原因分析": "AA", "改善对策": "AB"},
    "T3": {"图示": "AI", "问题点": "AH", "原因分析": "AJ", "改善对策": "AK"},
    "T4": {"图示": "AR", "问题点": "AQ", "原因分析": "AS", "改善对策": "AT"},
}

DATA_START_ROW = 3       # 数据从第4行开始
IMAGE_SIZE_CM = 5.0      # 图片 5cm x 5cm
JPEG_QUALITY = 60        # JPEG压缩质量（1-100，越小文件越小）

# 单位换算
_CM_TO_PX = 96 / 2.54    # cm → px (96 DPI)
_CM_TO_PT = 72 / 2.54    # cm → points


def _state_path(excel_path):
    """状态文件路径"""
    return os.path.splitext(excel_path)[0] + ".ktm_state.json"


def _load_state(excel_path):
    if os.path.exists(_state_path(excel_path)):
        with open(_state_path(excel_path), "r", encoding="utf-8") as f:
            return json.load(f)
    return {}


def _save_state(excel_path, state):
    with open(_state_path(excel_path), "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False)


def _get_row_info(state):
    """获取当前行列信息"""
    stage = state.get("current")
    if not stage:
        return None, None, None, None
    row_no = state.get(f"row_{stage}", 1)
    cols = T_COLUMNS[stage]
    excel_row = DATA_START_ROW + row_no
    return stage, row_no, cols, excel_row


# ============================================================
# 核心功能
# ============================================================

def set_stage(excel_path, stage):
    """设置当前T阶段，从第1行开始"""
    stage = stage.upper()
    if stage not in T_COLUMNS:
        print(f"错误: T阶段必须是 {list(T_COLUMNS.keys())}")
        return
    state = _load_state(excel_path)
    state["current"] = stage
    state[f"row_{stage}"] = 1
    _save_state(excel_path, state)
    print(f"[OK] 当前阶段: {stage}，等待第1个问题...")


def fill_problem(excel_path, problem_text):
    """填写问题点（G列）"""
    state = _load_state(excel_path)
    stage, row_no, cols, excel_row = _get_row_info(state)
    if not stage:
        print("[错误] 请先运行 stage 命令设置T阶段")
        return False

    wb = load_workbook(excel_path)
    ws = wb.active
    ws[f"{cols['问题点']}{excel_row}"] = problem_text
    wb.save(excel_path)
    _save_state(excel_path, state)

    print(f"[OK] {stage} 第{row_no}个问题 → {cols['问题点']}{excel_row}")
    print(f"     问题点: {problem_text}")
    print(f"     → 下一步: 发照片")
    return True


def insert_photo(excel_path, photo_path):
    """插入图片到图示列（自动压缩）"""
    if not os.path.exists(photo_path):
        print(f"[错误] 找不到图片: {photo_path}")
        return False

    state = _load_state(excel_path)
    stage, row_no, cols, excel_row = _get_row_info(state)
    if not stage:
        print("[错误] 请先运行 stage 命令设置T阶段")
        return False

    img_col = cols["图示"]

    # ---- 压缩图片 ----
    orig_size = os.path.getsize(photo_path)
    target_px = int(IMAGE_SIZE_CM * _CM_TO_PX)

    pil_img = PILImage.open(photo_path)
    orig_w, orig_h = pil_img.size
    ratio = min(target_px / orig_w, target_px / orig_h)
    new_w = int(orig_w * ratio)
    new_h = int(orig_h * ratio)
    pil_img = pil_img.resize((new_w, new_h), PILImage.LANCZOS)

    if pil_img.mode in ("RGBA", "P"):
        pil_img = pil_img.convert("RGB")

    tmp_fd, tmp_path = tempfile.mkstemp(suffix=".jpg")
    os.close(tmp_fd)
    pil_img.save(tmp_path, "JPEG", quality=JPEG_QUALITY, optimize=True)
    compressed_size = os.path.getsize(tmp_path)

    # ---- 插入图片 ----
    wb = load_workbook(excel_path)
    ws = wb.active

    img = XLImage(tmp_path)
    img.width = new_w
    img.height = new_h
    img.anchor = f"{img_col}{excel_row}"
    ws.add_image(img)

    # 调整格子大小
    ws.row_dimensions[excel_row].height = IMAGE_SIZE_CM * _CM_TO_PT
    ws.column_dimensions[img_col].width = IMAGE_SIZE_CM * _CM_TO_PT * 0.18

    wb.save(excel_path)
    _save_state(excel_path, state)
    os.unlink(tmp_path)

    reduction = (1 - compressed_size / orig_size) * 100 if orig_size > 0 else 0
    print(f"[OK] {stage} 第{row_no}个问题 → 图片 {img_col}{excel_row}")
    print(f"     原始 {orig_size/1024:.0f}KB → 压缩后 {compressed_size/1024:.0f}KB (减小{reduction:.0f}%)")
    print(f"     → 下一步: 描述原因")
    return True


def fill_cause(excel_path, cause_text):
    """填写原因分析（I列）"""
    state = _load_state(excel_path)
    stage, row_no, cols, excel_row = _get_row_info(state)
    if not stage:
        print("[错误] 请先运行 stage 命令设置T阶段")
        return False

    wb = load_workbook(excel_path)
    ws = wb.active
    ws[f"{cols['原因分析']}{excel_row}"] = cause_text
    wb.save(excel_path)
    _save_state(excel_path, state)

    print(f"[OK] {stage} 第{row_no}个问题 → {cols['原因分析']}{excel_row}")
    print(f"     原因: {cause_text}")
    print(f"     → 下一步: 描述方案")
    return True


def fill_solution(excel_path, solution_text):
    """填写改善对策（J列），完成后自动跳到下一行"""
    state = _load_state(excel_path)
    stage, row_no, cols, excel_row = _get_row_info(state)
    if not stage:
        print("[错误] 请先运行 stage 命令设置T阶段")
        return False

    wb = load_workbook(excel_path)
    ws = wb.active
    ws[f"{cols['改善对策']}{excel_row}"] = solution_text
    wb.save(excel_path)

    # 自动跳到下一行
    state[f"row_{stage}"] = row_no + 1
    _save_state(excel_path, state)

    print(f"[OK] {stage} 第{row_no}个问题 填写完毕！")
    print(f"     方案: {solution_text}")
    print(f"     ========================================")
    print(f"     → 第{row_no}个问题完成，准备第{row_no+1}个问题")
    return True


def fill_text(excel_path, cause, solution):
    """快捷方式：同时填写原因+方案，自动跳到下一行"""
    state = _load_state(excel_path)
    stage, row_no, cols, excel_row = _get_row_info(state)
    if not stage:
        print("[错误] 请先运行 stage 命令设置T阶段")
        return False

    wb = load_workbook(excel_path)
    ws = wb.active
    ws[f"{cols['原因分析']}{excel_row}"] = cause
    ws[f"{cols['改善对策']}{excel_row}"] = solution
    wb.save(excel_path)

    state[f"row_{stage}"] = row_no + 1
    _save_state(excel_path, state)

    print(f"[OK] {stage} 第{row_no}个问题填写完毕！")
    print(f"     原因: {cause}")
    print(f"     方案: {solution}")
    print(f"     → 准备第{row_no+1}个问题...")


def next_row(excel_path):
    """手动跳到下一行"""
    state = _load_state(excel_path)
    stage, row_no, cols, excel_row = _get_row_info(state)
    if not stage:
        print("[错误] 请先运行 stage 命令设置T阶段")
        return False

    state[f"row_{stage}"] = row_no + 1
    _save_state(excel_path, state)

    print(f"[OK] {stage} 第{row_no}个问题 → 跳到第{row_no+1}个问题")


def show_status(excel_path):
    """查看当前进度"""
    state = _load_state(excel_path)
    stage = state.get("current", "未设置")
    if stage == "未设置":
        print("当前阶段: 未设置（请先运行 stage T0）")
    else:
        row = state.get(f"row_{stage}", 1)
        cols = T_COLUMNS[stage]
        print(f"当前阶段: {stage}")
        print(f"下一个问题: 第{row}个")
        print(f"目标位置: {cols['问题点']}{DATA_START_ROW+row} / {cols['图示']}{DATA_START_ROW+row} / {cols['原因分析']}{DATA_START_ROW+row} / {cols['改善对策']}{DATA_START_ROW+row}")


def reset_counter(excel_path):
    """重置"""
    sp = _state_path(excel_path)
    if os.path.exists(sp):
        os.remove(sp)
    print("[OK] 已重置，请重新设置阶段")


def start_new(project_name, date_str=None):
    """
    启动新KTM表：从模板另存为新文件
    project_name: 项目名称，如 "F610S前位置灯配光镜"
    date_str: 日期，默认今天，如 "20260525"
    """
    if not os.path.exists(TEMPLATE_FILE):
        print(f"[错误] 找不到模板文件: {TEMPLATE_FILE}")
        return None

    if date_str is None:
        date_str = datetime.now().strftime("%Y%m%d")

    # 生成新文件名
    base_dir = os.path.dirname(TEMPLATE_FILE)
    new_name = f"{project_name}模具KTM表-{date_str}.xlsx"
    new_path = os.path.join(base_dir, new_name)

    # 如果文件已存在，提示而不是覆盖
    if os.path.exists(new_path):
        print(f"[提示] 文件已存在: {new_name}")
        print(f"  直接使用现有文件，如需重建请先删除或改名")
        # 检查是否有状态文件，没有则初始化
        if not os.path.exists(_state_path(new_path)):
            state = {"current": "T0", "row_T0": 1}
            _save_state(new_path, state)
        return new_path

    # 另存模板
    shutil.copy2(TEMPLATE_FILE, new_path)

    # 改标题和页面标签
    wb = load_workbook(new_path)
    ws = wb.active
    title = f"{project_name}项目-模具KTM表"
    ws["A1"] = title
    ws.title = title
    wb.save(new_path)

    # 初始化状态：从T0第1个问题开始
    state = {"current": "T0", "row_T0": 1}
    _save_state(new_path, state)

    print(f"=" * 60)
    print(f"[启动] 新KTM表已创建")
    print(f"  模板: xxx-模具KTM表-2023-11-27.xlsx（未动）")
    print(f"  新文件: {new_name}")
    print(f"  标题: {title}")
    print(f"  阶段: T0，等待第1个问题")
    print(f"=" * 60)
    print(f"")
    print(f"下一步:")
    print(f"  1. 填入序号（A列，从第4行开始，A4=1）")
    print(f"  2. 填入零件名称（C列）")
    print(f"  3. 插入零件图片（D列）")
    print(f"  4. 填入模具供应商（E列）")
    print(f"  5. 填入T0发生时间")
    print(f"  6. 开始逐问题记录")
    return new_path


def format_paint(excel_path, from_row=None, to_rows=None):
    """格式刷：把参考行的格式复制到目标行"""
    from copy import copy
    wb = load_workbook(excel_path)
    ws = wb.active
    max_col = ws.max_column

    if from_row is None:
        from_row = DATA_START_ROW + 10  # 默认第11行
    if to_rows is None:
        to_rows = list(range(from_row + 1, from_row + 3))  # 默认下两行

    for target_row in to_rows:
        for col in range(1, max_col + 1):
            src = ws.cell(row=from_row, column=col)
            dst = ws.cell(row=target_row, column=col)
            if src.has_style:
                dst.font = copy(src.font)
                dst.border = copy(src.border)
                dst.fill = copy(src.fill)
                dst.number_format = copy(src.number_format)
                dst.protection = copy(src.protection)
                dst.alignment = copy(src.alignment)
        print(f"  第{target_row}行 ← 第{from_row}行格式")

    wb.save(excel_path)
    print(f"[OK] 格式刷完成")


# ============================================================
# 命令行入口
# ============================================================
if __name__ == "__main__":
    args = sys.argv[1:]
    if len(args) < 2:
        print(__doc__)
        sys.exit(0)

    xlsx = args[0]
    cmd = args[1].lower()

    if cmd == "stage":
        set_stage(xlsx, args[2] if len(args) > 2 else "T0")
    elif cmd == "start":
        name = args[2] if len(args) > 2 else "新项目"
        date = args[3] if len(args) > 3 else None
        start_new(name, date)
    elif cmd == "problem":
        fill_problem(xlsx, args[2] if len(args) > 2 else "")
    elif cmd == "photo":
        insert_photo(xlsx, args[2])
    elif cmd == "cause":
        fill_cause(xlsx, args[2] if len(args) > 2 else "")
    elif cmd == "solution":
        fill_solution(xlsx, args[2] if len(args) > 2 else "")
    elif cmd == "text":
        cause = args[2] if len(args) > 2 else ""
        solution = args[3] if len(args) > 3 else ""
        fill_text(xlsx, cause, solution)
    elif cmd == "next":
        next_row(xlsx)
    elif cmd == "status":
        show_status(xlsx)
    elif cmd == "reset":
        reset_counter(xlsx)
    elif cmd == "paint":
        from_row = int(args[2]) if len(args) > 2 else None
        to_rows = [int(r) for r in args[3:]] if len(args) > 3 else None
        format_paint(xlsx, from_row, to_rows)
    else:
        print(f"未知命令: {cmd}")
        print(__doc__)
