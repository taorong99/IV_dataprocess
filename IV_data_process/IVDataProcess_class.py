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

    当前类同时承担两类职责：

    1. 保存输入配置与工作数据，例如 `file_path` 和 `self.results.load`
    2. 通过 `self.results` 承载结构化分析结果

    分析结果不再散挂在 `self.xxx` 上，而是统一收口到
    `IVAnalysisResults` 中。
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

    def _require_load_result(self) -> DataLoadResult:
        """确保加载结果已存在，并返回工作数据承载对象。"""

        if self.results.load.status is not ResultStatus.OK:
            raise RuntimeError("工作数据尚不可用，请先执行 file_read() 或 run_pipeline()。")
        return self.results.load

    def _get_i_data(self) -> np.ndarray:
        """读取当前工作电流数据。"""

        load = self._require_load_result()
        if load.i_data is None:
            raise RuntimeError("当前工作电流数据为空，请检查 self.results.load。")
        return load.i_data

    def _get_v_data(self) -> np.ndarray:
        """读取当前工作电压数据。"""

        load = self._require_load_result()
        if load.v_data is None:
            raise RuntimeError("当前工作电压数据为空，请检查 self.results.load。")
        return load.v_data

    def _get_i_raw(self) -> np.ndarray:
        """读取原始电流数据。"""

        load = self._require_load_result()
        if load.i_raw is None:
            raise RuntimeError("原始电流数据为空，请检查 self.results.load。")
        return load.i_raw

    def _get_v_raw(self) -> np.ndarray:
        """读取原始电压数据。"""

        load = self._require_load_result()
        if load.v_raw is None:
            raise RuntimeError("原始电压数据为空，请检查 self.results.load。")
        return load.v_raw

    @property
    def I_data(self) -> np.ndarray:
        return self._get_i_data()

    @I_data.setter
    def I_data(self, value: np.ndarray) -> None:
        self._require_load_result().i_data = value

    @property
    def V_data(self) -> np.ndarray:
        return self._get_v_data()

    @V_data.setter
    def V_data(self, value: np.ndarray) -> None:
        self._require_load_result().v_data = value

    @property
    def I_raw(self) -> np.ndarray:
        return self._get_i_raw()

    @I_raw.setter
    def I_raw(self, value: np.ndarray) -> None:
        self._require_load_result().i_raw = value

    @property
    def V_raw(self) -> np.ndarray:
        return self._get_v_raw()

    @V_raw.setter
    def V_raw(self, value: np.ndarray) -> None:
        self._require_load_result().v_raw = value

    def _ensure_segments(self) -> list[dict]:
        """确保结构化分段结果已就绪，并返回旧格式分段供底层函数复用。"""

        segms = self._result_segments_to_legacy()
        if segms:
            return segms

        self.IVdata_split_4_segments(self._get_i_data(), self._get_v_data())
        return self._result_segments_to_legacy()

    def _get_curve_type(self) -> str | None:
        """从结构化结果中读取当前曲线类型。"""

        return self.results.classification.curve_type

    def _ensure_curve_type(self) -> str:
        """确保曲线类型已经完成一次分类，并返回有效类型。"""

        if self.results.classification.status is ResultStatus.NOT_RUN:
            self.curve_classifier()

        curve_type = self.results.classification.curve_type
        if curve_type is not None:
            return curve_type

        raise RuntimeError("曲线类型尚不可用，请检查 self.results.classification。")

    def _build_fit_result_array(self) -> np.ndarray:
        """从结构化结果构造旧绘图函数所需的六元拟合数组。"""

        return np.array(
            [
                self.results.ic.ic_fitp if self.results.ic.ic_fitp is not None else 0.0,
                self.results.ic.ic_fitm if self.results.ic.ic_fitm is not None else 0.0,
                self.results.resistance.r_fitp
                if self.results.resistance.r_fitp is not None
                else 0.0,
                self.results.resistance.r_fitm
                if self.results.resistance.r_fitm is not None
                else 0.0,
                self.results.resistance.vintcp_p
                if self.results.resistance.vintcp_p is not None
                else 0.0,
                self.results.resistance.vintcp_m
                if self.results.resistance.vintcp_m is not None
                else 0.0,
            ]
        )

    def _get_num_jj(self) -> int | None:
        """从结构化结果中读取结数量，并保留旧流程需要的默认语义。"""

        if self.results.ic_spread.num_jj is not None:
            return self.results.ic_spread.num_jj

        curve_type = self._get_curve_type()
        if curve_type is None:
            return None
        if curve_type == "R":
            return 0
        if curve_type == "JJs":
            return None
        return 1

    def __init__(
        self,
        file_path: str,
        data_type: str,
        I_unit: str = "A",
        V_unit: str = "V",
        data_sep: str = None,
        V_g: float = 2.8e-3,
        V_sg: float = 2.0e-3,
        rsg_method: str = "static",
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
            V_sg(float): Rsg 目标电压幅值，单位 V，默认 2e-3.
            rsg_method(str): Rsg 计算方式，static（默认）或 differential.
        """
        self.file_path = file_path
        self.data_type = data_type
        self.I_unit = I_unit
        self.V_unit = V_unit
        self.data_sep = data_sep
        self.V_g = V_g
        self.V_sg = V_sg
        self.rsg_method = rsg_method
        self.filename = os.path.basename(file_path)
        self.V_offset = 0.0
        self.config = PipelineConfig(
            data_type=data_type,
            i_unit=I_unit,
            v_unit=V_unit,
            data_sep=data_sep,
            v_g=V_g,
            v_sg=V_sg,
            rsg_method=rsg_method,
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
        self.rsg_method = config.rsg_method
        self.n_convolve = config.n_convolve

    def run_pipeline(self, config: PipelineConfig = None) -> None:
        """执行一轮完整分析，并将配置与结果收口到当前对象。"""

        active_config = config or self.config
        self.config = active_config
        self._sync_attrs_from_config(active_config)

        self.results = run_structured_pipeline(self.file_path, active_config)
        self._sync_attrs_from_config(self.config)

    def file_read(self):
        """
        根据 `file_path` 读取数据文件，并将当前工作数据与原始数据
        统一写入 `self.results.load`。
        """
        i_data, v_data, i_raw, v_raw, data_sep = read_iv_file(
            self.file_path, self.data_type, self.I_unit, self.V_unit, self.data_sep
        )
        self.data_sep = data_sep
        self.results.load = DataLoadResult(
            status=ResultStatus.OK,
            i_data=i_data,
            v_data=v_data,
            i_raw=i_raw,
            v_raw=v_raw,
            data_sep=data_sep,
            i_offset_removed=False,
            v_offset_removed=False,
        )
        return (i_data, v_data, i_raw, v_raw)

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
        load = self._require_load_result()
        V_data_new, V_offset, V_noise = remove_V_offset_func(
            load.i_data, load.v_data, V_offset_threshold
        )
        self.V_noise = V_noise
        self.V_offset = V_offset
        load.v_data = V_data_new
        load.v_offset_removed = True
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
        curve_type = self._ensure_curve_type()
        segms = self._ensure_segments()
        load = self._require_load_result()
        i_data = self._get_i_data()
        v_data = self._get_v_data()
        if curve_type == 'JJa' or curve_type == 'JJu':
            I_calarray = np.concatenate([segms[1]['I'], segms[3]['I']])
            V_calarray = np.concatenate([segms[1]['V'], segms[3]['V']])
            print(len(I_calarray[I_calarray > 0]), len(I_calarray[I_calarray < 0]))
        else:
            I_calarray = i_data
            V_calarray = v_data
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
            v_data = v_data - V_offset
            self.V_offset = V_offset
            self.I_offset = 0.0
            load.v_data = v_data
            load.i_data = i_data
            load.v_offset_removed = True
            load.i_offset_removed = False
            self.results.offset = OffsetResult(
                status=ResultStatus.OK,
                v_offset=V_offset,
                i_offset=0.0,
            )
            print('V_offset calculated from two branches:', V_offset)
            self.IVdata_split_4_segments(i_data, v_data)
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
        # if abs(V_offset) < V_offset_threshold and abs(V_offset) < 0.01*abs(v_data).max():
        #     V_offset = 0.0
        # self.V_offset = V_offset
        v_data = v_data - V_offset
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
        # if abs(I_offset) < I_offset_threshold and abs(I_offset) < 0.01*abs(i_data).max():
        #     I_offset = 0.0
        i_data = i_data - I_offset
        self.I_offset = I_offset
        load.v_data = v_data
        load.i_data = i_data
        load.v_offset_removed = True
        load.i_offset_removed = True
        self.results.offset = OffsetResult(
            status=ResultStatus.OK,
            v_offset=V_offset,
            i_offset=I_offset,
        )
        print('I_offset calculated from two branches:', I_offset)
        print(f'V_offset/I_offset: {V_offset/I_offset}')
        self.IVdata_split_4_segments(i_data, v_data)

    def curve_classifier(self) -> str | None:
        """
        判断IV曲线的类型, 并返回.
        """
        segms = self._result_segments_to_legacy() or None
        result = run_classification(
            self._get_i_data(),
            self._get_v_data(),
            self.V_g,
            segms=segms,
            curve_type_override=self.config.curve_type_override,
        )
        self.results.classification = result
        return result.curve_type

    def get_Vg(self) -> tuple[float, float]:
        """
        根据正向/负向扫描的回滞段得到Vg值.
        """
        curve_type = self._ensure_curve_type()
        segms = self._ensure_segments()
        result = run_vg_analysis(curve_type, segms)
        self.results.vg = result
        Vg_fitp = result.vg_fitp if result.vg_fitp is not None else 0.0
        Vg_fitm = result.vg_fitm if result.vg_fitm is not None else 0.0
        return Vg_fitp, Vg_fitm

    def get_Ic(self, Ic_ests: list = [None, None]) -> tuple[float, float]:

        n_convolve = getattr(self, 'n_convolve', 1)
        curve_type = self._ensure_curve_type()
        segms = self._ensure_segments()
        result = run_ic_analysis(
            curve_type,
            self._get_i_data(),
            self._get_v_data(),
            n_convolve,
            segms,
            Ic_ests,
        )
        self.results.ic = result

        Ic_fitp = result.ic_fitp if result.ic_fitp is not None else 0.0
        Ic_fitm = result.ic_fitm if result.ic_fitm is not None else 0.0

        if curve_type == 'JJs':
            self.get_Ic_list(Ic_fitp, Ic_fitm)
        return (Ic_fitp, Ic_fitm)

    def get_Ic_list(
        self, Ic_fitp: float, Ic_fitm: float, Ic_interval: float = 5e-05
    ) -> list:
        curve_type = self._ensure_curve_type()
        result = run_ic_list_analysis(
            curve_type,
            self._ensure_segments(),
            Ic_fitp,
            Ic_fitm,
            Ic_interval,
        )
        self.results.ic = result
        return [result.ic_listp, result.ic_listm]

    def fit_R(self) -> tuple[float, float, float, float]:
        curve_type = self._ensure_curve_type()
        if self.results.ic.status is ResultStatus.NOT_RUN:
            self.get_Ic(Ic_ests=getattr(self.config, "ic_ests", [None, None]))

        ic_fitp = self.results.ic.ic_fitp if self.results.ic.ic_fitp is not None else 0.0
        ic_fitm = self.results.ic.ic_fitm if self.results.ic.ic_fitm is not None else 0.0
        ic_listp = self.results.ic.ic_listp or None
        ic_listm = self.results.ic.ic_listm or None
        num_jj = self._get_num_jj()

        if curve_type == 'JJs' and (not ic_listp or not ic_listm):
            self.get_Ic_list(ic_fitp, ic_fitm)
            ic_listp = self.results.ic.ic_listp or None
            ic_listm = self.results.ic.ic_listm or None

        if curve_type == 'JJa' and self.results.ic_spread.status is ResultStatus.NOT_RUN:
            self.get_Ic_spread()
            num_jj = self._get_num_jj()

        result = run_resistance_fit(
            curve_type,
            self._get_i_data(),
            self._get_v_data(),
            self.V_g,
            ic_fitp=ic_fitp,
            ic_fitm=ic_fitm,
            ic_listp=ic_listp,
            ic_listm=ic_listm,
            num_jj=num_jj if num_jj is not None else 1,
        )
        self.results.resistance = result
        R_fitp = result.r_fitp if result.r_fitp is not None else 0.0
        R_fitm = result.r_fitm if result.r_fitm is not None else 0.0
        Vintcp_p = result.vintcp_p if result.vintcp_p is not None else 0.0
        Vintcp_m = result.vintcp_m if result.vintcp_m is not None else 0.0
        return (R_fitp, R_fitm, Vintcp_p, Vintcp_m)

    def get_Rsg(self) -> None:
        """计算并更新结构化 Rsg 结果。"""

        curve_type = self._ensure_curve_type()
        segms = self._ensure_segments()
        result = run_rsg_analysis(curve_type, segms, self.V_sg, self.rsg_method)
        self.results.rsg = result
        return None

    def get_Ic_spread(
        self, sigma: float = 0.02, print_info: bool = False
    ) -> tuple[np.ndarray, list, float]:
        curve_type = self._ensure_curve_type()
        segms = self._ensure_segments()
        result = run_ic_spread_analysis(
            curve_type, segms, self.V_g, sigma, print_info
        )
        self.results.ic_spread = result
        Ic_array = result.ic_array if result.ic_array is not None else np.array([])
        counts = result.jj_counts
        Vg_optimal = result.vg_optimal if result.vg_optimal is not None else self.V_g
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
        I = self._get_i_data()
        V = self._get_v_data()
        if np.mean(V[I > 0]) < 0 or np.mean(V[I < 0]) > 0:
            corrected_v = -V
            self.results.load.v_data = corrected_v
            if self.results.segments.status is ResultStatus.OK:
                self.IVdata_split_4_segments(I, corrected_v)
            print("The sign of V_data is corrected.")

    def plot_IV(self, linestyle=None, save_fig: bool = False):
        """
        画IV曲线图, 根据I_data和V_data而不是I_raw和V_raw. 画图时会根据IV曲线的类型, 临界电流, R拟合结果, Vg等信息进行标注. 画图时会自动调整电流和电压的单位, 使得数值不会太大或太小.

        Parameters:
            linestyle(str): 画图的线型, 默认为None, 即JJo和R是数据点, JJu是实线.
            save_fig(bool): 是否保存图片, 默认为False.
        """
        curve_type = self._ensure_curve_type()
        if curve_type == 'JJa' and self.results.ic_spread.status is ResultStatus.NOT_RUN:
            self.get_Ic_spread()
        if curve_type in ('JJu', 'JJa') and self.results.vg.status is ResultStatus.NOT_RUN:
            self.get_Vg()

        Rsg_p = self.results.rsg.rsg_p
        Rsg_m = self.results.rsg.rsg_m
        Vg_optimal = self.results.ic_spread.vg_optimal
        num_JJ = self._get_num_jj()
        Vg_fitp = self.results.vg.vg_fitp
        Vg_fitm = self.results.vg.vg_fitm

        plot_IV_func(
            self._get_i_data(),
            self._get_v_data(),
            self._build_fit_result_array(),
            curve_type,
            self.filename,
            self.file_path,
            Rsg_p,
            Rsg_m,
            Vg_optimal,
            num_JJ,
            linestyle,
            Vg_fitp,
            Vg_fitm,
            save_fig,
            V_sg=self.results.rsg.v_sg if self.results.rsg.v_sg is not None else self.V_sg,
            Isg_p=self.results.rsg.isg_p,
            Isg_m=self.results.rsg.isg_m,
            rsg_method=self.results.rsg.rsg_method,
        )
        return None

    def plot_Ic_spread(self, save_fig: bool = False):
        curve_type = self._ensure_curve_type()
        if curve_type not in ['JJa', 'JJs']:
            return None
        if curve_type == 'JJs':
            self.plot_Ic_spread_JJs(save_fig=save_fig)
            return None

        if self.results.ic_spread.status is ResultStatus.NOT_RUN:
            self.get_Ic_spread()

        plot_Ic_spread_func(
            self.results.ic_spread.ic_array,
            self.results.ic_spread.jj_counts,
            self.results.ic_spread.vg_optimal,
            self._get_num_jj(),
            self.filename,
            self.file_path,
            save_fig,
        )

    def plot_Ic_spread_JJs(self, save_fig: bool = False):
        curve_type = self._ensure_curve_type()
        if curve_type != 'JJs':
            return None
        if not self.results.ic.ic_listp or not self.results.ic.ic_listm:
            self.get_Ic()

        plot_Ic_spread_JJs_func(
            self._get_i_data(),
            self._get_v_data(),
            self.results.ic.ic_listp,
            self.results.ic.ic_listm,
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
