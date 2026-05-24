from __future__ import annotations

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
import os
from IV_data_process.core import (
    DataLoadResult,
    IVAnalysisResults,
    IVSegment,
    IssueCode,
    OffsetResult,
    PipelineConfig,
    PipelineRunResult,
    ResultIssue,
    ResultStatus,
    SegmentResult,
)
from IV_data_process.io import read_iv_file, get_separator, IV_unit_convert
from IV_data_process.preprocess import (
    IVdata_split_4_segments_func,
    remove_V_offset_func,
)
from IV_data_process.plotting import (
    plot_IV_func,
    plot_Ic_spread_func,
    plot_Ic_spread_JJs_func,
)
from IV_data_process.service.pipeline import run_pipeline as run_structured_pipeline
from IV_data_process.service.result_adapters import (
    run_classification,
    run_ic_analysis,
    run_ic_list_analysis,
    run_ic_spread_analysis,
    run_resistance_fit,
    run_rsg_analysis,
    run_vg_analysis,
)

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

    @staticmethod
    def _segments_to_result(segms: list[dict] | None) -> SegmentResult:
        """把旧的分段字典列表转换为结构化分段结果对象。"""

        if not segms:
            return SegmentResult(
                status=ResultStatus.INSUFFICIENT_DATA,
                issue=ResultIssue(
                    code=IssueCode.EMPTY_SEGMENT,
                    message="分段结果为空。",
                ),
            )

        return SegmentResult(
            status=ResultStatus.OK,
            segments=[
                IVSegment(i_data=np.array(seg["I"]), v_data=np.array(seg["V"]))
                for seg in segms
            ],
        )

    def _result_segments_to_legacy(self) -> list[dict]:
        """把结构化分段结果临时转换回旧的分段字典格式。"""

        if self.results.segments.status is not ResultStatus.OK:
            return []

        return [
            {"I": segment.i_data, "V": segment.v_data}
            for segment in self.results.segments.segments
        ]

    def __init__(
        self,
        file_path: str,
        data_type: str,
        I_unit: str = "A",
        V_unit: str = "V",
        data_sep: str = None,
        V_g: float = 2.8e-3,
        V_sg: float = 2.0e-3,
    ):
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
        self.config = PipelineConfig(
            data_type=data_type,
            i_unit=I_unit,
            v_unit=V_unit,
            data_sep=data_sep,
            v_g=V_g,
            v_sg=V_sg,
        )
        self.results = IVAnalysisResults()
        self.input_check()

    def _sync_attrs_from_config(self, config: PipelineConfig) -> None:
        """把配置对象中的关键字段同步回当前实例属性。"""

        self.data_type = config.data_type
        self.I_unit = config.i_unit
        self.V_unit = config.v_unit
        self.data_sep = config.data_sep
        self.V_g = config.v_g
        self.V_sg = config.v_sg
        self.n_convolve = config.n_convolve

    def run_pipeline(self, config: PipelineConfig = None) -> PipelineRunResult:
        """执行一轮完整分析，并将配置与结果收口到当前对象。"""

        active_config = config or self.config
        self.config = active_config
        self._sync_attrs_from_config(active_config)

        run_result = run_structured_pipeline(self.file_path, active_config)
        self.results = run_result.results
        self.config = run_result.config
        self._sync_attrs_from_config(self.config)

    def file_read(self):
        """
        根据file_path读取数据文件, 得到self.I, self.V两个数组(量纲为A, V), 同时还会保存原始数据在self.I_raw, self.V_raw的两个数组中.
        """
        self.I_data, self.V_data, self.I_raw, self.V_raw, self.data_sep = read_iv_file(
            self.file_path, self.data_type, self.I_unit, self.V_unit, self.data_sep
        )
        self.results.load = DataLoadResult(
            status=ResultStatus.OK,
            i_data=self.I_data,
            v_data=self.V_data,
            i_raw=self.I_raw,
            v_raw=self.V_raw,
            data_sep=self.data_sep,
            i_offset_removed=False,
            v_offset_removed=False,
        )
        return (self.I_data, self.V_data, self.I_raw, self.V_raw)

    def IV_unit_convert(
        self, I_raw: np.ndarray, V_raw: np.ndarray, I_unit: str, V_unit: str
    ) -> tuple[np.ndarray, np.ndarray]:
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
        V_data_new, V_offset, V_noise = remove_V_offset_func(
            self.I_data, self.V_data, V_offset_threshold
        )
        self.V_noise = V_noise
        self.V_offset = V_offset
        self.V_data = V_data_new
        if self.results.load.status is ResultStatus.OK:
            self.results.load.v_data = self.V_data
            self.results.load.v_offset_removed = True
        self.results.offset = OffsetResult(
            status=ResultStatus.OK,
            v_offset=V_offset,
            v_noise=V_noise,
        )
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
        segms = self._result_segments_to_legacy()
        if not segms:
            self.IVdata_split_4_segments(self.I_data, self.V_data)
            segms = self._result_segments_to_legacy()
        if self.curve_type == 'JJa' or self.curve_type == 'JJu':
            I_calarray = np.concatenate([segms[1]['I'], segms[3]['I']])
            V_calarray = np.concatenate([segms[1]['V'], segms[3]['V']])
            print(len(I_calarray[I_calarray > 0]), len(I_calarray[I_calarray < 0]))
        else:
            I_calarray = self.I_data
            V_calarray = self.V_data
        # 按照I递增来排序, 因为后面插值要求递增
        # I_calarray, V_calarray = zip(*sorted(zip(I_calarray, V_calarray), key=lambda x: x[0]))
        # I_calarray, V_calarray = np.array(I_calarray), np.array(V_calarray)
        # plt.figure()
        # plt.plot(V_calarray, I_calarray, 'o-', markersize=3)
        # plt.show()

        if len(I_calarray[I_calarray > 0]) < 2 or len(I_calarray[I_calarray < 0]) < 2:
            # 如果是半边扫描的数据, 即I>0或I<0的数据点不足2个, 则只根据I最接近0的两个点来计算V_offset.
            I_calarray = I_calarray[np.argsort(abs(I_calarray))[:2]]
            V_calarray = V_calarray[np.argsort(abs(I_calarray))[:2]]
            V_offset = np.mean(V_calarray)
            if (
                abs(V_offset) < V_offset_threshold
                and abs(V_offset) < 0.01 * abs(V_calarray).max()
            ):
                V_offset = 0.0
            self.V_data = self.V_data - V_offset
            self.V_offset = V_offset
            self.I_offset = 0.0
            if self.results.load.status is ResultStatus.OK:
                self.results.load.v_data = self.V_data
                self.results.load.i_data = self.I_data
                self.results.load.v_offset_removed = True
                self.results.load.i_offset_removed = False
            self.results.offset = OffsetResult(
                status=ResultStatus.OK,
                v_offset=V_offset,
                i_offset=0.0,
            )
            print('V_offset calculated from two branches:', V_offset)
            self.IVdata_split_4_segments(self.I_data, self.V_data)
            return V_offset, 0.0

        # 去除I_calarray和V_calarray中符号相异的点
        mask = (I_calarray >= 0) & (V_calarray >= 0) | (I_calarray <= 0) & (
            V_calarray <= 0
        )
        I_calarray = I_calarray[mask]
        V_calarray = V_calarray[mask]

        # 长度小的作为对照组, 长度大的作为数据处理组
        if len(I_calarray[I_calarray > 0]) <= len(I_calarray[I_calarray < 0]):
            I_control = I_calarray[I_calarray > 0]
            V_control = V_calarray[I_calarray > 0]
            I_process = I_calarray[I_calarray < 0]
            V_process = V_calarray[I_calarray < 0]
        else:
            I_control = I_calarray[I_calarray < 0]
            V_control = V_calarray[I_calarray < 0]
            I_process = I_calarray[I_calarray > 0]
            V_process = V_calarray[I_calarray > 0]

        # 先粗矫一轮offset, 根据对照组的最远点, 找到数据处理组中最接近的点, 计算两者的平均值作为粗矫offset
        V_offset_rough = 0.0
        pass

        # 对于对照组中的每个I, 在数据处理组中进行插值, 然后记录结果差, 插值用的I必须在±90%范围内
        V_offs = []
        sort_indeices = np.argsort(I_process)
        I_process, V_process = I_process[sort_indeices], V_process[sort_indeices]
        for i, v in zip(I_control, V_control):
            mask = (abs(I_process) > abs(i * 0.9)) & (abs(I_process) < abs(i * 1.1))
            # print(i,I_process)
            if len(I_process[mask]) >= 2:
                V_interp = np.interp(-i, I_process[mask], V_process[mask])
                # print(i,v,V_interp)
                V_offs.append(0.5 * (v + V_interp))
        # 去除离群点
        V_offs = np.array(V_offs)
        V_offs = V_offs[abs(V_offs - np.mean(V_offs)) < 2 * np.std(V_offs)]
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
            mask = (abs(V_process) > abs(v * 0.9)) & (abs(V_process) < abs(v * 1.1))
            if len(V_process[mask]) >= 2:
                I_interp = np.interp(-v, V_process[mask], I_process[mask])
                I_offs.append(0.5 * (i + I_interp))
        I_offset = np.mean(I_offs) if len(I_offs) > 0 else 0.0
        # if abs(I_offset) < I_offset_threshold and abs(I_offset) < 0.01*abs(self.I_data).max():
        #     I_offset = 0.0
        self.I_data = self.I_data - I_offset
        self.I_offset = I_offset
        if self.results.load.status is ResultStatus.OK:
            self.results.load.v_data = self.V_data
            self.results.load.i_data = self.I_data
            self.results.load.v_offset_removed = True
            self.results.load.i_offset_removed = True
        self.results.offset = OffsetResult(
            status=ResultStatus.OK,
            v_offset=V_offset,
            i_offset=I_offset,
        )
        print('I_offset calculated from two branches:', I_offset)
        print(f'V_offset/I_offset: {V_offset/I_offset}')
        self.IVdata_split_4_segments(self.I_data, self.V_data)

    def curve_classifier(self) -> str:
        """
        判断IV曲线的类型, 并返回.
        """
        segms = getattr(self, 'segms', None)
        result = run_classification(
            self.I_data,
            self.V_data,
            self.V_g,
            segms=segms,
        )
        self.results.classification = result
        curve_type = result.curve_type or getattr(self, 'curve_type', None) or 'R'
        self.curve_type = curve_type
        return curve_type

    def get_Vg(self) -> float:
        """
        根据正向扫描的回滞段得到Vg值.
        """
        segms = self._result_segments_to_legacy()
        if not segms:
            self.IVdata_split_4_segments(self.I_data, self.V_data)
            segms = self._result_segments_to_legacy()
        result = run_vg_analysis(self.curve_type, segms)
        self.results.vg = result
        return result.vg if result.vg is not None else 0.0

    def get_Ic(self, Ic_ests: list = [None, None]) -> tuple[float, float]:

        n_convolve = getattr(self, 'n_convolve', 1)
        segms = self._result_segments_to_legacy()
        if not segms:
            self.IVdata_split_4_segments(self.I_data, self.V_data)
            segms = self._result_segments_to_legacy()
        result = run_ic_analysis(
            self.curve_type,
            self.I_data,
            self.V_data,
            n_convolve,
            segms,
            Ic_ests,
        )
        self.results.ic = result

        Ic_fitp = result.ic_fitp if result.ic_fitp is not None else 0.0
        Ic_fitm = result.ic_fitm if result.ic_fitm is not None else 0.0

        self.Ic_fitp, self.Ic_fitm = (Ic_fitp, Ic_fitm)
        self.fit_result[0], self.fit_result[1] = (Ic_fitp, Ic_fitm)
        if self.curve_type == 'JJs':
            self.get_Ic_list(Ic_fitp, Ic_fitm)
        return (Ic_fitp, Ic_fitm)

    def get_Ic_list(
        self, Ic_fitp: float, Ic_fitm: float, Ic_interval: float = 5e-05
    ) -> list:
        result = run_ic_list_analysis(
            self.curve_type,
            self._result_segments_to_legacy(),
            Ic_fitp,
            Ic_fitm,
            Ic_interval,
        )
        self.results.ic = result
        p_list = result.ic_listp
        m_list = result.ic_listm
        self.Ic_listp = p_list
        self.Ic_listm = m_list
        return [p_list, m_list]

    def fit_R(self) -> tuple[float, float, float, float]:
        Ic_listp = getattr(self, 'Ic_listp', None)
        Ic_listm = getattr(self, 'Ic_listm', None)
        num_JJ = getattr(self, 'num_JJ', None)
        if self.curve_type == 'JJs' and (
            Ic_listp is None or Ic_listm is None or num_JJ is None
        ):
            self.get_Ic_list(self.Ic_fitp, self.Ic_fitm)
            Ic_listp = self.Ic_listp
            Ic_listm = self.Ic_listm
        if self.curve_type == 'JJa' and num_JJ is None:
            self.get_Ic_spread()
            print(self.num_JJ)
            num_JJ = self.num_JJ

        result = run_resistance_fit(
            self.curve_type,
            self.I_data,
            self.V_data,
            self.V_g,
            ic_fitp=self.Ic_fitp,
            ic_fitm=self.Ic_fitm,
            ic_listp=Ic_listp,
            ic_listm=Ic_listm,
            num_jj=num_JJ if num_JJ is not None else 1,
        )
        self.results.resistance = result
        R_fitp = result.r_fitp if result.r_fitp is not None else 0.0
        R_fitm = result.r_fitm if result.r_fitm is not None else 0.0
        Vintcp_p = result.vintcp_p if result.vintcp_p is not None else 0.0
        Vintcp_m = result.vintcp_m if result.vintcp_m is not None else 0.0
        (
            self.fit_result[2],
            self.fit_result[3],
            self.fit_result[4],
            self.fit_result[5],
        ) = (R_fitp, R_fitm, Vintcp_p, Vintcp_m)
        self.R_fitp, self.R_fitm, self.Vintcp_p, self.Vintcp_m = (
            R_fitp,
            R_fitm,
            Vintcp_p,
            Vintcp_m,
        )
        return (R_fitp, R_fitm, Vintcp_p, Vintcp_m)

    def get_Rsg(self) -> tuple[float, float, float, float, float, float]:
        """
        Returns:
            tuple (float, float, float, float, float, float):
            Rsg_p, V1_p, V2_p, Rsg_m, V1_m, V2_m.
            分别是正负向的subgap电阻和选取电压点的值.
        """
        segms = self._result_segments_to_legacy()
        if not segms:
            self.IVdata_split_4_segments(self.I_data, self.V_data)
            segms = self._result_segments_to_legacy()
        result = run_rsg_analysis(self.curve_type, segms, self.V_sg)
        self.results.rsg = result
        if result.status is ResultStatus.OK:
            self.Rsg_p, self.Rsg_m = (result.rsg_p, result.rsg_m)
            self.Rsg_result = (
                result.rsg_p,
                result.v1_p,
                result.v2_p,
                result.rsg_m,
                result.v1_m,
                result.v2_m,
            )
        else:
            self.Rsg_result = (0.0, 0.0, 0.0, 0.0, 0.0, 0.0)
        return self.Rsg_result

    def get_Ic_spread(
        self, sigma: float = 0.02, print_info: bool = False
    ) -> tuple[np.ndarray, list, float]:
        segms = self._result_segments_to_legacy()
        result = run_ic_spread_analysis(
            self.curve_type, segms, self.V_g, sigma, print_info
        )
        self.results.ic_spread = result
        Ic_array = result.ic_array if result.ic_array is not None else np.array([])
        counts = result.jj_counts
        Vg_optimal = result.vg_optimal if result.vg_optimal is not None else self.V_g
        if result.num_jj is not None:
            num_JJ = result.num_jj
        else:
            num_JJ = 0 if self.curve_type == 'R' else 1
        self.Vg_optimal = Vg_optimal
        self.JJ_counts = counts
        self.num_JJ = num_JJ
        self.Ic_array = Ic_array
        return (Ic_array, counts, Vg_optimal)

    def IVdata_split_4_segments(
        self, I_data: np.ndarray, V_data: np.ndarray
    ) -> list[dict, dict, dict, dict]:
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
        self.results.segments = self._segments_to_result(segms)
        return segms

    def Vdata_correct(self):
        """
        矫正V_data的正负号. 确保I和V的符号一致, 即电阻是正数. 矫正的条件是I在正值或者负值时, V的值不是正值或者负值. 如果之前IV已经分成了四段, 还需要重新分段.
        """
        I = self.I_data
        V = self.V_data
        if np.mean(V[I > 0]) < 0 or np.mean(V[I < 0]) > 0:
            self.V_data = -self.V_data
            if self.results.load.status is ResultStatus.OK:
                self.results.load.v_data = self.V_data
            if hasattr(self, 'I_segms'):
                self.IVdata_split_4_segments(self.I_data, self.V_data)
            print("The sign of V_data is corrected.")

    def plot_IV(self, linestyle=None, save_fig: bool = False):
        """
        画IV曲线图, 根据I_data和V_data而不是I_raw和V_raw. 画图时会根据IV曲线的类型, 临界电流, R拟合结果, V_g等信息进行标注. 画图时会自动调整电流和电压的单位, 使得数值不会太大或太小.

        Parameters:
            linestyle(str): 画图的线型, 默认为None, 即JJo和R是数据点, JJu是实线.
            save_fig(bool): 是否保存图片, 默认为False.
        """
        Rsg_p = getattr(self, 'Rsg_p', None)
        Rsg_m = getattr(self, 'Rsg_m', None)
        Vg_optimal = getattr(self, 'Vg_optimal', None)
        num_JJ = getattr(self, 'num_JJ', None)

        plot_IV_func(
            self.I_data,
            self.V_data,
            self.fit_result,
            self.curve_type,
            self.V_g,
            self.filename,
            self.file_path,
            Rsg_p,
            Rsg_m,
            Vg_optimal,
            num_JJ,
            linestyle,
            save_fig,
        )
        return None

    def plot_Ic_spread(self, save_fig: bool = False):
        if self.curve_type not in ['JJa', 'JJs']:
            return None
        if self.curve_type == 'JJs':
            self.plot_Ic_spread_JJs(save_fig=save_fig)
            return None

        if not hasattr(self, 'Vg_optimal'):
            self.get_Ic_spread()

        plot_Ic_spread_func(
            self.Ic_array,
            self.JJ_counts,
            self.Vg_optimal,
            self.num_JJ,
            self.filename,
            self.file_path,
            save_fig,
        )

    def plot_Ic_spread_JJs(self, save_fig: bool = False):
        if self.curve_type != 'JJs':
            return None
        if not hasattr(self, 'Ic_listp') or not hasattr(self, 'Ic_listm'):
            self.get_Ic()

        plot_Ic_spread_JJs_func(
            self.I_data,
            self.V_data,
            self.Ic_listp,
            self.Ic_listm,
            self.filename,
            self.file_path,
            save_fig,
        )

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
