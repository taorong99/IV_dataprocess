# -*- coding: utf-8 -*-
import os
import numpy as np
import matplotlib.pyplot as plt
from .utils import number_suffix


def _select_ic_spread_tick_indices(
    counts: list,
    full_display_limit: int = 40,
    target_tick_count: int = 30,
) -> np.ndarray:
    """选择 Ic spread 柱状图中需要显示横轴刻度的柱子索引。

    该函数只控制横轴刻度文字的显示密度，不改变实际绘制的柱子数量。
    当柱子总数不超过 `full_display_limit` 时，显示所有非零高度柱子的刻度。
    当柱子总数超过 `full_display_limit` 时，根据柱子总数和目标刻度数计算间隔，
    从最后一个柱子开始按间隔向前选择刻度。遇到高度为 0 的柱子时，
    会继续向前查找第一个非零高度柱子，并以找到的位置作为下一轮间隔的起点。

    Args:
        counts (list): 每个 Ic 柱子的高度，也就是该 Ic 对应的结数量。
        full_display_limit (int, optional): 不做稀疏处理时允许完整显示的最大柱子数量。
            默认为 40。
        target_tick_count (int, optional): 超过完整显示阈值后用于计算显示间隔的目标刻度数。
            默认为 30。

    Returns:
        np.ndarray: 按从小到大排序的柱子索引数组，用于决定哪些刻度显示文字。
    """
    counts_arr = np.asarray(counts)
    n_counts = len(counts_arr)
    if n_counts == 0:
        return np.array([], dtype=int)

    valid_indices = np.where(counts_arr > 0)[0]
    if len(valid_indices) == 0:
        return np.array([], dtype=int)
    if n_counts <= full_display_limit:
        return valid_indices

    if target_tick_count <= 0:
        return np.array([], dtype=int)
    step = max(1, int(np.floor(n_counts / target_tick_count + 0.5))) # 四舍五入，至少为1
    tick_indices = []
    tick_pos = n_counts - 1
    while tick_pos >= 0:
        while tick_pos >= 0 and counts_arr[tick_pos] <= 0:
            tick_pos -= 1
        if tick_pos < 0:
            break
        tick_indices.append(tick_pos)
        tick_pos -= step
    return np.sort(tick_indices).astype(int)


def plot_Ic_spread_func(
    Ic_array: np.ndarray,
    counts: list,
    Vg_optimal: float,
    num_JJ: int,
    filename: str,
    file_path: str,
    save_fig: bool = False
):
    bin_width = np.diff(Ic_array).mean()  # 平均宽度
    bins = np.append(Ic_array - bin_width / 2, Ic_array[-1] + bin_width / 2)  # 左右扩展

    plt.figure(figsize=(8, 5))
    plt.hist(Ic_array, bins=bins, weights=counts, edgecolor='black', alpha=0.7)

    # 改变x轴的刻度
    Ic_suffix, Ic_multiplier = number_suffix(Ic_array.max())
    tick_indices = _select_ic_spread_tick_indices(counts, full_display_limit=40, target_tick_count=30)
    tick_index_set = set(tick_indices.tolist())
    tick_labels = [
        f'{Ic/Ic_multiplier:.5g}' if n in tick_index_set else ''
        for n, Ic in enumerate(Ic_array)
    ]
    plt.xticks(
        Ic_array,
        tick_labels,
    )
    plt.xlim(Ic_array[0] - bin_width, Ic_array[-1] + bin_width)

    # 添加标题和轴标签
    plt.title(filename+f' 预估V_g={Vg_optimal*1e3:.3f}mV', fontsize=14)
    plt.xlabel("Ic(" + Ic_suffix + "A)", fontsize=12)
    plt.ylabel(f"结的数目(共{num_JJ}个)", fontsize=12)
    if len(Ic_array) > 30:
        plt.xticks(rotation=70)
    elif len(Ic_array) > 15:
        plt.xticks(rotation=45)

    # 显示网格
    plt.grid(axis='y', linestyle='--', alpha=0.7)

    if save_fig:
        figname = os.path.splitext(filename)[0] + '_Ic_spread.png'
        plt.savefig(file_path.replace(filename, figname))

    plt.show()

def plot_Ic_spread_JJs_func(
    I_data: np.ndarray,
    V_data: np.ndarray,
    Ic_listp: list,
    Ic_listm: list,
    filename: str,
    file_path: str,
    save_fig: bool = False
):
    I, V = I_data, V_data

    #data unit convert for plot
    I_plot_suffix, I_plot_multiplier = number_suffix(I.max())
    V_plot_suffix, V_plot_multiplier = number_suffix(V.max()*10)
    I_plot = I / I_plot_multiplier
    V_plot = V / V_plot_multiplier

    colors = plt.cm.viridis(np.linspace(0, 0.8, max(len(Ic_listp), len(Ic_listm))))
    # 左右两个子图, 分别画正负向的Ic分布
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 6))
    # 正向Ic分布
    ax1.plot(V_plot, I_plot, 'o', markersize=2, label='data')
    ax1.set_xlim(left=-V_plot.max()*0.3, right=V_plot.max()*1.1)
    for n, Ic in enumerate(Ic_listp):
        Ic_plot = Ic / I_plot_multiplier
        ax1.hlines(Ic_plot, -V_plot.max()*0.2, V_plot.max(), linestyles='dashed', color=colors[n], label=f'Ic={Ic/1e-6:.4g} uA')
        ax1.text(-V_plot.max()*0.29, Ic_plot, f'Ic={Ic/1e-6:.4g} uA', fontsize=10, color=colors[n])
    ax1.set_ylim(bottom=Ic_listp[0]/I_plot_multiplier*0.8, top=Ic_listp[-1]/I_plot_multiplier*1.1)
    ax1.set_title('Positive Ic Distribution')
    ax1.set_xlabel('V(' + V_plot_suffix + 'V)')
    ax1.set_ylabel('I(' + I_plot_suffix + 'A)')
    ax1.legend()
    ax1.grid()
    # 负向Ic分布
    ax2.plot(V_plot, I_plot, 'o', markersize=2, label='data')
    ax2.set_xlim(left=V_plot.min()*1.1, right=-V_plot.min()*0.3)
    for n, Ic in enumerate(Ic_listm[::-1]):
        Ic_plot = Ic / I_plot_multiplier
        ax2.hlines(Ic_plot, V_plot.min(), -V_plot.min()*0.2, linestyles='dashed', color=colors[n], label=f'-Ic={Ic/1e-6:.4g} uA')
        ax2.text(-V_plot.min()*0.21, Ic_plot, f'-Ic={Ic/1e-6:.4g} uA', fontsize=10, color=colors[n])
    ax2.set_ylim(bottom=Ic_listm[0]/I_plot_multiplier*1.1, top=Ic_listm[-1]/I_plot_multiplier*0.8)
    ax2.set_title('Negative Ic Distribution')
    ax2.set_xlabel('V(' + V_plot_suffix + 'V)')
    ax2.set_ylabel('I(' + I_plot_suffix + 'A)')
    ax2.legend()
    ax2.grid()
    plt.suptitle(filename)
    plt.tight_layout()
    if save_fig:
        figname = os.path.splitext(filename)[0] + '_Ic_spread_JJs.png'
        plt.savefig(file_path.replace(filename, figname))
    plt.show()
