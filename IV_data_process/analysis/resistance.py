import numpy as np
from scipy.stats import linregress

def fit_R_func(curve_type: str, I: np.ndarray, V: np.ndarray, V_g: float, 
               Ic_listp: list = None, Ic_listm: list = None, 
               Ic_fitp: float = 0.0, Ic_fitm: float = 0.0, 
               num_JJ: int = 1) -> tuple[float, float, float, float]:
    """对已分类的 IV 曲线执行等效电阻线性拟合.
    - 对于 'R' 类型: 基于曲线两端数据, 使用整体相关进行大范围回归.
    - 对于 'JJu': 提取绝对电压大于 1.1 * Vg 的后端区域, 避免能隙非线性区域影响.
    - 对于 'JJo': 基于预提取的Ic_fit, 截取I>Ic后半段数据.
    - 对于 'JJs': 按照最大Ic后半段数据进行拟合.
    - 对于 'JJa': 基于大于 `1.1 * num_JJ * V_g`的后半段数据进行拟合.
    所有情况均依靠 scipy.stats.linregress 来分离双象限和其与横轴/纵轴截距.

    Args:
        curve_type (str): 预先判别分拣出的被分析曲线类别标签 ('R', 'JJu', 'JJo', 'JJa', 'JJs').
        I (np.ndarray): 用于计算拟合的电流数据.
        V (np.ndarray): 同源电压数据.
        V_g (float): 能隙电压.
        Ic_listp (list, optional): JJs的正向临界电流. Defaults to None.
        Ic_listm (list, optional): JJs的负向临界电流. Defaults to None.
        Ic_fitp (float, optional): 正向临界电流. Defaults to 0.0.
        Ic_fitm (float, optional): 负向临界电流. Defaults to 0.0.
        num_JJ (int, optional): JJa 型特有的结的数量. Defaults to 1.

    Returns:
        tuple[float, float, float, float]: 包括斜率(电阻)和偏移点的四元组（无效或异常拟合时默认回正为零值）:
            - R_fitp (float): 正向象限扫描的高阶回归等效电阻.
            - R_fitm (float): 负向象限扫描的高阶回归等效电阻.
            - Vintcp_p (float): 正向等效直线对向电压轴的推演截距.
            - Vintcp_m (float): 负向直线向电压轴的截距推演计算.
    """
    if Ic_listp is None: Ic_listp = []
    if Ic_listm is None: Ic_listm = []

    # For R type, fit the whole data
    if curve_type == 'R':
        try:
            slope, intercept, r_value, p_value, std_err = linregress(I, V)
            R_fitp, R_fitm = float(slope), float(slope)
            Vintcp_p, Vintcp_m = float(intercept), float(intercept)
            return R_fitp, R_fitm, Vintcp_p, Vintcp_m
        except Exception as e:
            print(e)
            print('R fitting error')
            return 0.0, 0.0, 0.0, 0.0
            
    # For non-R types
    V_data_fitp, I_data_fitp = np.array([]), np.array([])
    V_data_fitm, I_data_fitm = np.array([]), np.array([])
    
    #-------------筛选用于拟合的数据-------------#
    if curve_type == 'JJu':
        V_plimit = (1.1 * V_g + V.max()) * 0.5
        V_mlimit = (-1.1 * V_g + V.min()) * 0.5
        V_data_fitp, I_data_fitp = (V[V > V_plimit], I[V > V_plimit])
        V_data_fitm, I_data_fitm = (V[V < V_mlimit], I[V < V_mlimit])
    elif curve_type == 'JJs':
        max_p = max(Ic_listp) if len(Ic_listp) > 0 else 0.0
        min_m = min(Ic_listm) if len(Ic_listm) > 0 else 0.0
        I_vlimit_p = I[V < 0.9 * V_g * len(Ic_listp)]
        I_vlimit_m = I[V > -0.9 * V_g * len(Ic_listm)]
        I_plimit = (max_p + (I_vlimit_p.max() if len(I_vlimit_p) > 0 else 0.0)) * 0.5
        I_mlimit = (min_m + (I_vlimit_m.min() if len(I_vlimit_m) > 0 else 0.0)) * 0.5
        V_data_fitp, I_data_fitp = (V[I > I_plimit], I[I > I_plimit])
        V_data_fitm, I_data_fitm = (V[I < I_mlimit], I[I < I_mlimit])
    elif curve_type == 'JJo':
        I_vlimit_p = I[V < 0.9 * V_g]
        I_vlimit_m = I[V > -0.9 * V_g]
        I_plimit = (Ic_fitp + (I_vlimit_p.max() if len(I_vlimit_p) > 0 else 0.0)) * 0.5
        I_mlimit = (Ic_fitm + (I_vlimit_m.min() if len(I_vlimit_m) > 0 else 0.0)) * 0.5
        V_data_fitp, I_data_fitp = (V[I > I_plimit], I[I > I_plimit])
        V_data_fitm, I_data_fitm = (V[I < I_mlimit], I[I < I_mlimit])
    elif curve_type == 'JJa': 
        print(num_JJ)
        print(V_g)   
        print(V.max())       
        V_plimit = (1.1 * num_JJ * V_g + V.max()) * 0.5
        V_mlimit = (-1.1 * num_JJ * V_g + V.min()) * 0.5
        V_data_fitp, I_data_fitp = (V[V > V_plimit], I[V > V_plimit])
        V_data_fitm, I_data_fitm = (V[V < V_mlimit], I[V < V_mlimit])
    else:
        print('Warning: R fitting error, .Curve_type should be R, JJu, JJo or JJa.')
        return 0.0, 0.0, 0.0, 0.0
    #\-------------筛选用于拟合的数据\-------------#

    try:
        if len(I_data_fitp) > 3:
            R_fitp, Vintcp_p, _, _, _ = linregress(I_data_fitp, V_data_fitp)
        else:
            R_fitp, Vintcp_p = (0.0, 0.0)
        if len(I_data_fitm) > 3:
            R_fitm, Vintcp_m, _, _, _ = linregress(I_data_fitm, V_data_fitm)
        else:
            R_fitm, Vintcp_m = (0.0, 0.0)
    except Exception as e:
        print(e)
        print('R fitting error')
        R_fitp, R_fitm = (0.0, 0.0)
        Vintcp_p, Vintcp_m = (0.0, 0.0)
        
    return float(R_fitp), float(R_fitm), float(Vintcp_p), float(Vintcp_m)


