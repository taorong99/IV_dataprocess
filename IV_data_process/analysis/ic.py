import numpy as np

def get_phi_halfpi(I: np.ndarray, V: np.ndarray, curve_type: str) -> list:
    """
    计算IV曲线中转角接近90度的点的电流值. 这里的IV曲线只能是一段, 或者说是单向的.

    Parameters:
        I(np.ndarray): 电流数据.
        V(np.ndarray): 电压数据.

    Returns:
        index_and_phi(list): 一个列表, 第一个元素是转角接近90度的点的索引, 第二个元素是该点的转角值(单位:弧度).
    """
    I = abs(I)
    V = abs(V)
    V_diff = abs(np.diff(V))
    if curve_type == 'JJa':
        I_diff = abs(np.diff(I)) #* 1000.0
    else:
        I_diff = abs(np.diff(I))
    R_diff = V_diff / (I_diff + 1e-09) + 1e-09
    R_0 = abs(V / (I + 1e-09)) + 1e-09
    phi = np.pi + np.arctan(1 / R_diff) - np.arctan(1 / R_0[0:-1])
    # phi = (phi + np.pi) % (2 * np.pi) - np.pi # 如果起始点的抖动，正好让phi到pi/2+2pi, 就会有问题
    phi_diff90 = abs(abs(phi - np.pi / 2))
    index_halfpi = np.argmin(phi_diff90)
    return [index_halfpi, phi[index_halfpi]]

def get_Ic_func(curve_type: str, I_data: np.ndarray, V_data: np.ndarray, n_convolve: int, segms: list, Ic_ests: list = [None, None]) -> tuple[float, float]:
    if n_convolve < 1:
        n_convolve = 1

    if curve_type == 'R':
        return 0.0, 0.0
        
    IV_segments = segms
    Ic_seg = np.array([0.0, 0.0, -0.0, -0.0])
    phi_seg = Ic_seg.copy()
    
    for n, seg in enumerate(IV_segments):
        if n == 1 or n == 3: # 回滞段的数据提取Ic需要根据曲线类型决定
            if curve_type == 'JJu' or curve_type == 'JJa': # 本征结Ic回滞段无法提取
                Ic_seg[n] = Ic_seg[n - 1]
                phi_seg[n] = phi_seg[n - 1]
                continue
            if curve_type == 'JJo' or curve_type == 'JJs': # 需要通过计算回滞电压避免临界阻尼的情况
                I_hyst = np.asarray(seg['I'])
                V_hyst = np.asarray(seg['V'])
                I_sweep = np.asarray(IV_segments[n - 1]['I'])
                V_sweep = np.asarray(IV_segments[n - 1]['V'])
                if len(I_hyst) >= 2 and len(V_hyst) >= 2 and len(I_sweep) > 0:
                    sort_index = np.argsort(I_hyst)
                    I_hyst_sorted = I_hyst[sort_index]
                    V_hyst_sorted = V_hyst[sort_index]
                    I_hyst_unique, unique_index = np.unique(I_hyst_sorted, return_index=True) 
                    V_hyst_unique = V_hyst_sorted[unique_index]
                    if len(I_hyst_unique) >= 2: #线性插值计算回滞电压
                        V_hyst_interp = np.interp(I_sweep, I_hyst_unique, V_hyst_unique, left=np.nan, right=np.nan)
                        V_hyst_diff = np.abs(V_sweep - V_hyst_interp)
                        V_hyst_diff = V_hyst_diff[np.isfinite(V_hyst_diff)]
                        if np.count_nonzero(V_hyst_diff > 0.5e-3) >= 2: # 超过0.5mV的点超过2个, 认为是临界阻尼
                            Ic_seg[n] = Ic_seg[n - 1]
                            phi_seg[n] = phi_seg[n - 1]
                            continue
        I, V = (seg['I'], seg['V'])
        if len(I) <= 2:
            continue
        I, V = zip(*sorted(zip(I, V), key=lambda x: abs(x[0])))
        I, V = (np.array(I), np.array(V))
        I_norm, V_norm = (abs(I).max(), abs(V).max())
        I = I / I_norm
        V = V / V_norm
        
        if n_convolve > 1:
            V = np.convolve(V, np.ones(n_convolve) / n_convolve, mode='same')
            index_convo = int(np.ceil(n_convolve / 2))
            I = I[index_convo - 1:-(index_convo - 1)].copy()
            V = V[index_convo - 1:-(index_convo - 1)].copy()
            
        if (n == 0 or n == 1) and Ic_ests[0] is not None:
            mask = (I > Ic_ests[0] * 0.85 / I_norm) & (I < Ic_ests[0] * 1.15 / I_norm)
            if len(I[mask]) < 3:
                mask = np.argsort(abs(I - Ic_ests[0] / I_norm))[:3]
                mask = np.sort(mask)
            V = V[mask]
            I = I[mask]
        elif (n == 2 or n == 3) and Ic_ests[1] is not None:
            mask = (I < Ic_ests[1] * 0.85 / I_norm) & (I > Ic_ests[1] * 1.15 / I_norm)
            if len(I[mask]) < 3:
                mask = np.argsort(abs(I - Ic_ests[1] / I_norm))[:3]
                mask = np.sort(mask)
            V = V[mask]
            I = I[mask]
            
        index_halfpi, phi_seg[n] = get_phi_halfpi(I, V, curve_type)
        
        if curve_type == 'JJo' or curve_type == 'JJs':
            for m in range(10):
                I_above_Ic = I[index_halfpi + 1:]
                V_above_Ic = V[index_halfpi + 1:]
                for i in range(len(I_above_Ic) - 1):
                    index_halfpi1 = 0
                    if abs(V_above_Ic[i]) < abs(V[index_halfpi + 1]) and abs(V_above_Ic[i + 1]) < abs(V[index_halfpi + 1]):
                        index_halfpi1, _, _ = get_phi_halfpi(I_above_Ic, V_above_Ic, curve_type) if False else (get_phi_halfpi(I_above_Ic, V_above_Ic, curve_type)[0], get_phi_halfpi(I_above_Ic, V_above_Ic, curve_type)[1], None) # logic cleanup
                        index_halfpi1, phi_seg[n] = get_phi_halfpi(I_above_Ic, V_above_Ic, curve_type)
                        index_halfpi = index_halfpi + 1 + index_halfpi1
                        break
                if index_halfpi1 == 0:
                    if m > 0:
                        print(f"Recalculate Ic for JJo. Seg number: {n}, iteration times: {m}")
                    break
        Ic_seg[n] = I[index_halfpi] * I_norm

    Ic_fitp = float(Ic_seg[np.argmin([abs(phi_seg[0] - np.pi / 2), abs(phi_seg[1] - np.pi / 2)])])
    Ic_fitm = float(Ic_seg[2 + np.argmin([abs(phi_seg[2] - np.pi / 2), abs(phi_seg[3] - np.pi / 2)])])

    return Ic_fitp, Ic_fitm


