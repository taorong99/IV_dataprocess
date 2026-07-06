import numpy as np

CURRENT_DUPLICATE_TOLERANCE = 1e-9  # 删除重复数据的电流阈值


def _trim_segment_endpoint_repeats(segment: dict, tolerance: float = CURRENT_DUPLICATE_TOLERANCE) -> dict:
    """删除单个分段首尾因重复采样产生的连续重复电流点。"""
    I = segment['I']
    V = segment['V']

    start = 0
    end = len(I)

    # 首端重复时保留最后一个重复点, 防止后续差分出现 dI = 0。
    while start + 1 < end and abs(I[start + 1] - I[start]) < tolerance:
        start += 1

    # 末端重复时保留最前一个重复点, 防止后续差分出现 dI = 0。
    while end - 2 >= start and abs(I[end - 1] - I[end - 2]) < tolerance:
        end -= 1

    segment['I'] = I[start:end].copy()
    segment['V'] = V[start:end].copy()
    return segment

def IVdata_split_4_segments_func(I_data: np.ndarray, V_data: np.ndarray) -> list[dict, dict, dict, dict]:
    """把原始的连续IV曲线数据划分为四段(上升段, 下降到零段, 下降段, 上升到零段).

    此方法主要用于分离正向扫描区间(I>0)和反向扫描区间(I<0)对应的电压-电流曲线段落.
    对于完整周期的 IV 曲线测试(无论是从 0 -> + -> - 再回 -> 0, 还是先反向扫描), 该分段逻辑通过识别电流序列中的极大值(max_index)和极小值(min_index)将数据拆成四段.
    分段时区间的首尾连接点有一个重叠(即上一段终点等于下一段起点). 例如上升段最后一个点和下降到零段的第一个点是重复的.
    该函数可以识别I从0扫到最大再到最小, 也可以I从0先扫到最小再最大, 即正反的IV曲线. 但最小到最大间必须是连续的.

    Args:
        I_data (np.ndarray): 一维的实验被测连续电流数据数组.
        V_data (np.ndarray): 一维的实验被测连续电压数据数组.

    Returns:
        list[dict, dict, dict, dict]: list of dict, 包含4个分段的列表.分别对应:
            - 列表[0]: 正向上升段 (incres_seg)
            - 列表[1]: 下降至零前的正向回落段 (decres_to_zero_seg)
            - 列表[2]: 反向下探段 (decres_seg)
            - 列表[3]: 上升至零前的反向回升段 (incres_to_zero_seg)
            字典里必须含有两个 numpy.ndarray 数据组成的键: 'I' 和 'V'.
    """
    I, V = I_data, V_data
    incres_seg, decres_to_zero_seg, decres_seg, incres_to_zero_seg = {}, {}, {}, {} # 四段IV曲线的字典
    
    max_index = np.argmax(I) # 最大值的位置
    min_index = np.argmin(I) # 最小值的位置

    #找到最大值和最小值中间的零点, 即绝对值最小的点
    down, up = (max_index, min_index) if max_index < min_index else (min_index, max_index) #down和up是按小-大顺序排好的max_index和min_index.
    zero_index = np.argmin(np.abs(I[down:up])) + down #电流最小值和最大值之间的零点index.

    if max_index < min_index:
        incres_seg['I'], incres_seg['V'] = I[:down+1].copy(), V[:down+1].copy() # increasing segment上升段
        decres_to_zero_seg['I'], decres_to_zero_seg['V'] = I[down:zero_index+1].copy(), V[down:zero_index+1].copy() # decreasing to zero segment下降到零段
        decres_seg['I'], decres_seg['V'] = I[zero_index:up+1].copy(), V[zero_index:up+1].copy() # decreasing segment下降段
        incres_to_zero_seg['I'], incres_to_zero_seg['V'] = I[up:].copy(), V[up:].copy() # increasing to zero segment上升到零段
    else: 
        incres_seg['I'], incres_seg['V'] = I[zero_index:up+1].copy(), V[zero_index:up+1].copy() # increasing segment上升段
        decres_to_zero_seg['I'], decres_to_zero_seg['V'] = I[up:].copy(), V[up:].copy()
        decres_seg['I'], decres_seg['V'] = I[:down+1].copy(), V[:down+1].copy()
        incres_to_zero_seg['I'], incres_to_zero_seg['V'] = I[down:zero_index+1].copy(), V[down:zero_index+1].copy()

    segments = [incres_seg, decres_to_zero_seg, decres_seg, incres_to_zero_seg]
    segments_new = [_trim_segment_endpoint_repeats(segment) for segment in segments]
    return segments_new
