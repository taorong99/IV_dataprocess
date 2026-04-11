import numpy as np

def get_Vg_func(curve_type: str, segms: list) -> float:
    """
    根据正向扫描的回滞段得到Vg值.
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