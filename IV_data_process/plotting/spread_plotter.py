# -*- coding: utf-8 -*-
import os
import numpy as np
import matplotlib.pyplot as plt
from .utils import number_suffix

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
    #Ic_array = Ic_array / Ic_multiplier
    plt.xticks(Ic_array, [f'{Ic/Ic_multiplier:.5g}' for Ic in Ic_array])
    plt.xlim(Ic_array[0] - bin_width, Ic_array[-1] + bin_width)

    # 添加标题和轴标签
    plt.title(filename+f' 预估V_g={Vg_optimal*1e3:.3f}mV', fontsize=14)
    plt.xlabel("Ic(" + Ic_suffix + "A)", fontsize=12)
    plt.ylabel(f"结的数目(共{num_JJ}个)", fontsize=12)
    if len(Ic_array) > 15:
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
