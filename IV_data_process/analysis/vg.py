import numpy as np

def get_Vg_func(curve_type: str, segms: list) -> tuple[float, float]:
    """提取结的正向/负向能隙电压Vg, 专门针对有回滞现象的特定结类型 (JJu或JJa).

    此函数通过输入曲线的分类和划分好的四段IV曲线, 重点分析正向和负向回滞段.
    计算这段电压和电流的差分电阻(dV/dI), 通过过滤极端的异常点(使用标准差进行粗略筛选), 找到导致极值差分电阻(即开启和闭合突变点)所对应的电压进而确定实际 Vg.

    Args:
        curve_type (str): 结的类型, 必须为 'JJu' (欠阻尼结) 或 'JJa' (结阵), 否则默认直接返回 (0.0, 0.0).
        segms (list of dict): 包含4个分段数据的字典列表(键包含 'I', 'V').
            索引 1 代表正向回滞段, 索引 3 代表负向回滞段.

    Returns:
        tuple[float, float]: `(Vg_fitp, Vg_fitm)`, 单位 V. 如果某一侧无法提取, 对应值为 0.0.
    """
    if curve_type not in ('JJu', 'JJa'):
        return 0.0, 0.0
    if not segms:
        return 0.0, 0.0

    IV_segments = segms
    Vg_fitp = 0.0
    Vg_fitm = 0.0

    if len(IV_segments) > 1:
        I_hyst = IV_segments[1]['I'] # 正向回滞段的I数据
        V_hyst = IV_segments[1]['V'] # 正向回滞段的V数据
    else:
        I_hyst = []
        V_hyst = []

    if len(I_hyst) >= 2 and len(V_hyst) >= 2:
        I_diff = np.diff(I_hyst)
        V_diff = np.diff(V_hyst)
        R_diff = V_diff / (I_diff + 1e-09) + 1e-09
        R_diff[np.abs(R_diff - np.median(R_diff)) > 3 * np.std(R_diff)] = np.nan
        trim_count = len(R_diff) // 8
        if trim_count > 0:
            R_diff[-trim_count:] = np.nan
            R_diff[:trim_count] = np.nan
        if not np.all(np.isnan(R_diff)):
            Vg_fitp = float(V_hyst[np.nanargmin(abs(R_diff))])
    else:
        print('No positive hysteresis data for Vg calculation.')

    if len(IV_segments) > 3:
        I_hyst = IV_segments[3]['I'] # 负向回滞段的I数据
        V_hyst = IV_segments[3]['V'] # 负向回滞段的V数据
    else:
        I_hyst = []
        V_hyst = []

    if len(I_hyst) >= 2 and len(V_hyst) >= 2:
        I_diff = np.diff(I_hyst)
        V_diff = np.diff(V_hyst)
        R_diff = V_diff / (I_diff + 1e-09) + 1e-09
        R_diff[np.abs(R_diff - np.median(R_diff)) > 3 * np.std(R_diff)] = np.nan
        trim_count = len(R_diff) // 8
        if trim_count > 0:
            R_diff[-trim_count:] = np.nan
            R_diff[:trim_count] = np.nan
        if not np.all(np.isnan(R_diff)):
            Vg_fitm = float(V_hyst[np.nanargmin(abs(R_diff))])
    else:
        print('No negative hysteresis data for Vg calculation.')

    return Vg_fitp, Vg_fitm