def get_Ic_list_func(curve_type: str, segms: list, Ic_fitp: float, Ic_fitm: float, Ic_interval: float = 5e-05) -> tuple[list, list]:
    # 先将Ic_fitp和Ic_fitm作为Ic_list的第一个元素
    Ic_listp = [Ic_fitp]
    Ic_listm = [Ic_fitm]
    I_p, V_p = (segms[0]['I'], segms[0]['V'])
    I_m, V_m = (segms[2]['I'], segms[2]['V'])
    index_eff_p = np.where(np.abs(np.diff(I_p)) > 1e-09)[0]
    # 用于寻找Ic_list的IV数据
    I_p, V_p = (I_p[index_eff_p], V_p[index_eff_p])
    index_eff_m = np.where(np.abs(np.diff(I_m)) > 1e-09)[0]
    I_m, V_m = (I_m[index_eff_m], V_m[index_eff_m])
    
    if len(I_p) == 0 or len(V_p) == 0 or len(I_m) == 0 or len(V_m) == 0:
        return sorted(Ic_listp), sorted(Ic_listm)

    # 找到差分电阻最大的两个点对应的电流值较大者, 作为Ic_list的极限值
    I_p_norm, V_p_norm = (abs(I_p).max(), abs(V_p).max())
    I_m_norm, V_m_norm = (abs(I_m).max(), abs(V_m).max())
    R_p, R_m = (np.diff(V_p) / np.diff(I_p), np.diff(V_m) / np.diff(I_m))
    
    Ic_listp_limit = max(I_p[np.argsort(abs(R_p))[-2:]])
    Ic_listm_limit = min(I_m[np.argsort(abs(R_m))[-2:]])

    # Ic无效区间, 即不在此区间内寻找Ic_list.
    invalid_intervals_p = [[0, Ic_fitp + Ic_interval / 2], [Ic_listp_limit + Ic_interval / 2, max(I_p)]]
    invalid_intervals_m = [[Ic_fitm - Ic_interval / 2, 0], [min(I_m), Ic_listm_limit - Ic_interval / 2]]

    def find_max_continuous_interval(I: np.ndarray, valid_mask: list):
        """
        发现I有效数据中的最大连续区间, 返回该区间范围以及起始和结束索引
        """
        valid_indices = np.where(valid_mask)[0] # 有效数据的索引
        if len(valid_indices) == 0:
            return 0.0, 0, 0
        # 找到不连续点(索引差大于1的位置)
        diff = np.diff(valid_indices)
        break_points = np.where(diff > 1)[0]
        # 将索引分割成连续区间
        intervals = []
        start_idx = valid_indices[0] 
        for i, break_point in enumerate(break_points):
            end_idx = valid_indices[break_point] # 当前连续区间的结束索引
            intervals.append((start_idx, end_idx))
            start_idx = valid_indices[break_point + 1] # 下一个连续区间的起始索引
        intervals.append((start_idx, valid_indices[-1])) # 添加最后一个连续区间
        interval_lengths = [end - start + 1 for start, end in intervals] # 计算每个连续区间的长度
        max_len_idx = int(np.argmax(interval_lengths)) # 找到最大连续区间的索引
        # print(f"最大连续区间: {I[max_start_idx]} to {I[max_end_idx]}")
        max_start_idx, max_end_idx = intervals[max_len_idx]
        max_interval_range = abs(I[max_start_idx] - I[max_end_idx])
        return (max_interval_range, max_start_idx, max_end_idx)

    for n in range(20):
        valid_mask_p = np.ones(len(I_p), dtype=bool)
        valid_mask_m = np.ones(len(I_m), dtype=bool)
        for interval in invalid_intervals_p:
            valid_mask_p = valid_mask_p & ~((I_p >= interval[0]) & (I_p <= interval[1]))
        for interval in invalid_intervals_m:
            valid_mask_m = valid_mask_m & ~((I_m >= interval[0]) & (I_m <= interval[1]))
        
        # 有效数据区域
        I_p_valid, V_p_valid = (I_p[valid_mask_p], V_p[valid_mask_p])
        I_m_valid, V_m_valid = (I_m[valid_mask_m], V_m[valid_mask_m])

        # I最大连续区间长度小于0.6*Ic_interval, 则认为没有更多的Ic可以找到, 退出循环
        if len(I_p_valid) < 3 or len(I_m_valid) < 3:
            break
        if find_max_continuous_interval(I_p, valid_mask_p)[0] < 0.6 * Ic_interval:
            break
        if find_max_continuous_interval(I_m, valid_mask_m)[0] < 0.6 * Ic_interval:
            break

        index_halfpi_p, phi_p = get_phi_halfpi(I_p_valid / I_p_norm, V_p_valid / V_p_norm, curve_type)
        index_halfpi_m, phi_m = get_phi_halfpi(I_m_valid / I_m_norm, V_m_valid / V_m_norm, curve_type)

        # print(f'Iteration {n}: Ic_listp candidate: {I_p_valid[index_halfpi_p]}, phi: {phi_p}')
            # print(f'Iteration {n}: Ic_listm candidate: {I_m_valid[index_halfpi_m]}, phi: {phi_m}')

        # 将找到的Ic_list加入列表
        Ic_listp.append(I_p_valid[index_halfpi_p])
        Ic_listm.append(I_m_valid[index_halfpi_m])

        # 将找到的Ic_list加入无效区间
        invalid_intervals_p.append([I_p_valid[index_halfpi_p] - Ic_interval / 2, I_p_valid[index_halfpi_p] + Ic_interval / 2])
        invalid_intervals_m.append([I_m_valid[index_halfpi_m] - Ic_interval / 2, I_m_valid[index_halfpi_m] + Ic_interval / 2])
        
    # print(sorted(Ic_listp), sorted(Ic_listm))
    return sorted(Ic_listp), sorted(Ic_listm)
