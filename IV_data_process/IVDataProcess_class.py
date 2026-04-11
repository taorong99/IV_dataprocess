"""
Created on 2024-09-19 19:41:39.

@author: Tao Rong.
Modified on 2024-11-17 21:12, by Tao Rong. Version 1.0. Procedure-oriented -> Object-oriented.
Modified on 2024-11-18 18:00, by Tao Rong. Version 1.1. Optimize remove_V_offset method, IV_unit_convert method.
Modified on 2024-12-27 22:00, by Tao Rong. Version 1.2. Add get_Rsg method. Add V_sg, Rsg_p, Rsg_m, Rsg_result attributes. Add linestyle parameter in plot_IV method.
Modified on 2025-01-02 12:00, by Tao Rong. Didn't change version number. Add 'JJa' curve type. Add get_Ic_spread and plot_Ic_spread methods.  change {:.2f} to {:.4g} in plot_IV method.
"""
import numpy as np
import matplotlib.pyplot as plt
import pandas as pd
from scipy.stats import linregress #线性回归用于拟合R
from scipy.stats import zscore #计算V_offset时去除离群点用
from scipy.optimize import minimize
from scipy.signal import find_peaks
import os
from IV_data_process.io.readers import read_iv_file, get_separator, IV_unit_convert
from IV_data_process.preprocess.segments import IVdata_split_4_segments_func
from IV_data_process.preprocess.offset import remove_V_offset_func
from IV_data_process.analysis.classify import classify_curve, classify_JJo_JJs
from IV_data_process.analysis.vg import get_Vg_func
from IV_data_process.analysis.ic import get_Ic_func, get_Ic_list_func
from IV_data_process.analysis.resistance import fit_R_func, get_Rsg_func
plt.rcParams['font.sans-serif'] = ['SimHei']
plt.rcParams['axes.unicode_minus'] = False


