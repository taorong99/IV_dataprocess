import numpy as np
from scipy.stats import linregress
from scipy.signal import find_peaks

def classify_JJo_JJs(I_data: np.ndarray, V_data: np.ndarray, V_g: float, segms: list[dict]) -> str:
    """
    通过dV/dI的峰值分布区分JJo和JJs. 只取正向I增加扫描或者负向I减少扫描的数据段进行分析.
    Returns:
        subtype(str): 'JJs' 或 'JJo'.
    """  
    IV_segments = segms

    # 回滞大于1.2*Vg, 直接返回JJs
    V_sort = V_data[np.argsort(I_data)]
    V_hyster = np.max(abs(np.diff(V_sort)))
    if V_hyster > 1.2 * V_g:
        return 'JJs'

    segms_index = 0 if len(IV_segments[0]['I']) >= len(IV_segments[2]['I']) else 2 # 
    I, V = IV_segments[segms_index]['I'], IV_segments[segms_index]['V'] # 用于分析的I和V数据.
    if segms_index == 2:
        I, V = -I, -V # 统一为正向扫描的数据段.

    if len(IV_segments[segms_index]['I']) < 5:
        print('数据点太少, 无法区分, 直接返回JJo')
        return 'JJo' 

    index_eff = np.where(np.abs(np.diff(I)) > 1e-9)[0] # 有效点的索引, 去除电流不变的点
    I = I[index_eff]
    V = V[index_eff]
    I_diff = np.diff(I)
    delta_I = np.min(abs(I_diff)) # 电流步进值.
    V_diff = np.diff(V)
    R_diff = V_diff/(I_diff)
    R_diff_avg = np.mean(R_diff)
    R_diff_std = np.std(R_diff)

    # 首先获得两个差分电阻, 后面用于找差分电阻突变点的阈值.
    # 分别是电流递增段I=0和I=max处的差分电阻
    # 用I=0或者max的4个点进行线性拟合.
    R0 =  abs(linregress(I[0:4], V[0:4]).slope) # 绝对值防止噪声导致的负斜率.
    Rm =  linregress(I[-4:], V[-4:]).slope

    # 默认JJs的电阻不会小于0.5Ω
    if Rm < 0.5:
        return 'JJo'

    # 如果差分电阻最大的4个点的平均值在3倍标准差以内, 并且Rm和R0的差值较小, 则认为是JJo.
    # 虽然有bug, 但是实验测试精度决定了数据分析精度.
    if (np.mean(np.sort(R_diff)[-4:]) < R_diff_avg + 3*R_diff_std) and (Rm/R0 < 3.0):
        return 'JJo'
    else: # 设定一个阈值进行寻找R_diff的峰, 然后再判断类型.
        threshold_height = R_diff_avg + 3 * R_diff_std
        if R_diff_std > 0.6*abs(Rm-R0): # 标准差大意味着可能扫描步进大或者数据点少. 就要降低寻峰阈值.
            threshold_height = min(threshold_height, Rm + (Rm-R0))
        peaks, properties = find_peaks(abs(R_diff), height=threshold_height, distance=max(5, len(R_diff)*0.01))

        # temporary: 画图, 用于调试代码对比JJo和JJs的差异. 
        # import matplotlib.pyplot as plt
        # plt.figure()
        # plt.plot(abs(R_diff), label='abs(R_diff)', marker='o')
        # plt.axhline(y=threshold_height, color='r', label='threshold', linestyle='-')
        # plt.axhline(y=R0, color='c', linestyle=':', label='R0')
        # plt.axhline(y=Rm, color='m', linestyle=':', label='Rm')
        # plt.plot(peaks, abs(R_diff)[peaks], "x")
        # plt.legend()
        # plt.title(f'Peaks count: {len(peaks)}')
        # plt.show()

        # 如果峰的数量显著少于2个, 则认为是JJo
        if len(peaks) < 2:
            return 'JJo'
        
        # JJs峰的高度是依次增加的, JJo峰的高度没有规律可言
        peak_heights = properties['peak_heights']
        increasing_count = len([1 for i in range(1, len(peak_heights)) if peak_heights[i] > peak_heights[i-1]])
        if len(peak_heights) < 6 and increasing_count >= len(peak_heights)-increasing_count:
            # 峰数量不多时, 后半段的峰高度递增数量多于不递增数量, 算JJs的特征. 
            # 峰数量很多就不适用了. 如果是噪声导致的JJo峰多, 很容易满足这个条件.
            return 'JJs'
        elif np.mean(peak_heights[-len(peak_heights)//2:]) > 1.25 * np.mean(peak_heights[0:len(peak_heights)//2]): 
            # 后半段峰高度均值显著大于前半段, 也算是JJs
            return 'JJs'
        else:
            return 'JJo'

def classify_curve(I_data: np.ndarray, V_data: np.ndarray, V_g: float) -> str:
    """
    判断IV曲线的类型, 并返回. IV曲线的类型有R, JJu, JJo, JJa四种, JJs是通过JJo再次细分. 
    首先根据I_data和V_data在首尾的20个点线性拟合结果, 25%以内认为是R. 
    如果不是R, 则根据V_data的回滞绝对值是否大于0.8*V_g和1.5Vg判断是JJu还是JJa.
    """
    # 取I的最小二十个点和最大二十个点的线性拟合比较, 如果两者拟合的R25%以内, 则认为是R.
    indices_min = np.argsort(np.abs(I_data))[:20]
    indices_max = np.argsort(np.abs(I_data))[-20:]
    
    I_min20, V_min20 = I_data[indices_min], V_data[indices_min]
    I_max20, V_max20 = I_data[indices_max], V_data[indices_max]
    
    slope_min20, Vintcp_min20, r_value_min20, p_value_min20, std_err_min20 = linregress(I_min20, V_min20)
    if r_value_min20 < 0.9:
        slope_min20 = 0.0
        
    slope_max20, Vintcp_max20, r_value_max20, p_value_max20, std_err_max20 = linregress(I_max20, V_max20)

    if abs(slope_min20 - slope_max20) < 0.25 * max(abs(slope_min20), abs(slope_max20)):
        return 'R'

    #将I按从小到大排序, V对应I的排序. 如果V相邻差值可以大于Vg/4, 则认为是JJu, 否则是JJo.
    sort_indices = np.argsort(I_data)
    V_sort = V_data[sort_indices]
    I_sort = I_data[sort_indices]
    
    V_diff = np.diff(V_sort)
    V_hyster = np.max(np.abs(V_diff)) # 回滞电压

    # 获取回滞电压附近的5个点, 进行线性拟合, 得到回滞电阻
    index_hyster = np.argmax(np.abs(V_diff))
    V_data_hyster = V_sort[index_hyster+1]
    
    indices_hyster = np.argsort(np.abs(V_data - V_data_hyster))[:5]
    V_hyster_fit = V_data[indices_hyster]
    I_hyster_fit = I_data[indices_hyster]
    
    R_hyster = linregress(I_hyster_fit, V_hyster_fit).slope

    if V_hyster > 1.5 * V_g and (abs(R_hyster) < 0.3 or abs(R_hyster) / slope_max20 < 0.2):
        return 'JJa'
    elif V_hyster > 0.8 * V_g and V_hyster < 1.2 * V_g and (abs(R_hyster) < 0.2 or abs(R_hyster) / slope_max20 < 0.3):
        return 'JJu'
    else:
        # 暂时都认为是 JJo, JJs的区分另写函数.
        return 'JJo'
