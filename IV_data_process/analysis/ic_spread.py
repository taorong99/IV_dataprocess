import numpy as np
from scipy.optimize import minimize
from .vg import get_Vg_func

def get_Ic_spread_func(curve_type: str, segms: list, V_g: float, sigma: float=0.02, print_info: bool=False) -> tuple[np.ndarray, list, float, int]:
    """计算结阵 (JJa) 中各串联约瑟夫森结的Ic分布.

    此分析专门针对结阵 (JJa) 取第一段正向扫描数据, 寻找差分电压发生跳跃, 且单次增加跳跃大于Vg/3的区间, 提取此范围作为 V_diff, 并引入最优化算法拟合各个梯度跳带间距 (Vg的整数倍). 
    优化的原理是改变Vg的值, 使得V_diff中每个数与Vg的整数倍的误差最小, 从而得到一个更精确的单步能带特征电压 Vg_optimal.
    最后根据优化后的Vg_optimal, 将每个跳跃的电压差值除以Vg_optimal并四舍五入, 得到每个跳跃对应的结数量, 进而得到整个阵列中结的总数量分布.
    如果curve_type不是'JJa', 则返回([],[],V_g, 1or0)

    Args:
        curve_type (str): 结类型（目标函数由于具有针对性仅处理 'JJa' 数据, 其余则跳出）.
        segms (list[dict]): 数据分类四个分段的截取数据组.
        V_g (float): 单个结的能隙电压.
        sigma (float, optional): 拟合推断过程允许的最优搜索区间振幅率. 即优化算法种Vg可以取值的范围是V_g * (1 - sigma)到V_g * (1 + sigma). Defaults to 0.02 (2%).
        print_info (bool, optional): 是否打印程序运行信息. Defaults to False.

    Returns:
        tuple[np.ndarray, list, float, int]: 包含分布细节信息的多元组：
            - Ic_array (np.ndarray): Ic的可能取值数组, 对应于每个跳跃点的电流值.
            - counts (list): Ic_array中每个电流值对应的结数量列表.
            - Vg_optimal (float): 优化后的Vg.
            - num_JJ (int): 结总数量.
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
    
    actual_Vg, _ = get_Vg_func(curve_type, segms)
    # # 连续3个点小于V_g/3才有效, 是否要考虑绝对值防止负阻?
    # maxarg = len(V_diff) - 1
    # for n in range(minarg, len(V_diff) - 3):
    #     if V_diff[n] < V_g / 3 and V_diff[n + 1] < V_g / 3 and V_diff[n + 2] < V_g / 3 and abs(V[n] - actual_Vg) < actual_Vg / 4:
    #         maxarg = n
    #         break 

    # if actual_Vg != 0.0:
    #     Vg_index = int(np.argmin(abs(V - actual_Vg)))
    #     if maxarg > Vg_index:
    #         maxarg = Vg_index

    # 用回滞段电压判断结阵跳变区间的终点。回滞段和上升段连续3个点的电压差值小于V_g或者actual_Vg/40，则认为是跳变区间的终点。
    # 多数实验里上升段和回滞段的电流点相同, 但这里仍用线性插值, 兼容两段扫描电流点不完全一致的情况。

    maxarg = len(V_diff) - 1
    if len(segms) > 1:
        I_hyst = np.asarray(segms[1]['I'])
        V_hyst = np.asarray(segms[1]['V'])
        if len(I_hyst) >= 2 and len(V_hyst) >= 2:
            sort_index = np.argsort(I_hyst)
            I_hyst_sorted = I_hyst[sort_index]
            V_hyst_sorted = V_hyst[sort_index]
            I_hyst_unique, unique_index = np.unique(I_hyst_sorted, return_index=True)
            V_hyst_unique = V_hyst_sorted[unique_index]

            if len(I_hyst_unique) >= 2:
                V_hyst_interp = np.interp(I, I_hyst_unique, V_hyst_unique, left=np.nan, right=np.nan)
                V_to_hyst_diff = np.abs(V - V_hyst_interp)
                for n in range(minarg, len(V_to_hyst_diff) - 2):
                    if np.all(V_to_hyst_diff[n:n + 3] < V_g) or np.all(V_to_hyst_diff[n:n + 3] < actual_Vg / 40):
                        maxarg = n
                        break
            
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
        print(f'Ic 为{np.array(Ic_array) * 1000.0}mA的结的数目分别{counts}, 共{num_JJ}个结.')
        print(f'电压差{np.diff(V[minarg:maxarg + 1]) * 1000.0}mV')
        
    return Ic_array, counts.tolist(), float(Vg_optimal), num_JJ
