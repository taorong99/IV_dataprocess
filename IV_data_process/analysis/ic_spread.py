import numpy as np
from scipy.optimize import minimize
from .vg import get_Vg_func

def get_Ic_spread_func(curve_type: str, segms: list, V_g: float, sigma: float=0.02, print_info: bool=False) -> tuple[np.ndarray, list, float, int]:
    """
    根据JJa的数据, 计算Ic的分布.
    会选取V的差分大于self.V_g/3的区间, 并根据这个区间的V_diff进行优化, 得到最优的Vg_optimal.
    优化的原理是改变Vg, 计算V_diff中每个数与Vg的整数倍的误差, 使得误差最小. 
    误差最小的Vg即为优化后的Vg_optimal. 
    再根据Vg_optimal, 计算每个Ic对应的结数量.
    如果curve_type不是JJa, 则返回([], [], self.V_g).

    Args:
        sigma(float): 优化Vg时的搜索范围, 默认为0.1. 即Vg的取值范围为self.V_g*(1-sigma)到self.V_g*(1+sigma).
        print_info(bool): 是否打印程序运行信息, 默认为False.

    Returns:
        tuple(np.ndarray, list, float): 分别对应Ic_array, counts, Vg_optimal. 即Ic的可能取值, 每个Ic对应的结数量, 优化后的Vg取值.
    """   
    if curve_type != 'JJa':
        num_JJ = 0 if curve_type == 'R' else 1
        return (np.array([]), [], V_g, num_JJ)

    def error_function(Vg: float, V_diff: list) -> float:
        """
        误差函数: 计算V_diff中每个数与Vg的整数倍的误差. 
        该函数用于scipy.optimize.minimize函数, 求解误差最小的Vg, 即优化后的Vg_opt.
        还需要讨论residuals是直接取mod, 还是mod/count. 
        目前看mod/count在结数量多时会特别小.

        Args:
            Vg(float): 预设的gap电压.
            V_diff(list): 电压差值列表. 每个元素是实验上测到的一个电压差值.

        Returns:
            tuple(float): 误差值. 即V_diff中每个数与Vg的整数倍的误差的绝对值之和.

        """
        mod = abs(np.round(V_diff / Vg) - V_diff / Vg)
        residuals = np.sum(mod)
        return float(residuals)

    # 从IV数据中获取V_diff
    V = segms[0]['V']
    I = segms[0]['I']
    V_diff = np.diff(V)
    
    minargs = np.argwhere(V_diff > V_g / 3)
    if len(minargs) == 0:
        return (np.array([]), [], V_g, 1)
    minarg = minargs[0][0]
    
    actual_Vg = get_Vg_func(curve_type, segms)
    # 连续3个点小于V_g/3才有效, 是否要考虑绝对值防止负阻?
    maxarg = len(V_diff) - 1
    for n in range(minarg, len(V_diff) - 3):
        if V_diff[n] < V_g / 3 and V_diff[n + 1] < V_g / 3 and V_diff[n + 2] < V_g / 3 and abs(V[n] - actual_Vg) < actual_Vg / 4:
            maxarg = n
            break 

    if actual_Vg != 0.0:
        Vg_index = int(np.argmin(abs(V - actual_Vg)))
        if maxarg > Vg_index:
            maxarg = Vg_index
            
    V_diff_arr = np.diff(V[minarg:maxarg + 1]).flatten()
    if len(V_diff_arr) == 0:
        return (np.array([]), [], V_g, 1)
      
    result = minimize(error_function, x0=V_g, args=V_diff_arr, bounds=[(V_g * (1 - sigma), V_g * (1 + sigma))])
    Vg_optimal = result.x[0]
    counts = np.array([round(v / Vg_optimal) for v in V_diff_arr]) # 每个Ic对应的结数量
    Ic_array = I[minarg:maxarg].flatten() # Ic的可能取值
    
    num_JJ = int(np.sum(counts))
    
    if print_info:
        print(f'优化后的V_g为: {Vg_optimal * 1000.0:.3f}mV, 搜索范围为：{V_g * (1 - sigma) * 1000.0:.4f}-{V_g * (1 + sigma) * 1000.0:.4f}mV')
        print(f'Ic 为{np.array(Ic_array) * 1000.0}mA的结的数目分别{counts}, 共{num_JJ}个结。')
        print(f'电压差{np.diff(V[minarg:maxarg + 1]) * 1000.0}mV')
        
    return Ic_array, counts.tolist(), float(Vg_optimal), num_JJ
