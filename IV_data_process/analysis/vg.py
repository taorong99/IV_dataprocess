import numpy as np

def get_Vg_func(curve_type: str, segms: list) -> float:
    """提取结的能隙电压Vg, 只使用正向扫描的回滞段数据, 专门针对有回滞现象的特定结类型 (JJu或JJa).

    此函数通过输入曲线的分类和划分好的四段IV曲线, 重点分析回滞段(正向扫描后的上升至零段).
    计算这段电压和电流的差分电阻(dV/dI), 通过过滤极端的异常点(使用标准差进行粗略筛选), 找到导致极值差分电阻(即开启和闭合突变点)所对应的电压进而确定实际 Vg.

    Args:
        curve_type (str): 结的类型, 必须为 'JJu' (欠阻尼结) 或 'JJa' (结阵), 否则默认直接返回 0.0.
        segms (list of dict): 包含4个分段数据的字典列表(键包含 'I', 'V').
            索引为 1 的段代表正向回滞段 (Hysteresis segment).

    Returns:
        float: 提取出的能隙电压(单位: V). 如果数据数量不足以提取或不是目标结类型, 一律返回 0.0.
    """
    if curve_type not in ('JJu', 'JJa'):
        return 0.0
    if not segms:
        return 0.0

    IV_segments = segms
    I_hyst = IV_segments[1]['I'] # 回滞段的I数据
    V_hyst = IV_segments[1]['V'] # 回滞段的V数据
    if len(I_hyst) < 2 or len(V_hyst) < 2:
        print('No hysteresis data for Vg calculation.')
        return 0.0
    I_diff = np.diff(I_hyst)
    V_diff = np.diff(V_hyst)
    R_diff = V_diff / (I_diff + 1e-09) + 1e-09
    R_diff[np.abs(R_diff - np.median(R_diff)) > 3 * np.std(R_diff)] = np.nan
    R_diff[-len(R_diff) // 4:] = np.nan
    Vg_fit = float(V_hyst[np.nanargmax(R_diff)])
    return Vg_fit