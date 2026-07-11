# -*- coding: utf-8 -*-
"""多条 IV 曲线同图绘制工具。"""

from __future__ import annotations

from pathlib import Path
from typing import Optional

import numpy as np
import matplotlib.pyplot as plt

from IV_data_process.plotting.utils import number_suffix


MULTI_IV_COLORS = [
    "#001f5b",  # 1. 深蓝
    "#cc0000",  # 2. 正红
    "#ff6b00",  # 3. 橙色
    "#ffcc00",  # 4. 明黄
    "#00aa00",  # 5. 翠绿
    "#00a6d6",  # 6. 青蓝
    "#7b2cbf",  # 7. 深紫
    "#d0006f",  # 8. 洋红
    "#ff4d6d",  # 9. 珊瑚粉
    "#555555",  # 10. 中灰
    "#6baed6",  # 11. 天蓝，对应 1. 深蓝
    "#660000",  # 12. 暗红，对应 2. 正红
    "#fcae91",  # 13. 浅橙，对应 3. 橙色
    "#b38600",  # 14. 暗黄，对应 4. 明黄
    "#a1d99b",  # 15. 淡绿，对应 5. 翠绿
    "#004d61",  # 16. 深青，对应 6. 青蓝
    "#c994f7",  # 17. 浅紫，对应 7. 深紫
    "#f19ec2",  # 18. 浅洋红，对应 8. 洋红
    "#b8324d",  # 19. 深肉粉，对应 9. 珊瑚粉
    "#cccccc",  # 20. 银浅灰，对应 10. 中灰
]


def _curve_arrays(curve: dict, index: int) -> tuple[np.ndarray, np.ndarray]:
    """从单条曲线输入中取出 I/V 数组并做基础校验。

    Args:
        curve: 单条 IV 曲线数据，必须包含 ``I`` 和 ``V``。
        index: 曲线序号，用于错误提示。

    Returns:
        tuple[np.ndarray, np.ndarray]: 转换后的 I 和 V 数组。

    Raises:
        ValueError: 当缺少字段、数组维度错误或长度不一致时抛出。
    """
    if "I" not in curve or "V" not in curve:
        raise ValueError(f"第 {index + 1} 条曲线必须包含 I 和 V。")

    i_data = np.asarray(curve["I"], dtype=float)
    v_data = np.asarray(curve["V"], dtype=float)

    if i_data.ndim != 1 or v_data.ndim != 1:
        raise ValueError(f"第 {index + 1} 条曲线的 I 和 V 必须是一维数组。")
    if len(i_data) != len(v_data):
        raise ValueError(f"第 {index + 1} 条曲线的 I 和 V 长度必须一致。")
    if len(i_data) == 0:
        raise ValueError(f"第 {index + 1} 条曲线为空。")

    return i_data, v_data


def _validate_v_data(v_data: np.ndarray, index: int) -> Optional[np.ndarray]:
    """检查 V 数据是否可用于绘图和错位计算。

    Args:
        v_data: 单条曲线的电压数组。
        index: 曲线序号，用于错误提示。

    Returns:
        Optional[np.ndarray]: 有效的有限值 V 数组。若无效则返回 ``None``。
    """
    finite_v = v_data[np.isfinite(v_data)]
    if len(finite_v) == 0:
        print(f"错误: 第 {index + 1} 条曲线没有有效 V 数据，退出绘图。")
        return None
    if np.allclose(finite_v, 0.0):
        print(f"错误: 第 {index + 1} 条曲线的 V 数据全部为 0，退出绘图。")
        return None
    return finite_v


def _resolve_labels(labels, curve_count: int) -> tuple[list[str], bool, bool]:
    """确定曲线 label 使用规则。

    Args:
        labels: 用户传入的 label 列表，或 ``None``。
        curve_count: 曲线数量。

    Returns:
        tuple[list[str], bool, bool]: label 列表、是否显示 label、是否需要警告。
    """
    if labels is None:
        return [f"curve {i + 1}" for i in range(curve_count)], True, False
    if len(labels) != curve_count:
        return [], False, True
    return list(labels), True, False


def _max_abs_finite(values: list[np.ndarray]) -> float:
    """返回多组数组中有限值绝对值最大值。"""
    finite_values = []
    for arr in values:
        finite = arr[np.isfinite(arr)]
        if len(finite) > 0:
            finite_values.append(np.max(np.abs(finite)))
    if not finite_values:
        return 0.0
    return float(np.max(finite_values))


def plot_multi_iv_curves(
    iv_data: list[dict],
    title: Optional[str] = None,
    labels: Optional[list[str]] = None,
    offset_enabled: bool = False,
    save_path: Optional[str] = None,
    show: bool = True,
):
    """将多条 IV 曲线绘制到同一张图中。

    Args:
        iv_data: 多条 IV 曲线数据。每个元素必须包含 ``I`` 和 ``V`` 两个一维数组。
        title: 可选图标题。
        labels: 可选曲线标签。数量不匹配时不显示图例，并在绘图结束后打印警告。
        offset_enabled: 是否在 V 方向对不同曲线做正向横向错位。
        save_path: 可选 PNG 保存路径。
        show: 是否调用 ``plt.show()`` 展示图像。批量测试或 Web 端可传入 ``False``。

    Returns:
        Optional[matplotlib.figure.Figure]: 成功时返回图像对象；遇到无效 V 数据时返回 ``None``。

    Raises:
        ValueError: 输入结构错误时抛出。
    """
    if not iv_data:
        raise ValueError("iv_data 不能为空。")

    curves = []
    displayed_v_arrays = []
    i_arrays = []
    cumulative_offset = 0.0

    for index, curve in enumerate(iv_data):
        i_data, v_data = _curve_arrays(curve, index)
        finite_v = _validate_v_data(v_data, index)
        if finite_v is None:
            return None

        v_display = v_data + cumulative_offset if offset_enabled else v_data.copy()
        curves.append((i_data, v_display))
        displayed_v_arrays.append(v_display)
        i_arrays.append(i_data)

        if offset_enabled:
            # 按需求使用当前曲线原始 V 的 max(abs(V)) 作为下一条曲线错位步长。
            cumulative_offset += 0.5 * float(np.max(np.abs(finite_v)))

    resolved_labels, show_labels, warn_label_mismatch = _resolve_labels(labels, len(curves))

    v_suffix, v_multiplier = number_suffix(_max_abs_finite(displayed_v_arrays))
    i_suffix, i_multiplier = number_suffix(_max_abs_finite(i_arrays))

    fig, ax = plt.subplots(figsize=(8, 5))
    for index, (i_data, v_display) in enumerate(curves):
        color = MULTI_IV_COLORS[index % len(MULTI_IV_COLORS)]
        label = resolved_labels[index] if show_labels else None
        ax.plot(
            v_display / v_multiplier,
            i_data / i_multiplier,
            color=color,
            linewidth=1.5,
            label=label,
        )

    ax.set_xlabel(f"V ({v_suffix}V)")
    ax.set_ylabel(f"I ({i_suffix}A)")
    if title:
        ax.set_title(title)
    ax.grid(True, linestyle="--", alpha=0.5)
    if show_labels:
        ax.legend()
    fig.tight_layout()

    if save_path:
        path = Path(save_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        fig.savefig(path, dpi=150)

    if show:
        plt.show()

    if warn_label_mismatch:
        print("警告: labels 数量与曲线数量不匹配，本次绘图未显示 label。")

    return fig
