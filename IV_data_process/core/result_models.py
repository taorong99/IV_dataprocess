from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from .result_status import ResultIssue, ResultStatus


@dataclass
class DataLoadResult:
    """表示一次 IV 文件读取与原始列归一化的结果。

    这个对象对应当前散挂的：
    `I_data`、`V_data`、`I_raw`、`V_raw` 和 `data_sep`。
    其中 `i_offset_removed` / `v_offset_removed` 用于标记当前工作数据
    是否已经完成相应维度的 offset 修正。
    """

    status: ResultStatus = ResultStatus.NOT_RUN
    i_data: np.ndarray | None = None
    v_data: np.ndarray | None = None
    i_raw: np.ndarray | None = None
    v_raw: np.ndarray | None = None
    data_sep: str | None = None
    i_offset_removed: bool = False
    v_offset_removed: bool = False
    issue: ResultIssue | None = None


@dataclass
class OffsetResult:
    """表示偏移量估计与修正的结果。

    `v_offset` 和 `v_noise` 对应当前以电压偏移修正为主的流程，
    `i_offset` 预留给旧的电流/电压联合 offset 修正路径。
    """

    status: ResultStatus = ResultStatus.NOT_RUN
    v_offset: float | None = None
    i_offset: float | None = None
    v_noise: float | None = None
    issue: ResultIssue | None = None


@dataclass
class IVSegment:
    """表示一段切分后的 IV 支路数据。"""

    i_data: np.ndarray | None = None
    v_data: np.ndarray | None = None


@dataclass
class SegmentResult:
    """表示一次 IV 曲线分段的结果。

    `segments` 保留当前 `IVdata_split_4_segments()` 所使用的
    四段式约定，便于后续分类、Ic、Rsg、Ic spread 等分析复用。
    """

    status: ResultStatus = ResultStatus.NOT_RUN
    segments: list[IVSegment] = field(default_factory=list)
    issue: ResultIssue | None = None


@dataclass
class ClassificationResult:
    """表示曲线分类结果，例如 `R`、`JJu`、`JJo`、`JJa`。"""

    status: ResultStatus = ResultStatus.NOT_RUN
    curve_type: str | None = None
    source: str = "auto"
    issue: ResultIssue | None = None


@dataclass
class VgResult:
    """表示与 gap voltage 相关量的提取或估计结果。"""

    status: ResultStatus = ResultStatus.NOT_RUN
    vg: float | None = None
    issue: ResultIssue | None = None


@dataclass
class IcResult:
    """表示临界电流提取结果。

    `ic_fitp` 和 `ic_fitm` 对应当前的 `Ic_fitp/Ic_fitm`，
    `ic_listp` 和 `ic_listm` 预留给 `JJs` 等多结场景。
    """

    status: ResultStatus = ResultStatus.NOT_RUN
    ic_fitp: float | None = None
    ic_fitm: float | None = None
    ic_listp: list[float] = field(default_factory=list)
    ic_listm: list[float] = field(default_factory=list)
    n_convolve: int | None = None
    issue: ResultIssue | None = None


@dataclass
class ResistanceFitResult:
    """表示正常态电阻拟合及截距提取结果。"""

    status: ResultStatus = ResultStatus.NOT_RUN
    r_fitp: float | None = None
    r_fitm: float | None = None
    vintcp_p: float | None = None
    vintcp_m: float | None = None
    issue: ResultIssue | None = None


@dataclass
class RsgResult:
    """表示适用曲线类型下的亚能隙电阻提取结果。"""

    status: ResultStatus = ResultStatus.NOT_RUN
    v_sg: float | None = None
    rsg_p: float | None = None
    v1_p: float | None = None
    v2_p: float | None = None
    rsg_m: float | None = None
    v1_m: float | None = None
    v2_m: float | None = None
    issue: ResultIssue | None = None


@dataclass
class IcSpreadResult:
    """表示结阵 Ic spread 分析结果，主要用于 `JJa` 类型曲线。"""

    status: ResultStatus = ResultStatus.NOT_RUN
    ic_array: np.ndarray | None = None
    jj_counts: list[int] = field(default_factory=list)
    vg_optimal: float | None = None
    num_jj: int | None = None
    sigma: float | None = None
    issue: ResultIssue | None = None


@dataclass
class IVAnalysisResults:
    """表示一次完整 IV 分析流程的结构化结果总包。

    这个对象的目标，是逐步替代散挂在 `self.xxx` 上的各类结果字段，
    把中间结果和最终分析结果统一收口到一个稳定的数据结构中。
    """

    load: DataLoadResult = field(default_factory=DataLoadResult)
    offset: OffsetResult = field(default_factory=OffsetResult)
    segments: SegmentResult = field(default_factory=SegmentResult)
    classification: ClassificationResult = field(default_factory=ClassificationResult)
    vg: VgResult = field(default_factory=VgResult)
    ic: IcResult = field(default_factory=IcResult)
    resistance: ResistanceFitResult = field(default_factory=ResistanceFitResult)
    rsg: RsgResult = field(default_factory=RsgResult)
    ic_spread: IcSpreadResult = field(default_factory=IcSpreadResult)


@dataclass
class PipelineConfig:
    """表示一次 pipeline 运行所需的全部输入参数。

    设计原则很简单：只要这些参数中的任意一个发生变化，
    就重新跑整条 pipeline，而不是在 `IVDataProcess` 内部维护
    复杂的局部失效与重算规则。
    """

    data_type: str = "IV"
    i_unit: str = "A"
    v_unit: str = "V"
    data_sep: str | None = None
    v_g: float = 2.8e-3
    v_sg: float = 2.0e-3
    n_convolve: int = 1
    ic_ests: list[float | None] = field(default_factory=lambda: [None, None])
    ic_spread_sigma: float = 0.02
    curve_type_override: str | None = None
    run_rsg: bool = True
    run_ic_spread: bool = True


@dataclass
class PipelineRunResult:
    """表示一次 pipeline 执行后的顶层输出。"""

    file_path: str
    config: PipelineConfig
    results: IVAnalysisResults
