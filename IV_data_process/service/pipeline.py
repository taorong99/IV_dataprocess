from __future__ import annotations

import numpy as np

from IV_data_process.core import (
    DataLoadResult,
    IVAnalysisResults,
    IVSegment,
    OffsetResult,
    PipelineConfig,
    PipelineRunResult,
    ResultIssue,
    ResultStatus,
    SegmentResult,
)
from IV_data_process.io import read_iv_file
from IV_data_process.preprocess import (
    IVdata_split_4_segments_func,
    remove_V_offset_func,
)
from .result_adapters import (
    run_classification,
    run_ic_analysis,
    run_ic_list_analysis,
    run_ic_spread_analysis,
    run_resistance_fit,
    run_rsg_analysis,
    run_vg_analysis,
)


def _build_segment_result(segms: list[dict] | None) -> SegmentResult:
    """把旧的分段字典列表转换为结构化分段结果对象。"""

    if not segms:
        return SegmentResult(
            status=ResultStatus.INSUFFICIENT_DATA,
            issue=ResultIssue(
                code=None,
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


def _correct_v_sign(i_data: np.ndarray, v_data: np.ndarray) -> np.ndarray:
    """复用旧流程中的 Vdata_correct 规则。"""

    v_new = v_data.copy()
    if np.any(i_data > 0) and np.any(i_data < 0):
        if np.mean(v_new[i_data > 0]) < 0 or np.mean(v_new[i_data < 0]) > 0:
            v_new = -v_new
    return v_new


def run_pipeline(file_path: str, config: PipelineConfig) -> PipelineRunResult:
    """执行一条完整的 IV 数据分析 pipeline 并返回结构化结果。"""

    results = IVAnalysisResults()

    i_data, v_data, i_raw, v_raw, data_sep = read_iv_file(
        file_path,
        config.data_type,
        config.i_unit,
        config.v_unit,
        config.data_sep,
    )
    results.load = DataLoadResult(
        status=ResultStatus.OK,
        i_data=i_data,
        v_data=v_data,
        i_raw=i_raw,
        v_raw=v_raw,
        data_sep=data_sep,
        i_offset_removed=False,
        v_offset_removed=False,
    )

    v_data_new, v_offset, v_noise = remove_V_offset_func(i_data, v_data)
    results.offset = OffsetResult(
        status=ResultStatus.OK,
        v_offset=v_offset,
        v_noise=v_noise,
    )
    v_data = _correct_v_sign(i_data, v_data_new)
    results.load.v_data = v_data
    results.load.v_offset_removed = True

    segms = IVdata_split_4_segments_func(i_data, v_data)
    results.segments = _build_segment_result(segms)

    classification = run_classification(
        i_data,
        v_data,
        config.v_g,
        segms=segms,
        curve_type_override=config.curve_type_override,
    )
    results.classification = classification
    curve_type = classification.curve_type or config.curve_type_override or "R"

    results.vg = run_vg_analysis(curve_type, segms)

    ic_result = run_ic_analysis(
        curve_type,
        i_data,
        v_data,
        config.n_convolve,
        segms,
        config.ic_ests,
    )
    if curve_type == "JJs" and ic_result.status is ResultStatus.OK:
        ic_result = run_ic_list_analysis(
            curve_type,
            segms,
            ic_result.ic_fitp if ic_result.ic_fitp is not None else 0.0,
            ic_result.ic_fitm if ic_result.ic_fitm is not None else 0.0,
        )
        ic_result.n_convolve = config.n_convolve
    results.ic = ic_result

    ic_spread_result = run_ic_spread_analysis(
        curve_type,
        segms,
        config.v_g,
        sigma=config.ic_spread_sigma,
        print_info=False,
    )
    results.ic_spread = ic_spread_result

    results.resistance = run_resistance_fit(
        curve_type,
        i_data,
        v_data,
        config.v_g,
        ic_fitp=results.ic.ic_fitp if results.ic.ic_fitp is not None else 0.0,
        ic_fitm=results.ic.ic_fitm if results.ic.ic_fitm is not None else 0.0,
        ic_listp=results.ic.ic_listp,
        ic_listm=results.ic.ic_listm,
        num_jj=results.ic_spread.num_jj if results.ic_spread.num_jj is not None else 1,
    )

    if config.run_rsg:
        results.rsg = run_rsg_analysis(curve_type, segms, config.v_sg)
    else:
        results.rsg.status = ResultStatus.SKIPPED

    if not config.run_ic_spread:
        results.ic_spread.status = ResultStatus.SKIPPED

    return PipelineRunResult(
        file_path=file_path,
        config=config,
        results=results,
    )
