import numpy as np

def IVdata_split_4_segments_func(I_data: np.ndarray, V_data: np.ndarray) -> list[dict, dict, dict, dict]:
    """
        将数组 I_data和V_data 分成四段: 上升段、下降到零段、下降段、上升到零段. 对应IV曲线的四个区间. 四段区间的首尾取值是有重复的, 例如上升段最后一个点和下降到零段的第一个点是重复的.
        该函数可以识别I从0扫到最大再到最小, 也可以I从0先扫到最小再最大. 即正反的IV曲线. 但最小到最大间必须是连续的.

        Parameters:
            I_data(np.ndarray): 电流数据.
            V_data(np.ndarray): 电压数据.
        
        Returns:
            segms(list[dict, dict, dict, dict]): 四段IV曲线的字典. 字典的key是'I'和'V', value是对应的电流和电压数据.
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

    return [incres_seg, decres_to_zero_seg, decres_seg, incres_to_zero_seg]
