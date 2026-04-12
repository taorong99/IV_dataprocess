# -*- coding: utf-8 -*-
import os
import numpy as np
import matplotlib.pyplot as plt
from .utils import number_suffix

def plot_IV_func(
    I_data: np.ndarray,
    V_data: np.ndarray,
    fit_result: np.ndarray,
    curve_type: str,
    V_g: float,
    filename: str,
    file_path: str,
    Rsg_p: float = None,
    Rsg_m: float = None,
    Vg_optimal: float = None,
    num_JJ: int = None,
    linestyle: str = None,
    save_fig: bool = False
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

    # V_g和Rsg示意线
    if curve_type == 'JJu':
        Vg_plot = [V_g/V_plot_multiplier, -V_g/V_plot_multiplier]
        if V.max() < V_g*0.75:
            Vg_plot.pop(0)
        if V.min() > -V_g*0.75:
            Vg_plot.pop(-1)
        plt.vlines((Vg_plot), I_plot.min(), I_plot.max(), linestyles='dashed', color='gray')
        try:
            plt.plot(V[I>0]/V_plot_multiplier, V[I>0]/Rsg_p/I_plot_multiplier, label=f'Rsg_p={Rsg_p:.1f} Ω, Rsg_m={Rsg_m:.1f} Ω', linestyle=':', color='black')
            plt.plot(V[I<0]/V_plot_multiplier, V[I<0]/Rsg_m/I_plot_multiplier, linestyle=':', color='black')
        except:
            print('Rsg plot error')
    elif curve_type == 'JJa':
        plt.vlines((Vg_optimal*num_JJ/V_plot_multiplier, -Vg_optimal*num_JJ/V_plot_multiplier), I_plot.min(), I_plot.max(), linestyles='dashed', color='gray')

    # 数据点,最后画以覆盖前面的辅助线
    if curve_type in ['R', 'JJo', 'JJs']:
        linestyle = 'o' if linestyle is None else linestyle
        plt.plot(V_plot, I_plot, linestyle, label='data', markersize=2)
    else:
        linestyle = '-' if linestyle is None else linestyle
        plt.plot(V_plot, I_plot, linestyle, label='data', markersize=2)
        plt.vlines(V_g, I.min(), I.max(), linestyles='dashed', color='gray')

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
