import numpy as np
from scipy.stats import zscore

def remove_V_offset_func(I_data: np.ndarray, V_data: np.ndarray, V_offset_threshold: float = 0.2e-4):
    """计算并去除电压数据中的偏移量(V_offset).

    该方法通过提取绝对值小于 10uA 的电流对应电压数据来计算 V_offset.
    在计算过程中, 使用 z-score 算法进行两次连续的离群点筛选, 以确保过滤掉异常跳动点.
    如果最终算得的绝对偏移值小于给定的阈值, 则认为无明显偏移, 设为 0.0.

    Args:
        I_data(np.ndarray): 输入的电流数据数组(通常单位为 A).
        V_data(np.ndarray): 输入的电压数据数组, 与 I_data 一一对应.
        V_offset_threshold(float, optional): 偏移电压阈值. 当计算得出的 V_offset 绝对值小于该阈值时, 视为无效偏移并归零. Defaults to 0.2e-4.

    Returns:
        tuple: 包含三个元素的元组:
            - V_data_new(np.ndarray): 减去 offset 后的新电压数据.
            - V_offset(float): 最终确定并扣除的偏移电压值.
            - V_noise(float): 用于评估偏置区间噪声的值(计算公式为 3 倍标准差).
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
    
    # 纯净的返回值: 新V_data, offset, noise
    V_data_new = V_data - V_offset
    return V_data_new, float(V_offset), V_noise

