import numpy as np
from scipy.stats import zscore

def remove_V_offset_func(I_data: np.ndarray, V_data: np.ndarray, V_offset_threshold: float = 0.2e-4):
    """
    获取V_offset值, 并将V_data减去offset. V_offset值是指电压数据中的偏移值, 用于修正电压数据.
    该方法根据I_data数组中绝对值小于10uA的数据进行计算V_offset. 
    计算过程中两次使用zscore去除离群点.
    """
    I_abs = np.abs(I_data)

    V_offset_calarray = V_data[I_abs < 10e-6] #用于计算V_offset的array
    if V_offset_calarray.size == 0:
        print('No data for V_offset calculation.')
        V_offset_calarray = V_data[np.argsort(np.abs(I_data))[:5]]
        
    #去掉离群点, 使得V_offset更准确. zscore表示数据点与平均值相距zscore个标准差.
    if V_offset_calarray[np.abs(zscore(V_offset_calarray)) < 1].size >= 1:
        V_offset_calarray = V_offset_calarray[np.abs(zscore(V_offset_calarray)) < 1]
    if len(V_offset_calarray) > 1 and V_offset_calarray[np.abs(zscore(V_offset_calarray)) < 2].size >= 1:
        V_offset_calarray = V_offset_calarray[np.abs(zscore(V_offset_calarray)) < 2]

    V_offset = np.mean(V_offset_calarray)
    # print('V_offset calculated from I<10uA data:', V_offset)
    if abs(V_offset) < V_offset_threshold:
        V_offset = 0.0

    V_noise = float(np.std(V_offset_calarray) * 3)
    
    # 纯净的返回值：新V_data, offset, noise
    V_data_new = V_data - V_offset
    return V_data_new, float(V_offset), V_noise

