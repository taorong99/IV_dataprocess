"""
Created on 2024-11-18 00:16:22.

@author: Tao Rong.
"""

import os
from datetime import datetime

import matplotlib.pyplot as plt


def _format_value(value, scale=1.0, fmt=".2f", default="/"):
    """将单个数值格式化为表格文本。出错或者不适用的数值将显示为默认值（默认为 "/"）。"""
    if value is None:
        return default
    return format(value * scale, fmt)


def _format_pair(value1, value2, scale=1.0, fmt=".2f", default="/"):
    """将一对数值格式化为 `a, b` 形式的表格文本。"""
    left = _format_value(value1, scale=scale, fmt=fmt, default=default)
    right = _format_value(value2, scale=scale, fmt=fmt, default=default)
    return f"{left}, {right}"


def _get_file_stem(iv, fallback="unknown"):
    """尽量从对象中提取文件名主干，失败时返回兜底文本。"""
    file_path = getattr(iv, "file_path", None)
    if not file_path:
        return fallback
    return os.path.splitext(os.path.basename(file_path))[0]


def _require_results(iv):
    """确保传入对象已经带有结构化分析结果。"""
    if not hasattr(iv, "results") or iv.results is None:
        raise ValueError("create_table() requires IVDataProcess objects with available `results`.")
    return iv.results


def _build_table_row(iv, has_jja, has_vg):
    """从单个 IVDataProcess 对象中提取一行表格数据。"""
    results = _require_results(iv)
    file_stem = _get_file_stem(iv)
    curve_type = results.classification.curve_type or "/"

    ic_fitp = results.ic.ic_fitp
    ic_fitm = results.ic.ic_fitm
    r_fitp = results.resistance.r_fitp
    r_fitm = results.resistance.r_fitm
    vintcp_p = results.resistance.vintcp_p
    vintcp_m = results.resistance.vintcp_m

    ic_text = _format_pair(ic_fitp, ic_fitm, scale=1e6, fmt=".1f")
    resistance_text = _format_pair(r_fitp, r_fitm, fmt=".2f")
    intercept_text = _format_pair(vintcp_p, vintcp_m, scale=1e3, fmt=".2f")
    if has_vg:
        vg_text = _format_pair(results.vg.vg_fitp, results.vg.vg_fitm, scale=1e3, fmt=".2f")

    icr_p = None
    icr_m = None
    rsg_p = None
    rsg_m = None
    num_jj_text = "/"
    vg_optimal_text = "/"

    if curve_type == "JJu":
        if ic_fitp is not None and r_fitp is not None:
            icr_p = ic_fitp * r_fitp * 1e3
        if ic_fitm is not None and r_fitp is not None:
            icr_m = ic_fitm * r_fitp * 1e3
        rsg_p = results.rsg.rsg_p
        rsg_m = results.rsg.rsg_m
    elif curve_type == "JJa":
        num_jj = results.ic_spread.num_jj
        vg_optimal = results.ic_spread.vg_optimal
        if num_jj is not None:
            num_jj_text = format(num_jj, ".0f")
            if ic_fitp is not None and r_fitm is not None and num_jj != 0:
                icr_p = ic_fitp * r_fitm * 1e3 / num_jj
            if ic_fitm is not None and r_fitm is not None and num_jj != 0:
                icr_m = ic_fitm * r_fitm * 1e3 / num_jj
        if vg_optimal is not None:
            vg_optimal_text = format(vg_optimal * 1e3, ".4f")

    icr_text = _format_pair(icr_p, icr_m, fmt=".2f")
    rsg_text = _format_pair(rsg_p, rsg_m, fmt=".1f")

    row = [
        file_stem,
        ic_text,
        resistance_text,
        icr_text,
        intercept_text,
    ]
    if has_vg:
        row.append(vg_text)
    row.append(rsg_text)
    if has_jja:
        row.extend([num_jj_text, vg_optimal_text])
    row.append(curve_type)
    return row


def _build_empty_row(iv, has_jja, has_vg, fallback="unknown"):
    """为取数失败的对象生成一行空白占位数据。"""
    row = [_get_file_stem(iv, fallback=fallback), "/", "/", "/", "/"]
    if has_vg:
        row.append("/")
    row.append("/")
    if has_jja:
        row.extend(["/", "/"])
    row.append("/")
    return row


def _has_jja_curve_type(iv):
    """安全判断单个对象是否为 JJa 曲线。"""
    try:
        results = _require_results(iv)
        return results.classification.curve_type == "JJa"
    except Exception:
        return False


def _has_vg_curve_type(iv):
    """安全判断单个对象是否属于需要显示 Vg 的曲线类型。"""
    try:
        results = _require_results(iv)
        return results.classification.curve_type in ("JJu", "JJa")
    except Exception:
        return False


def create_table(ivs: list, save_table=False):
    """
    使用结构化结果创建汇总表格。

    Parameters
    ----------
    ivs : list
        已完成分析的 `IVDataProcess` 对象列表。函数直接从每个对象的
        `results` 中读取曲线类型、Ic、R、Rsg 和 Ic spread 等结果。
    save_table : bool, optional
        是否保存表格图片，默认不保存。

    Returns
    -------
    None
    """
    if not ivs:
        raise ValueError("create_table() requires at least one IVDataProcess object.")

    has_jja = any(_has_jja_curve_type(iv) for iv in ivs)
    has_vg = any(_has_vg_curve_type(iv) for iv in ivs)
    data = []
    for index, iv in enumerate(ivs, start=1):
        try:
            data.append(_build_table_row(iv, has_jja, has_vg))
        except Exception:
            # 单个对象取数失败时保留文件名，其余列置空，不影响整张表生成。
            data.append(_build_empty_row(iv, has_jja, has_vg, fallback=f"item_{index}"))

    columns = [
        "filepath",
        "Ic(uA)",
        "R_fit(Ohm)",
        "IcR(mV)",
        "V_intercept(mV)",
    ]
    if has_vg:
        columns.append("Vg(mV)")
    columns.append("R_sg(Ohm)")
    if has_jja:
        columns.extend(["num_JJ", "Vg_opt(mV)"])
    columns.append("curve_type")

    fig, ax = plt.subplots(figsize=(1.5 * len(columns), max(1.0, 0.30 * len(data))))
    ax.axis("off")
    table = ax.table(cellText=data, colLabels=columns, loc="center", cellLoc="center")
    table.auto_set_font_size(False)
    table.set_fontsize(12)
    table.scale(1.2, 1.2)
    table.auto_set_column_width([n for n in range(len(columns))])

    current_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    ax.title.set_text(f"Table created at {current_time}")
    if save_table:
        base_dir = os.path.dirname(ivs[0].file_path)
        table_name = os.path.join(base_dir, "summary_table.png")
        plt.savefig(table_name, bbox_inches="tight", dpi=500)
    plt.show()


try:
    import tkinter as tk
    from tkinter import filedialog

    def select_files():
        """
        使用 tkinter 选择文件，并确保文件选择对话框显示在最前面。
        """
        root = tk.Tk()
        root.withdraw()

        # 临时创建一个可见的顶级窗口来承载对话框
        top = tk.Toplevel(root)
        top.withdraw()
        
        # 使用这个顶级窗口来创建文件对话框
        top.attributes("-topmost", True)
        filepaths = filedialog.askopenfilenames(
            parent=top,
            title="Select a file",
            filetypes=[
                ("Data files", ("*.txt", "*.csv")),
                ("Text files", "*.txt"),
                ("Csv files", "*.csv"),
                ("All files", "*.*"),
            ],
        )

        top.destroy()
        root.destroy()
        return filepaths
except Exception:
    pass