class IVDataProcess:
    """
    IV数据处理类, 用于处理IV曲线数据, 包括读取数据, 去除V_offset, 判断IV曲线类型, 获取Ic, 拟合R等功能.

    Attributes:
        file_path(str): data文件路径. 路径的斜杠必须使用"/".
        data_type(str): 数据类型, 可选IV或VI. 分别代表两列数据是电流电压还是电压电流.
        I_unit(str): 电流单位, 默认为A.
        V_unit(str): 电压单位, 默认为V.
        data_sep(str): IV数据分隔符, 
        V_g(float): 结的gap电压, 默认为2.8e-3V.
        filename(str): 文件名.
        V_offset(float): V_offset值, 默认为0.0. V_offset值是指电压数据中的偏移值.
        fit_result(np.ndarray): 拟合结果数组, 长度为6. 依次是Ic_1, Ic_2, R_fitp, R_fitm, Vintcp_p, Vintcp_m.
        I_data(np.ndarray): 处理后的电流数据.
        V_data(np.ndarray): 处理后的电压数据.
        I_raw(np.ndarray): 原始电流数据.
        V_raw(np.ndarray): 原始电压数据.
        curve_type(str): IV曲线的类型, 可选R, JJu, JJo, JJa.
        Ic_fitp(float): 正向临界电流.
        Ic_fitm(float): 负向临界电流.
        R_fitp(float): 正向拟合电阻.
        R_fitm(float): 负向拟合电阻.
        Vintcp_p(float): 正向R拟合后在V轴的截距.
        Vintcp_m(float): 负向R拟合后在V轴的截距.
        segms(list[dict, dict, dict, dict]): 四段IV曲线的字典. 字典的key是'I'和'V', value是对应的电流和电压数据.
        V_sg(float): subgap电压, 默认为2.0e-3V.
        Rsg_p(float): 正向subgap电阻.
        Rsg_m(float): 负向subgap电阻.
        Rsg_result(tuple): Rsg_p, V1_p, V2_p, Rsg_m, V1_m, V2_m.
        num_JJ(int): IV曲线中的结的个数.
        Vg_optimal(float): JJa数据优化后的gap电压.
        Ic_array(np.ndarray): Ic_spread计算时的Ic数组, 即Ic的可能取值.
        JJ_counts(np.ndarray): Ic_spread计算时的JJ_counts数组, 即每个Ic对应的JJ数.
        n_convolve(int): 对R_diff进行平滑处理时的卷积核大小, 默认为1.

    Methods:
        file_read(): 根据file_path读取数据文件, 得到self.I, self.V两个数组(量纲为A, V), 同时还会保存原始数据在self.I_raw, self.V_raw的两个数组中.
        IV_unit_convert(): 将原始数据转换为指定单位的数据.
        get_separator(): 从文件中读取中间一行数据, 并根据这行数据自动判断分隔符.
        remove_V_offset(): 获取V_offset值, 并将V_data减去offset.
        curve_classifier(): 判断IV曲线的类型, 并返回.
        get_Ic(): 获取Ic_fitp和Ic_fitm, 即正向和负向的临界电流.
        fit_R(): 对IV曲线进行R拟合, 得到Rp和Rm.
        get_Rsg(): 根据JJu类型曲线的回滞段, 得到subgap电阻的Rsg_p和Rsg_m, 以及插值的V1, V2.
        get_Ic_spread(): 计算Ic_spread, 只会对JJa曲线进行计算. 
        IVdata_split_4_segments(): 将数组 I_data和V_data 分成四段: 上升段、下降到零段、下降段、上升到零段.
        Vdata_correct(): 矫正V_data的正负号.
        plot_IV(): 画IV曲线图, 根据I_data和V_data而不是I_raw和V_raw. 画图时会根据IV曲线的类型, 临界电流, R拟合结果, V_g等信息进行标注. 画图时会自动调整电流和电压的单位, 使得数值不会太大或太小.
        plot_Ic_spread(): 画Ic_spread图, 只对JJa曲线有效.
    """

    ALLOWED_DATA_TYPE = ["IV", "VI"]
    
    def __init__(self, file_path: str, data_type: str, I_unit: str="A", V_unit: str="V", data_sep: str=None, V_g: float=2.8e-3, V_sg: float=2.0e-3):
        """
        类初始化函数

        Parameters:
            file_path(str): data文件路径. 路径的斜杠必须使用"/".
            data_type(float): 数据类型, 可选IV或VI. 分别代表两列数据是电流电压还是电压电流.
            I_unit(float): 电流单位, 默认为A.
            V_unit(float): 电压单位, 默认为V.
            data_sep(float): IV数据分隔符, 默认为None, 会自动判断. 手动指定后, 会直接使用该分隔符读取数据文件.
            V_g(float): 结的gap电压, 默认为2.8e-3V. 这个gap电压将用于判断IV曲线的类型, 以及画图时给出V_g的位置, 目前没有自动判断gap电压的功能.
        """
        self.file_path = file_path
        self.data_type = data_type
        self.I_unit = I_unit
        self.V_unit = V_unit
        self.data_sep = data_sep
        self.V_g = V_g
        self.V_sg = V_sg
        self.filename = os.path.basename(file_path)
        self.V_offset = 0.0
        self.fit_result = np.array([None, None, None, None, None, None])
        self.input_check()


    def file_read(self):
        """
        根据file_path读取数据文件, 得到self.I, self.V两个数组(量纲为A, V), 同时还会保存原始数据在self.I_raw, self.V_raw的两个数组中.
        """
        self.I_data, self.V_data, self.I_raw, self.V_raw, self.data_sep = read_iv_file(self.file_path, self.data_type, self.I_unit, self.V_unit, self.data_sep)
        return (self.I_data, self.V_data, self.I_raw, self.V_raw)

    def IV_unit_convert(self, I_raw: np.ndarray, V_raw: np.ndarray, I_unit: str, V_unit: str) -> tuple[np.ndarray, np.ndarray]:
        """
        将原始数据转换为指定单位的数据.

        Parameters:
            I_raw(np.array): 原始电流数据.
            V_raw(np.array): 原始电压数据.
            I_unit(str): 电流单位.
            V_unit(str): 电压单位.
        
        Returns:
            I_data(np.ndarray): 转换后的电流数据.
            V_data(np.ndarray): 转换后的电压数据.
        """
        I_data, V_data = IV_unit_convert(I_raw, V_raw, I_unit, V_unit)
        return I_data, V_data

    def get_separator(self):
        """
        从文件中读取中间一行数据, 并根据这行数据自动判断分隔符.

        Returns:
            sep(str): IV数据分隔符.
        """
        sep = get_separator(self.file_path)
        self.data_sep = sep
        return sep

    def remove_V_offset(self, V_offset_threshold=2e-05) -> float:
        """
        获取V_offset值, 并将V_data减去offset. V_offset值是指电压数据中的偏移值, 用于修正电压数据. 该方法根据I_data数组中绝对值小于10uA的数据进行计算V_offset. 计算过程中两次使用zscore去除离群点.

        Parameters:
            V_offset_threshold(float): V_offset阈值, 默认为0.2e-4. 计算得到的V_offset值大于该阈值才有效. 否则V_offset=0.
        Returns:
            V_offset(float): V_offset值.
        """
        V_data_new, V_offset, V_noise = remove_V_offset_func(self.I_data, self.V_data, V_offset_threshold)
        self.V_noise = V_noise
        self.V_offset = V_offset
        self.V_data = V_data_new
        return V_offset
    
    def remove_offset(self, I_offset_threshold=1e-6, V_offset_threshold=0.01e-3):
        """
        取出I_data和V_data中的offset. JJa和JJu曲线使用I下降段的数据, 其他曲线使用所有数据.
        如果是半边扫描的数据, 即I>0或I<0的数据点不足2个, 则根据I最接近0的两个点来计算V_offset.
        阈值和最大值的0.01倍中较小的作为有效阈值.
        如果是正负扫描的数据, 则将正负段分为对照组与数据处理组, 用对照组中的每个I, 在数据处理组中进行插值, 然后记录结果差, V_offset就是结果差的均值. 处理完V_offset后, 再用同样的方法计算I_offset. 
        对于实际测试数据的特点, 必须要先去除V_offset, 才能有效计算I_offset.
        
        Parameters:
            I_offset_threshold(float): I_offset阈值, 默认为1e-6A. 该阈值和0.01倍最大数据中的较小者作为有效阈值, 计算得到的I_offset值大于有效阈值才有效. 否则I_offset=0.
            V_offset_threshold(float): V_offset阈值, 默认为0.01e-3V. 该阈值和0.01倍最大数据中的较小者作为有效阈值, 计算得到的V_offset值大于有效阈值才有效. 否则V_offset=0.
        Returns:
            I_offset(float): I_offset值.
            V_offset(float): V_offset值.
        """
        if not hasattr(self, 'curve_type'):
            self.curve_classifier()
        if not hasattr(self, 'segms'):
                self.IVdata_split_4_segments(self.I_data, self.V_data)
        if self.curve_type == 'JJa' or self.curve_type == 'JJu':
            I_calarray = np.concatenate([self.segms[1]['I'], self.segms[3]['I']])
            V_calarray = np.concatenate([self.segms[1]['V'], self.segms[3]['V']])
            print(len(I_calarray[I_calarray>0]), len(I_calarray[I_calarray<0]))
        else:            
            I_calarray = self.I_data
            V_calarray = self.V_data
        # 按照I递增来排序, 因为后面插值要求递增
        # I_calarray, V_calarray = zip(*sorted(zip(I_calarray, V_calarray), key=lambda x: x[0]))
        # I_calarray, V_calarray = np.array(I_calarray), np.array(V_calarray)
        # plt.figure()
        # plt.plot(V_calarray, I_calarray, 'o-', markersize=3)
        # plt.show()
        
        if len(I_calarray[I_calarray>0]) < 2 or len(I_calarray[I_calarray<0]) < 2:
            # 如果是半边扫描的数据, 即I>0或I<0的数据点不足2个, 则只根据I最接近0的两个点来计算V_offset.
            I_calarray = I_calarray[np.argsort(abs(I_calarray))[:2]]
            V_calarray = V_calarray[np.argsort(abs(I_calarray))[:2]]
            V_offset = np.mean(V_calarray)
            if abs(V_offset) < V_offset_threshold and abs(V_offset) < 0.01*abs(V_calarray).max():
                V_offset = 0.0
            self.V_data = self.V_data - V_offset
            self.V_offset = V_offset
            self.I_offset = 0.0
            print('V_offset calculated from two branches:', V_offset)
            self.IVdata_split_4_segments(self.I_data, self.V_data)
            return V_offset, 0.0
        
        # 去除I_calarray和V_calarray中符号相异的点
        mask = (I_calarray >= 0) & (V_calarray >= 0) | (I_calarray <= 0) & (V_calarray <= 0)
        I_calarray = I_calarray[mask]
        V_calarray = V_calarray[mask]

        # 长度小的作为对照组, 长度大的作为数据处理组
        if len(I_calarray[I_calarray>0]) <= len(I_calarray[I_calarray<0]):
            I_control = I_calarray[I_calarray>0]
            V_control = V_calarray[I_calarray>0]
            I_process = I_calarray[I_calarray<0]
            V_process = V_calarray[I_calarray<0]
        else:
            I_control = I_calarray[I_calarray<0]
            V_control = V_calarray[I_calarray<0]
            I_process = I_calarray[I_calarray>0]
            V_process = V_calarray[I_calarray>0]

        # 先粗矫一轮offset, 根据对照组的最远点, 找到数据处理组中最接近的点, 计算两者的平均值作为粗矫offset
        V_offset_rough = 0.0
        pass
        
        # 对于对照组中的每个I, 在数据处理组中进行插值, 然后记录结果差, 插值用的I必须在±90%范围内
        V_offs = []
        sort_indeices = np.argsort(I_process)
        I_process, V_process = I_process[sort_indeices], V_process[sort_indeices]
        for i, v in zip(I_control, V_control):
            mask = (abs(I_process)>abs(i*0.9)) & (abs(I_process)<abs(i*1.1))
            # print(i,I_process)
            if len(I_process[mask]) >= 2:
                V_interp = np.interp(-i, I_process[mask], V_process[mask])
                # print(i,v,V_interp)
                V_offs.append(0.5*(v + V_interp))
        #去除离群点
        V_offs = np.array(V_offs)
        V_offs = V_offs[abs(V_offs - np.mean(V_offs)) < 2*np.std(V_offs)]
        V_offset = np.mean(V_offs) if len(V_offs) > 0 else 0.0
        # if abs(V_offset) < V_offset_threshold and abs(V_offset) < 0.01*abs(self.V_data).max():
        #     V_offset = 0.0
        # self.V_offset = V_offset
        self.V_data = self.V_data - V_offset
        print('V_offset calculated from two branches:', V_offset)

        # 处理完V_offset后, 再用同样的方法计算I_offset. 这里必须要先去除V_offset, 才能有效计算I_offset.
        V_control = V_control - V_offset
        V_process = V_process - V_offset
        I_offs = []
        sort_indeices = np.argsort(V_process)
        I_process, V_process = I_process[sort_indeices], V_process[sort_indeices]
        for i, v in zip(I_control, V_control):
            mask = (abs(V_process)>abs(v*0.9)) & (abs(V_process)<abs(v*1.1))
            if len(V_process[mask]) >= 2:
                I_interp = np.interp(-v, V_process[mask], I_process[mask])
                I_offs.append(0.5*(i + I_interp))
        I_offset = np.mean(I_offs) if len(I_offs) > 0 else 0.0
        # if abs(I_offset) < I_offset_threshold and abs(I_offset) < 0.01*abs(self.I_data).max():
        #     I_offset = 0.0
        self.I_data = self.I_data - I_offset
        print('I_offset calculated from two branches:', I_offset)
        print(f'V_offset/I_offset: {V_offset/I_offset}')
        self.IVdata_split_4_segments(self.I_data, self.V_data)

    def curve_classifier(self) -> str:
        """
        判断IV曲线的类型, 并返回.
        """
        curve_type = classify_curve(self.I_data, self.V_data, self.V_g)
        if curve_type == 'JJo': # 进一步区分 JJo 和 JJs
            curve_type = self.classify_JJo_JJs()
        self.curve_type = curve_type
        return curve_type

    def classify_JJo_JJs(self) -> str:
        """
        通过dV/dI的峰值分布区分JJo和JJs.
        """
        if not hasattr(self, 'segms'):
            self.segms = self.IVdata_split_4_segments(self.I_data, self.V_data)
        return classify_JJo_JJs(self.I_data, self.V_data, self.V_g, self.segms)

    def get_Vg(self) -> float:
        """
        根据正向扫描的回滞段得到Vg值.
        """
        if not hasattr(self, 'segms'):
            self.segms = self.IVdata_split_4_segments(self.I_data, self.V_data)
        return get_Vg_func(self.curve_type, self.segms)

    def get_Ic(self, Ic_ests: list=[None, None]) -> tuple[float, float]:
        
        n_convolve = getattr(self, 'n_convolve', 1)
        if not hasattr(self, 'segms'):
            self.segms = self.IVdata_split_4_segments(self.I_data, self.V_data)
        segms = self.segms
        Ic_fitp, Ic_fitm = get_Ic_func(self.curve_type, self.I_data, self.V_data, n_convolve, segms, Ic_ests)
       
        self.Ic_fitp, self.Ic_fitm = (Ic_fitp, Ic_fitm)
        self.fit_result[0], self.fit_result[1] = (Ic_fitp, Ic_fitm)
        if self.curve_type == 'JJs':
            self.get_Ic_list(Ic_fitp, Ic_fitm)
        return (Ic_fitp, Ic_fitm)

    def get_Ic_list(self, Ic_fitp: float, Ic_fitm: float, Ic_interval: float=5e-05) -> list:
        p_list, m_list = get_Ic_list_func(self.curve_type, self.segms, Ic_fitp, Ic_fitm, Ic_interval)
        self.Ic_listp = p_list
        self.Ic_listm = m_list

    def fit_R(self) -> tuple[float, float, float, float]:
        Ic_listp = getattr(self, 'Ic_listp', None)
        Ic_listm = getattr(self, 'Ic_listm', None)
        num_JJ = getattr(self, 'num_JJ', None)
        if self.curve_type == 'JJs' and (Ic_listp is None or Ic_listm is None or num_JJ is None):
            self.get_Ic_list(self.Ic_fitp, self.Ic_fitm)
            Ic_listp = self.Ic_listp
            Ic_listm = self.Ic_listm
        if self.curve_type == 'JJa' and num_JJ is None:
            self.get_Ic_spread()
            print(self.num_JJ)
            num_JJ = self.num_JJ

        R_fitp, R_fitm, Vintcp_p, Vintcp_m = fit_R_func(self.curve_type, self.I_data, self.V_data, self.V_g, Ic_listp, Ic_listm, self.Ic_fitp, self.Ic_fitm, num_JJ)
        self.fit_result[2], self.fit_result[3], self.fit_result[4], self.fit_result[5] = (R_fitp, R_fitm, Vintcp_p, Vintcp_m)
        self.R_fitp, self.R_fitm, self.Vintcp_p, self.Vintcp_m = (R_fitp, R_fitm, Vintcp_p, Vintcp_m)
        return (R_fitp, R_fitm, Vintcp_p, Vintcp_m)

    def get_Rsg(self) -> tuple[float, float, float, float, float, float]:
        """
        Returns:
            tuple (float, float, float, float, float, float):
            Rsg_p, V1_p, V2_p, Rsg_m, V1_m, V2_m.
            分别是正负向的subgap电阻和选取电压点的值.
        """
        if self.curve_type != 'JJu':
            self.Rsg_result = (0.0, 0.0, 0.0, 0.0, 0.0, 0.0)
            return self.Rsg_result
        segms = getattr(self, 'segms', self.IVdata_split_4_segments(self.I_data, self.V_data))
        result = get_Rsg_func(self.curve_type, segms, self.V_sg)
        self.Rsg_p, self.Rsg_m = (result[0], result[3])
        self.Rsg_result = result
        return result

    def get_Ic_spread(self, sigma: float=0.02, print_info: bool=False) -> tuple[np.ndarray, list, float]:
        from IV_data_process.analysis.ic_spread import get_Ic_spread_func
        segms = getattr(self, 'segms', None)
        Ic_array, counts, Vg_optimal, num_JJ = get_Ic_spread_func(self.curve_type, segms, self.V_g, sigma, print_info)
        self.Vg_optimal = Vg_optimal
        self.JJ_counts = counts
        self.num_JJ = num_JJ
        self.Ic_array = Ic_array
        return (Ic_array, counts, Vg_optimal)

    def IVdata_split_4_segments(self, I_data: np.ndarray, V_data: np.ndarray) -> list[dict, dict, dict, dict]:
        """
        将数组I_data和V_data 分成四段: 上升段、下降到零段、下降段、上升到零段. 对应IV曲线的四个区间, 四段区间首尾取值是有重复的, 例如上升段最后一个点和下降到零段的第一个点是重复的.
        该函数可以识别I从0扫到最大再到最小, 也可以I从0先扫到最小再最大, 即正反的IV曲线. 但最小到最大间必须是连续的.

        Parameters:
            I_data(np.ndarray): 电流数据.
            V_data(np.ndarray): 电压数据.
        
        Returns:
            segms(list[dict, dict, dict, dict]): 四段IV曲线的字典, 字典的key是'I'和'V', value是对应的电流和电压数据
        """
        segms = IVdata_split_4_segments_func(I_data, V_data)
        self.segms = segms
        return segms

    def Vdata_correct(self):
        """
        矫正V_data的正负号. 确保I和V的符号一致, 即电阻是正数. 矫正的条件是I在正值或者负值时, V的值不是正值或者负值. 如果之前IV已经分成了四段, 还需要重新分段.
        """
        I = self.I_data
        V = self.V_data
        if np.mean(V[I>0]) < 0 or np.mean(V[I<0]) > 0:
            self.V_data = -self.V_data
            if hasattr(self, 'I_segms'):
                self.IVdata_split_4_segments(self.I_data, self.V_data)
            print("The sign of V_data is corrected.")

    def plot_IV(self, linestyle=None, save_fig: bool=False):
        """
        画IV曲线图, 根据I_data和V_data而不是I_raw和V_raw. 画图时会根据IV曲线的类型, 临界电流, R拟合结果, V_g等信息进行标注. 画图时会自动调整电流和电压的单位, 使得数值不会太大或太小.

        Parameters:
            linestyle(str): 画图的线型, 默认为None, 即JJo和R是数据点, JJu是实线.
            save_fig(bool): 是否保存图片, 默认为False.
        """

        Ic_1, Ic_2, R_fitp, R_fitm, Vintcp_p, Vintcp_m = self.fit_result
        I, V = self.I_data, self.V_data
        curve_type = self.curve_type
        V_g = self.V_g
        number_suffix = self.number_suffix

        #hline用来在图上画临界电流的水平线, 只画两段线, 而不是4段, 以免来回切换时虚线重合显示成了实线
        hline_p, hline_m = np.array((Ic_1, Ic_1)), np.array((Ic_2, Ic_2))
        V_hline_p, V_hline_m = np.array((V.max(), V[V>=0.0].min())), np.array((V.min(), V[V<=0.0].max()))

        #-----------------画图用数组-----------------#
        #data unit convert for plot
        I_plot_suffix, I_plot_multiplier = number_suffix(I.max())
        V_plot_suffix, V_plot_multiplier = number_suffix(V.max()*10)# *10是为了避免intercept数值太大, 出现几百uV, 不方便x显示
        intercp_suffix, intercp_multiplier = number_suffix(Vintcp_p*10) # *10是为了避免intercept数值太大, 出现几百, 不方便画图
        I_plot = I / I_plot_multiplier
        V_plot = V / V_plot_multiplier
        V_hlinep_plot = V_hline_p / V_plot_multiplier
        hlinep_plot = hline_p / I_plot_multiplier
        V_hlinem_plot = V_hline_m / V_plot_multiplier
        hlinem_plot = hline_m / I_plot_multiplier
        Ic1_plot = Ic_1 / I_plot_multiplier
        Ic2_plot = Ic_2 / I_plot_multiplier
        V_pfit = R_fitp * I + Vintcp_p
        V_mfit = R_fitm * I + Vintcp_m
        V_pfit_plot = V_pfit / V_plot_multiplier
        V_mfit_plot = V_mfit / V_plot_multiplier
        intercp_plot = Vintcp_p / intercp_multiplier
        intercm_plot = Vintcp_m / intercp_multiplier
        #\----------------\画图用数组\----------------\#

        #-----------------画图-----------------#
        plt.figure()
        #Ic拟合结果示意线
        if curve_type != 'R':
            plt.plot(V_hlinep_plot*0.9, hlinep_plot, label=f'Ic={Ic1_plot:.4g} '+ I_plot_suffix + f'A, -Ic={Ic2_plot:.4g} '+ I_plot_suffix + 'A', linestyle='--', color='gray')
            plt.plot(V_hlinem_plot*0.9, hlinem_plot, linestyle='--', color='gray')
        
        # RN拟合线
        if curve_type == 'R':
            plt.plot(V_pfit_plot*1.1, I_plot*1.1, label=f'R={R_fitp:.5g} Ohm, V_intercept={intercp_plot:.2f} '+ intercp_suffix + 'V', linestyle=':', color='gray')
        else: 
            plt.plot(V_pfit_plot, I_plot, label=f'R_+={R_fitp:.4g} Ohm, V_intercept={intercp_plot:.2f} '+ intercp_suffix + 'V', linestyle=':', color='gray')
            plt.plot(V_mfit_plot, I_plot, label=f'R_-={R_fitm:.4g} Ohm, V_intercept={intercm_plot:.2f} '+ intercp_suffix + 'V', linestyle=':', color='gray')

        # V_g和Rsg示意线
        if curve_type == 'JJu':
            Vg_plot = [V_g/V_plot_multiplier, -V_g/V_plot_multiplier]
            if self.V_data.max() < V_g*0.75:
                Vg_plot.pop(0)
            if self.V_data.min() > -V_g*0.75:
                Vg_plot.pop(-1)
            plt.vlines((Vg_plot), I_plot.min(), I_plot.max(), linestyles='dashed', color='gray')
            try:
                plt.plot(V[I>0]/V_plot_multiplier, V[I>0]/self.Rsg_p/I_plot_multiplier, label=f'Rsg_p={self.Rsg_p:.1f} Ohm, Rsg_m={self.Rsg_m:.1f} Ohm', linestyle=':', color='black')
                plt.plot(V[I<0]/V_plot_multiplier, V[I<0]/self.Rsg_m/I_plot_multiplier, linestyle=':', color='black')
            except:
                print('Rsg plot error')
        elif curve_type == 'JJa':
            plt.vlines((self.Vg_optimal*self.num_JJ/V_plot_multiplier, -self.Vg_optimal*self.num_JJ/V_plot_multiplier), I_plot.min(), I_plot.max(), linestyles='dashed', color='gray')


        # 数据点,最后画以覆盖前面的辅助线
        if curve_type in ['R', 'JJo', 'JJs']:
            if linestyle is None:
                linestyle = 'o'
            plt.plot(V_plot, I_plot, linestyle, label='data', markersize=2)
        else:
            if linestyle is None:
                linestyle = '-'
            plt.plot(V_plot, I_plot, linestyle, label='data', markersize=2)
            plt.vlines(V_g, I.min(), I.max(), linestyles='dashed', color='gray')

        plt.xlabel('V(' + V_plot_suffix + 'V)')
        plt.ylabel('I(' + I_plot_suffix + 'A)')
        plt.title(self.filename)
        plt.legend()
        plt.grid()
        if save_fig:
            figname = os.path.splitext(self.filename)[0] + '_fit.png'
            plt.savefig(self.file_path.replace(self.filename, figname))
        plt.show()
        #\----------------\画图\----------------\#
        return None
    
    def plot_Ic_spread(self, save_fig: bool=False):
        if self.curve_type not in ['JJa', 'JJs']:
            return None
        if self.curve_type == 'JJs':
            self.plot_Ic_spread_JJs(save_fig=save_fig)
            return None
        
        if not hasattr(self, 'Vg_optimal'):
            self.get_Ic_spread()
        Ic_array, counts, Vg_optimal = self.Ic_array, self.JJ_counts, self.Vg_optimal

        bin_width = np.diff(Ic_array).mean()  # 平均宽度
        bins = np.append(Ic_array - bin_width / 2, Ic_array[-1] + bin_width / 2)  # 左右扩展

        plt.figure(figsize=(8, 5))
        plt.hist(Ic_array, bins=bins, weights=counts, edgecolor='black', alpha=0.7)

        # 改变x轴的刻度
        Ic_suffix, Ic_multiplier = self.number_suffix(Ic_array.max())
        #Ic_array = Ic_array / Ic_multiplier
        plt.xticks(Ic_array, [f'{Ic/Ic_multiplier:.5g}' for Ic in Ic_array])
        plt.xlim(Ic_array[0] - bin_width, Ic_array[-1] + bin_width)

        # 添加标题和轴标签
        plt.title(self.filename+f' 预估V_g={Vg_optimal*1e3:.3f}mV', fontsize=14)
        plt.xlabel("Ic(" + Ic_suffix + "A)", fontsize=12)
        plt.ylabel(f"结的数目(共{self.num_JJ}个)", fontsize=12)
        if len(Ic_array) > 15:
            plt.xticks(rotation=45)

        # 显示网格
        plt.grid(axis='y', linestyle='--', alpha=0.7)

        if save_fig:
            figname = os.path.splitext(self.filename)[0] + '_Ic_spread.png'
            plt.savefig(self.file_path.replace(self.filename, figname))

        plt.show()

    def plot_Ic_spread_JJs(self, save_fig: bool=False):
        if self.curve_type != 'JJs':
            return None
        if not hasattr(self, 'Ic_listp') or not hasattr(self, 'Ic_listm'):
            self.get_Ic()
        I, V = self.I_data, self.V_data
        Ic_listp, Ic_listm = self.Ic_listp, self.Ic_listm

        #data unit convert for plot
        I_plot_suffix, I_plot_multiplier = self.number_suffix(I.max())
        V_plot_suffix, V_plot_multiplier = self.number_suffix(V.max()*10)
        I_plot = I / I_plot_multiplier
        V_plot = V / V_plot_multiplier

        colors = plt.cm.viridis(np.linspace(0, 0.8, max(len(Ic_listp), len(Ic_listm))))
        # 左右两个子图, 分别画正负向的Ic分布
        fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 6))
        # 正向Ic分布
        ax1.plot(V_plot, I_plot, 'o', markersize=2, label='data')
        ax1.set_xlim(left=-V_plot.max()*0.3, right=V_plot.max()*1.1)
        for n, Ic in enumerate(Ic_listp):
            Ic_plot = Ic / I_plot_multiplier
            ax1.hlines(Ic_plot, -V_plot.max()*0.2, V_plot.max(), linestyles='dashed', color=colors[n], label=f'Ic={Ic/1e-6:.4g} uA')
            ax1.text(-V_plot.max()*0.29, Ic_plot, f'Ic={Ic/1e-6:.4g} uA', fontsize=10, color=colors[n])
        ax1.set_ylim(bottom=Ic_listp[0]/I_plot_multiplier*0.8, top=Ic_listp[-1]/I_plot_multiplier*1.1)
        ax1.set_title('Positive Ic Distribution')
        ax1.set_xlabel('V(' + V_plot_suffix + 'V)')
        ax1.set_ylabel('I(' + I_plot_suffix + 'A)')
        ax1.legend()
        ax1.grid()
        # 负向Ic分布
        ax2.plot(V_plot, I_plot, 'o', markersize=2, label='data')
        ax2.set_xlim(left=V_plot.min()*1.1, right=-V_plot.min()*0.3)
        for n, Ic in enumerate(Ic_listm[::-1]):
            Ic_plot = Ic / I_plot_multiplier
            ax2.hlines(Ic_plot, V_plot.min(), -V_plot.min()*0.2, linestyles='dashed', color=colors[n], label=f'-Ic={Ic/1e-6:.4g} uA')
            ax2.text(-V_plot.min()*0.21, Ic_plot, f'-Ic={Ic/1e-6:.4g} uA', fontsize=10, color=colors[n])
        ax2.set_ylim(bottom=Ic_listm[0]/I_plot_multiplier*1.1, top=Ic_listm[-1]/I_plot_multiplier*0.8)
        ax2.set_title('Negative Ic Distribution')
        ax2.set_xlabel('V(' + V_plot_suffix + 'V)')
        ax2.set_ylabel('I(' + I_plot_suffix + 'A)')
        ax2.legend()
        ax2.grid()
        plt.suptitle(self.filename)
        plt.tight_layout()
        if save_fig:
            figname = os.path.splitext(self.filename)[0] + '_Ic_spread_JJs.png'
            plt.savefig(self.file_path.replace(self.filename, figname))
        plt.show()


    def number_suffix(self, num: float) -> tuple[str, float]:
        """
        计算一个数的量级. 
        返回一个数值的单位后缀和乘数. 例如: 1.23e-6 -> ('u', 1e-6)

        Parameters:
            num(float): 待计算量级的数.

        Returns:
            suffix(str): 数值的单位后缀.
            multiplier(float): 数值的乘数.
        """
        num_abs = abs(num)
        if num_abs > 1 or num_abs==0:
            for (multiplier,suffix) in zip([1, 1e3, 1e6, 1e9, 1e12], ['', 'k', 'M', 'G', 'T']):
                if num_abs < 1000:
                    return (suffix, multiplier)
                num_abs /= 1000
        else:
            for (multiplier,suffix) in zip([1, 1e-3, 1e-6, 1e-9, 1e-12, 1e-15], ['', 'm', 'u', 'n', 'p', 'f']):
                if num_abs >= 1:
                    return (suffix, multiplier)
                num_abs *= 1000

    def input_check(self):
        """
        检查输入参数是否合法.
        """
        if not isinstance(self.file_path, str):
            raise ValueError("file_path must be a string.")
        if not isinstance(self.data_type, str):
            raise ValueError("data_type must be a string.")
        if self.data_type not in self.ALLOWED_DATA_TYPE:
            raise ValueError("data_type must be 'IV' or 'VI'.")
        if not isinstance(self.I_unit, str):
            raise ValueError("I_unit must be a string.")
        if not isinstance(self.V_unit, str):
            raise ValueError("V_unit must be a string.")
        if self.data_sep is not None and not isinstance(self.data_sep, str):
            raise ValueError("data_sep must be a string or None.")
        