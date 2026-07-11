# -*- coding: utf-8 -*-
"""Jc 拟合与拟合结果绘图工具。"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Optional

import matplotlib.pyplot as plt
import numpy as np
from scipy.optimize import curve_fit

from IV_data_process.plotting.utils import number_suffix


JC_A_PER_UM2_TO_KA_PER_CM2 = 1e5


@dataclass
class JcSingleFitResult:
    """单种 Jc 拟合空间的结果。

    Args:
        method: 拟合空间名称，例如 ``sqrt_fit`` 或 ``ic_fit``。
        jc_a_per_um2: 临界电流密度，单位为 A/um^2。
        delta_um: 实际加工尺寸偏差，单位为 um。
        predicted_ic: 拟合模型在原始尺寸点上的 Ic 预测值，单位为 A。
        residuals: 实验 Ic 减去预测 Ic 的残差，单位为 A。
        r_squared: 使用 Ic 空间计算的决定系数。
        slope: ``sqrt(Ic)`` 空间直线拟合的斜率，仅 ``sqrt_fit`` 有值。
        intercept: ``sqrt(Ic)`` 空间直线拟合的截距，仅 ``sqrt_fit`` 有值。
    """

    method: str
    jc_a_per_um2: float
    delta_um: float
    predicted_ic: np.ndarray
    residuals: np.ndarray
    r_squared: float
    slope: Optional[float] = None
    intercept: Optional[float] = None


@dataclass
class JcFitResult:
    """Jc 拟合的完整结果，同时包含 sqrt(Ic) 空间和 Ic 空间的拟合。"""

    sqrt_fit: JcSingleFitResult
    ic_fit: JcSingleFitResult
    junction_shape: str
    shape_factor: float


def _shape_factor(junction_shape: str) -> float:
    """根据结形状返回面积系数。

    Args:
        junction_shape: 结形状。支持 ``square`` 和 ``circle``。

    Returns:
        float: 面积系数。方结为 1，圆结为 pi/4。

    Raises:
        ValueError: 当结形状不是支持值时抛出。
    """
    shape = junction_shape.lower().strip()
    if shape == "square":
        return 1.0
    if shape == "circle":
        return float(np.pi / 4)
    raise ValueError("junction_shape 只支持 'square' 或 'circle'。")


def _prepare_fit_data(sizes_um, ic_values) -> tuple[np.ndarray, np.ndarray]:
    """校验并转换 Jc 拟合输入数据。

    Args:
        sizes_um: 设计结尺寸，单位为 um。
        ic_values: 实验 Ic，单位为 A。

    Returns:
        tuple[np.ndarray, np.ndarray]: 转换后的尺寸数组和 Ic 数组。

    Raises:
        ValueError: 输入长度不一致、有效点不足或存在非法数值时抛出。
    """
    sizes = np.asarray(sizes_um, dtype=float)
    ic = np.asarray(ic_values, dtype=float)

    if sizes.shape != ic.shape:
        raise ValueError("sizes_um 和 ic_values 的形状必须一致。")
    if sizes.ndim != 1:
        raise ValueError("sizes_um 和 ic_values 必须是一维数组。")

    valid_mask = np.isfinite(sizes) & np.isfinite(ic)
    sizes = sizes[valid_mask]
    ic = ic[valid_mask]

    if len(sizes) < 2:
        raise ValueError("Jc 拟合至少需要 2 组有效数据。")
    if np.any(ic <= 0):
        raise ValueError("ic_values 必须全部为正数，才能计算 sqrt(Ic)。")

    return sizes, ic


def _predict_ic(sizes_um: np.ndarray, jc_a_per_um2: float, delta_um: float, shape_factor: float) -> np.ndarray:
    """根据 Jc 模型计算 Ic 预测值。"""
    return jc_a_per_um2 * shape_factor * np.square(sizes_um + delta_um)


def _r_squared(observed: np.ndarray, predicted: np.ndarray) -> float:
    """计算决定系数 R^2。"""
    ss_res = float(np.sum(np.square(observed - predicted)))
    ss_tot = float(np.sum(np.square(observed - np.mean(observed))))
    if ss_tot == 0:
        return 1.0 if ss_res == 0 else float("nan")
    return 1.0 - ss_res / ss_tot


def _fit_sqrt_space(sizes: np.ndarray, ic: np.ndarray, shape_factor: float) -> JcSingleFitResult:
    """在 sqrt(Ic) 空间做直线拟合，并反推出 Jc 和尺寸偏差。"""
    sqrt_ic = np.sqrt(ic)
    slope, intercept = np.polyfit(sizes, sqrt_ic, 1)
    if slope <= 0:
        raise ValueError("sqrt(Ic) 空间拟合斜率必须为正，当前数据无法得到有效 Jc。")

    delta_um = float(intercept / slope)
    jc_a_per_um2 = float(slope**2 / shape_factor)
    predicted_ic = _predict_ic(sizes, jc_a_per_um2, delta_um, shape_factor)
    residuals = ic - predicted_ic

    return JcSingleFitResult(
        method="sqrt_fit",
        jc_a_per_um2=jc_a_per_um2,
        delta_um=delta_um,
        predicted_ic=predicted_ic,
        residuals=residuals,
        r_squared=_r_squared(ic, predicted_ic),
        slope=float(slope),
        intercept=float(intercept),
    )


def _fit_ic_space(sizes: np.ndarray, ic: np.ndarray, shape_factor: float, initial: JcSingleFitResult) -> JcSingleFitResult:
    """在 Ic 空间直接拟合二次模型的 Jc 和尺寸偏差。"""
    min_size = float(np.min(sizes))
    # delta 必须保证所有 d + delta > 0，留一个很小余量避免面积退化为 0。
    delta_lower = -min_size + max(1e-12, abs(min_size) * 1e-12)
    initial_jc = max(float(initial.jc_a_per_um2), np.finfo(float).tiny)
    initial_delta = max(float(initial.delta_um), delta_lower + 1e-12)

    def model(size_um, jc_a_per_um2, delta_um):
        return _predict_ic(size_um, jc_a_per_um2, delta_um, shape_factor)

    popt, _ = curve_fit(
        model,
        sizes,
        ic,
        p0=[initial_jc, initial_delta],
        bounds=([np.finfo(float).tiny, delta_lower], [np.inf, np.inf]),
        maxfev=10000,
    )
    jc_a_per_um2, delta_um = map(float, popt)
    predicted_ic = _predict_ic(sizes, jc_a_per_um2, delta_um, shape_factor)
    residuals = ic - predicted_ic

    return JcSingleFitResult(
        method="ic_fit",
        jc_a_per_um2=jc_a_per_um2,
        delta_um=delta_um,
        predicted_ic=predicted_ic,
        residuals=residuals,
        r_squared=_r_squared(ic, predicted_ic),
    )


def _format_jc_legend(prefix: str, result: JcSingleFitResult) -> str:
    """生成包含 Jc、delta 和 R^2 的 mathtext legend 文本。"""
    jc_k_a_per_cm2 = result.jc_a_per_um2 * JC_A_PER_UM2_TO_KA_PER_CM2
    return (
        rf"{prefix}: "
        rf"$J_c={jc_k_a_per_cm2:.3f}\ \mathrm{{kA/cm^2}}$, "
        rf"$\Delta d={result.delta_um:.3f}\ \mathrm{{um}}$, "
        f"\n         "
        rf"$R^2={result.r_squared:.4f}$"
    )


def _format_sqrt_tick(value: float) -> str:
    """把 sqrt 坐标刻度显示成根号形式。"""
    if value < 0:
        return ""
    squared = value**2
    if squared == 0:
        return r"$\sqrt{0}$"
    return rf"$\sqrt{{{squared:.4g}}}$"


def _hide_y_tick(ax, tick_index: int) -> None:
    """隐藏指定 y 轴刻度的短线、标签和网格线。"""
    ticks = ax.yaxis.get_major_ticks()
    if not ticks:
        return
    tick = ticks[tick_index]
    tick.tick1line.set_visible(False)
    tick.tick2line.set_visible(False)
    tick.label1.set_visible(False)
    tick.label2.set_visible(False)
    tick.gridline.set_visible(False)


def fit_jc(sizes_um, ic_values, junction_shape: str) -> JcFitResult:
    """拟合临界电流密度 Jc 和实际加工尺寸偏差。

    该函数同时执行两种拟合：

    - ``sqrt_fit``：在 ``sqrt(Ic) = k * d + b`` 空间做直线拟合，再反推 Jc 和 delta。
    - ``ic_fit``：在 ``Ic = Jc * shape_factor * (d + delta)^2`` 空间直接拟合二次模型。

    Args:
        sizes_um: 设计结尺寸，单位为 um。
        ic_values: 实验 Ic，单位固定为 A。
        junction_shape: 结形状。支持 ``square`` 和 ``circle``。

    Returns:
        JcFitResult: 同时包含 ``sqrt_fit`` 和 ``ic_fit`` 的结构化结果对象。

    Raises:
        ValueError: 输入数据非法或拟合无法得到有效结果时抛出。
    """
    sizes, ic = _prepare_fit_data(sizes_um, ic_values)
    shape_factor = _shape_factor(junction_shape)

    sqrt_fit = _fit_sqrt_space(sizes, ic, shape_factor)
    ic_fit = _fit_ic_space(sizes, ic, shape_factor, sqrt_fit)

    return JcFitResult(
        sqrt_fit=sqrt_fit,
        ic_fit=ic_fit,
        junction_shape=junction_shape.lower().strip(),
        shape_factor=shape_factor,
    )


def plot_jc_fit(
    sizes_um,
    ic_values,
    fit_result: JcFitResult,
    title: Optional[str] = None,
    save_path: Optional[str] = None,
    show: bool = True,
):
    """绘制 Jc 拟合结果。

    图像包含上下两个子图，共用结尺寸横坐标。上图显示 Ic 实验数据和
    ``ic_fit`` 二次模型曲线；下图显示 ``sqrt(Ic)`` 实验数据和
    ``sqrt_fit`` 直线拟合曲线。下方子图的上方和下方都会显示同一套 x 轴刻度。

    Args:
        sizes_um: 设计结尺寸，单位为 um。
        ic_values: 实验 Ic，单位固定为 A。
        fit_result: ``fit_jc`` 返回的拟合结果。
        title: 可选图标题。
        save_path: 可选 PNG 保存路径。
        show: 是否调用 ``plt.show()`` 展示图像。批量测试或 Web 端可传入 ``False``。

    Returns:
        matplotlib.figure.Figure: 生成的 Matplotlib 图像对象。
    """
    sizes, ic = _prepare_fit_data(sizes_um, ic_values)
    sort_idx = np.argsort(sizes)
    sizes_sorted = sizes[sort_idx]
    ic_sorted = ic[sort_idx]
    x_fit = np.linspace(float(np.min(sizes_sorted)), float(np.max(sizes_sorted)), 300)

    ic_space_fit = _predict_ic(
        x_fit,
        fit_result.ic_fit.jc_a_per_um2,
        fit_result.ic_fit.delta_um,
        fit_result.shape_factor,
    )
    sqrt_space_fit = _predict_ic(
        x_fit,
        fit_result.sqrt_fit.jc_a_per_um2,
        fit_result.sqrt_fit.delta_um,
        fit_result.shape_factor,
    )

    ic_suffix, ic_multiplier = number_suffix(max(float(np.max(ic_sorted)), float(np.max(ic_space_fit)), float(np.max(sqrt_space_fit))))
    ic_plot = ic_sorted / ic_multiplier
    ic_space_fit_plot = ic_space_fit / ic_multiplier
    sqrt_ic_plot = np.sqrt(ic_plot)
    sqrt_space_fit_plot = np.sqrt(sqrt_space_fit / ic_multiplier)

    fig, (ax_ic, ax_sqrt) = plt.subplots(2, 1, figsize=(7, 6), sharex=True)

    ax_ic.plot(sizes_sorted, ic_plot, "o", color="#001f5b", label="data")
    ax_ic.plot(
        x_fit,
        ic_space_fit_plot,
        "-",
        color="#cc0000",
        label=_format_jc_legend("Ic fit", fit_result.ic_fit),
    )
    ax_ic.set_ylabel(f"Ic ({ic_suffix}A)")
    ax_ic.grid(True, linestyle="--", alpha=0.5)
    ax_ic.legend()
    ax_ic.tick_params(axis="x", top=True, labeltop=True, bottom=False, labelbottom=False)

    ax_sqrt.plot(sizes_sorted, sqrt_ic_plot, "o", color="#001f5b", label="data")
    ax_sqrt.plot(
        x_fit,
        sqrt_space_fit_plot,
        "-",
        color="#ff6b00",
        label=_format_jc_legend("sqrt fit", fit_result.sqrt_fit),
    )
    ax_sqrt.set_xlabel("Junction size (um)")
    ax_sqrt.set_ylabel(rf"$\sqrt{{Ic\ (\mathrm{{{ic_suffix}A}})}}$")
    ax_sqrt.grid(True, linestyle="--", alpha=0.5)
    ax_sqrt.legend()
    ax_sqrt.tick_params(axis="x", top=False, labeltop=False, bottom=True, labelbottom=True)

    sqrt_ticks = ax_sqrt.get_yticks()
    ax_sqrt.set_yticks(sqrt_ticks)
    sqrt_tick_labels = [_format_sqrt_tick(float(tick)) for tick in sqrt_ticks]
    if sqrt_tick_labels:
        sqrt_tick_labels[-1] = ""
    ax_sqrt.set_yticklabels(sqrt_tick_labels)

    ic_ticks = ax_ic.get_yticks()
    ax_ic.set_yticks(ic_ticks)
    ic_tick_labels = [f"{tick:g}" for tick in ic_ticks]
    if ic_tick_labels:
        ic_tick_labels[0] = ""
    ax_ic.set_yticklabels(ic_tick_labels)
    _hide_y_tick(ax_ic, 0)
    _hide_y_tick(ax_sqrt, -1)

    if title:
        fig.suptitle(title)
    fig.tight_layout()
    fig.subplots_adjust(hspace=0)

    if save_path:
        path = Path(save_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        fig.savefig(path, dpi=150)

    if show:
        plt.show()

    return fig
