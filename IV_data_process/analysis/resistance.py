import numpy as np
from scipy.stats import linregress

def fit_R_func(curve_type: str, I: np.ndarray, V: np.ndarray, V_g: float, 
               Ic_listp: list = None, Ic_listm: list = None, 
               Ic_fitp: float = 0.0, Ic_fitm: float = 0.0, 
               num_JJ: int = 1) -> tuple[float, float, float, float]:
    """
    对IV曲线进行R拟合, 得到Rp和Rm. 对于'R'类型的IV曲线, Rp和Rm相等, 都是根据全局数据拟合的, 并不是正方向分段. 对于'JJu', 筛选V>1.1*Vg的后半段数据进行拟合. 对于'JJo', 筛选I>Ic的后半段数据进行拟合. 对于'JJs', 筛选I>Ic_max的后半段数据进行拟合.

    Returns:
        (R_fitp, R_fitm, Vintcp_p, Vintcp_m): Rp, Rm, Vp, Vm.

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


def get_Rsg_func(curve_type: str, segms: list, V_sg: float) -> tuple[float, float, float, float, float, float]:
    """
    根据JJu类型曲线的回滞段, 得到subgap电阻的Rsg_p和Rsg_m.
    Rsg_p和Rsg_m是在V=±V_sg处的电阻值.
    如果V_sg正好在数据中, 则直接取该点的I值计算Rsg = V_sg/I.
    如果V_sg不在数据中, 则取V_sg左右两个点, 并作线性插值得到I_sg. 计算Rsg = V_sg/I_sg.

    Returns:
        tuple (float, float, float, float, float, float):
        Rsg_p, V1_p, V2_p, Rsg_m, V1_m, V2_m.
        分别是正负向的subgap电阻和选取电压点的值.
    """
    if curve_type != 'JJu' or not segms:
        return (0.0, 0.0, 0.0, 0.0, 0.0, 0.0)
        
    Ip, Vp = (segms[1]['I'], segms[1]['V'])
    Im, Vm = (segms[3]['I'], segms[3]['V'])
    Ip, Vp = (Ip[np.argsort(Vp)], Vp[np.argsort(Vp)])
    Im, Vm = (Im[np.argsort(Vm)], Vm[np.argsort(Vm)])
    Rsg_result = [0.0] * 6
    
    for n, I, V, target_V in zip([0, 1], [Ip, Im], [Vp, Vm], [V_sg, -V_sg]):
        if len(I) < 2:
            continue
        if target_V in V:
            I_val = I[V == target_V][0]
            V1, V2 = (target_V, target_V)
        else:
            lt_idx = np.where(V < target_V)[0]
            gt_idx = np.where(V > target_V)[0]
            if len(lt_idx) == 0 or len(gt_idx) == 0:
                continue
            l_index, u_index = (lt_idx[-1], gt_idx[0])
            I1, I2 = (I[l_index], I[u_index])
            V1, V2 = (V[l_index], V[u_index])
            I_val = I1 + (I2 - I1) / (V2 - V1) * (target_V - V1) if V2 != V1 else I1
        Rsg = target_V / I_val if I_val != 0 else 0.0
        Rsg_result[n * 3] = float(Rsg)
        Rsg_result[n * 3 + 1] = float(V1)
        Rsg_result[n * 3 + 2] = float(V2)
        
    return tuple(Rsg_result)