def get_Rsg_func(curve_type: str, segms: list, V_sg: float = 2.0e-3,
                 rsg_method: str = "static", *, return_isg: bool = False) -> tuple:
    """提取 JJu 正负回扫支路的 Rsg，电压/电流单位为 V/A。

    static 在 ±V_sg 直接取点或两侧插值，计算 V/I。
    differential 取±V_sg左右最近点；精确命中时加入命中点，
    共两点或三点拟合 V = Rsg * I + b。
    Isg 为拟合线在V_sg处的电流，三点拟合时不强制穿过实测命中点。

    默认返回 (Rsg_p, V1_p, V2_p, Rsg_m, V1_m, V2_m) 六元组。
    return_isg=True 时附加 (Isg_p, Isg_m)，无效侧 Isg 为 None。
    """
    if rsg_method not in ("static", "differential"):
        raise ValueError(f"Unknown rsg_method: {rsg_method!r}")
    result, isg = [0.0] * 6, [None, None]
    if curve_type == 'JJu' and segms and len(segms) >= 4:
        for side, segment, target in ((0, segms[1], V_sg), (1, segms[3], -V_sg)):
            I, V = np.asarray(segment['I']), np.asarray(segment['V'])
            finite = np.isfinite(I) & np.isfinite(V)
            I, V = I[finite], V[finite]
            if len(I) < 2:
                continue
            with np.errstate(divide='ignore', invalid='ignore', over='ignore'):
                if rsg_method == 'static':
                    # 保留旧 static 的排序和插值行为。
                    order = np.argsort(V)
                    I, V = I[order], V[order]
                    exact = np.flatnonzero(V == target)
                    if len(exact):
                        first = second = exact[0]
                        current = I[first]
                    else:
                        lower, upper = np.flatnonzero(V < target), np.flatnonzero(V > target)
                        if not len(lower) or not len(upper):
                            continue
                        first, second = lower[-1], upper[0]
                        current = I[first] + (I[second] - I[first]) / (V[second] - V[first]) * (target - V[first])
                    resistance = target / current if current != 0 else np.nan
                else:
                    exact = np.flatnonzero(V == target)
                    lower, upper = np.flatnonzero(V < target), np.flatnonzero(V > target)
                    if not len(lower) or not len(upper):
                        continue
                    first = lower[np.argmax(V[lower])]
                    second = upper[np.argmin(V[upper])]
                    selected = [first, exact[0], second] if len(exact) else [first, second]
                    fit_i, fit_v = I[selected], V[selected]
                    if len(selected) == 2:
                        di, dv = fit_i[1] - fit_i[0], fit_v[1] - fit_v[0]
                        if di == 0 or not np.isfinite(di) or not np.isfinite(dv):
                            continue
                        resistance = dv / di
                        intercept = fit_v[0] - resistance * fit_i[0]
                    else:
                        if np.all(fit_i == fit_i[0]):
                            continue
                        resistance, intercept, _, _, _ = linregress(fit_i, fit_v)
                    current = ((target - intercept) / resistance if resistance != 0 else
                               np.mean(fit_i) if target == intercept else np.nan)
                if not np.isfinite(resistance) or not np.isfinite(current):
                    continue
            result[side * 3:side * 3 + 3] = [float(resistance), float(V[first]), float(V[second])]
            isg[side] = float(current)
    return tuple(result) + tuple(isg) if return_isg else tuple(result)
