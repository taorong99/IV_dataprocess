# -*- coding: utf-8 -*-
from __future__ import annotations

import os
import numpy as np
import matplotlib.pyplot as plt
from .utils import number_suffix


def _is_valid_vg(value: float | None) -> bool:
    """判断 Vg 提取结果是否可以用于绘图。"""
    return value is not None and np.isfinite(value) and value != 0.0


def _format_vg_label_part(name: str, value: float, multiplier: float, suffix: str) -> str:
    """按自适应电压单位格式化单个 Vg 图例文本。"""
    return f'{name}={value / multiplier:.2f} {suffix}V'


def _plot_vg_fit_lines(Vg_fitp: float | None, Vg_fitm: float | None, V_plot_multiplier: float, I_plot: np.ndarray):
    """使用 get_Vg() 的结果绘制正向/负向 Vg 参考线。"""
    vg_values = []
    label_items = []
    if _is_valid_vg(Vg_fitp):
        vg_values.append(Vg_fitp / V_plot_multiplier)
        label_items.append(('Vg+', Vg_fitp))
    if _is_valid_vg(Vg_fitm):
        vg_values.append(Vg_fitm / V_plot_multiplier)
        label_items.append(('Vg-', Vg_fitm))
    if not vg_values:
        return

    suffix, multiplier = number_suffix(max(abs(value) for _, value in label_items))
    label_parts = [
        _format_vg_label_part(name, value, multiplier, suffix)
        for name, value in label_items
    ]

    plt.vlines(
        vg_values,
        I_plot.min(),
        I_plot.max(),
        linestyles='-.',
        color='gray',
        label=', '.join(label_parts),
    )


def plot_IV_func(
    I_data: np.ndarray,
    V_data: np.ndarray,
    fit_result: np.ndarray,
    curve_type: str,
    filename: str,
    file_path: str,
    Rsg_p: float = None,
    Rsg_m: float = None,
    Vg_optimal: float = None,
    num_JJ: int = None,
    linestyle: str = None,
    Vg_fitp: float = None,
    Vg_fitm: float = None,
    save_fig: bool = False,
    V_sg: float = 2.0e-3,
    Isg_p: float | None = None,
    Isg_m: float | None = None,
    rsg_method: str = 'static',
):
    Ic_1, Ic_2, R_fitp, R_fitm, Vintcp_p, Vintcp_m = fit_result
    I, V = I_data, V_data

    # hline用来在图上画临界电流的水平线, 只画两段线, 而不是4段, 以免来回切换时虚线重合显示成了实线
    hline_p, hline_m = np.array((Ic_1, Ic_1)), np.array((Ic_2, Ic_2))
    V_hline_p, V_hline_m = np.array((V.max(), V[V>=0.0].min())), np.array((V.min(), V[V<=0.0].max()))

    I_plot_suffix, I_plot_multiplier = number_suffix(I.max())
    V_plot_suffix, V_plot_multiplier = number_suffix(V.max()*10)# *10是为了避免数值太大, 出现几百, 不方便图上显示.
    intercp_suffix, intercp_multiplier = number_suffix(Vintcp_p*10)

    #-----------------画图用数组-----------------#
    I_plot = I / I_plot_multiplier
    V_plot = V / V_plot_multiplier
    V_hlinep_plot = V_hline_p / V_plot_multiplier
    hlinep_plot = hline_p / I_plot_multiplier
    V_hlinem_plot = V_hline_m / V_plot_multiplier
    hlinem_plot = hline_m / I_plot_multiplier
    Ic1_plot = Ic_1 / I_plot_multiplier
    Ic2_plot = Ic_2 / I_plot_multiplier
    V_pfit = R_fitp * I + Vintcp_p
    V_pfit_plot = V_pfit / V_plot_multiplier
    intercp_plot = Vintcp_p / intercp_multiplier
    V_mfit = R_fitm * I + Vintcp_m
    V_mfit_plot = V_mfit / V_plot_multiplier
    intercm_plot = Vintcp_m / intercp_multiplier
    #-----------------画图用数组-----------------#

    plt.figure()
    # Ic拟合结果示意线
    if curve_type != 'R': 
        plt.plot(V_hlinep_plot*0.9, hlinep_plot, label=f'Ic={Ic1_plot:.4g} '+ I_plot_suffix + f'A, -Ic={Ic2_plot:.4g} '+ I_plot_suffix + 'A', linestyle='--', color='gray')
        plt.plot(V_hlinem_plot*0.9, hlinem_plot, linestyle='--', color='gray')
    
    # RN拟合线
    if curve_type == 'R':
        plt.plot(V_pfit_plot*1.1, I_plot*1.1, label=f'R={R_fitp:.5g} Ω, V_intercept={intercp_plot:.2f} '+ intercp_suffix + 'V', linestyle=':', color='gray')
    else: 
        plt.plot(V_pfit_plot, I_plot, label=f'R_+={R_fitp:.4g} Ω, V_intercept={intercp_plot:.2f} '+ intercp_suffix + 'V', linestyle=':', color='gray')
        plt.plot(V_mfit_plot, I_plot, label=f'R_-={R_fitm:.4g} Ω, V_intercept={intercm_plot:.2f} '+ intercp_suffix + 'V', linestyle=':', color='gray')
        if np.ptp(np.concatenate((V_pfit_plot, V_mfit_plot))) > np.ptp(V_plot): 
            # 拟合线V太大，缩小V轴显示范围
            V_plot_center = (V_plot.max() + V_plot.min()) / 2
            V_plot_half_range = np.ptp(V_plot) * 0.55
            plt.xlim(V_plot_center - V_plot_half_range, V_plot_center + V_plot_half_range)

    # Vg 和 Rsg 示意线
    if curve_type == 'JJu':
        _plot_vg_fit_lines(Vg_fitp, Vg_fitm, V_plot_multiplier, I_plot)
        valid_p = Rsg_p is not None and np.isfinite(Rsg_p) and Rsg_p != 0
        valid_m = Rsg_m is not None and np.isfinite(Rsg_m) and Rsg_m != 0
        Vintcp_sgp = Vintcp_sgm = 0.0
        if rsg_method == 'differential':
            valid_p = valid_p and Isg_p is not None and np.isfinite(Isg_p)
            valid_m = valid_m and Isg_m is not None and np.isfinite(Isg_m)
            if valid_p:
                Vintcp_sgp = V_sg - Rsg_p * Isg_p
                valid_p = np.isfinite(Vintcp_sgp)
            if valid_m:
                Vintcp_sgm = -V_sg - Rsg_m * Isg_m
                valid_m = np.isfinite(Vintcp_sgm)
        rsg_label = ', '.join(
            ([f'Rsg_p={Rsg_p:.1f} Ω'] if valid_p else []) +
            ([f'Rsg_m={Rsg_m:.1f} Ω'] if valid_m else [])
        )
        if valid_p:
            plt.plot(V[I>0]/V_plot_multiplier, (V[I>0]-Vintcp_sgp)/Rsg_p/I_plot_multiplier,
                     label=rsg_label, linestyle=':', color='black')
        if valid_m:
            plt.plot(V[I<0]/V_plot_multiplier, (V[I<0]-Vintcp_sgm)/Rsg_m/I_plot_multiplier,
                     label=None if valid_p else rsg_label, linestyle=':', color='black')
    elif curve_type == 'JJa':
        _plot_vg_fit_lines(Vg_fitp, Vg_fitm, V_plot_multiplier, I_plot)

    # 数据点,最后画以覆盖前面的辅助线
    if curve_type in ['R', 'JJo', 'JJs']:
        linestyle = 'o' if linestyle is None else linestyle
        plt.plot(V_plot, I_plot, linestyle, label='data', markersize=2)
    else:
        linestyle = '-' if linestyle is None else linestyle
        plt.plot(V_plot, I_plot, linestyle, label='data', markersize=2)

    plt.xlabel('V(' + V_plot_suffix + 'V)')
    plt.ylabel('I(' + I_plot_suffix + 'A)')
    plt.title(filename)
    plt.legend()
    plt.grid()
    if save_fig:
        figname = os.path.splitext(filename)[0] + '_fit.png'
        plt.savefig(file_path.replace(filename, figname))
    plt.show()
    return None
