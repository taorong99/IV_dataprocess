from __future__ import annotations

import numpy as np

from IV_data_process.analysis import (
    classify_JJo_JJs,
    classify_curve,
    fit_R_func,
    get_Ic_func,
    get_Ic_list_func,
    get_Ic_spread_func,
    get_Rsg_func,
    get_Vg_func,
)
from IV_data_process.core import (
    ClassificationResult,
    IcResult,
    IcSpreadResult,
    IssueCode,
    ResistanceFitResult,
    ResultIssue,
    ResultStatus,
    RsgResult,
    VgResult,
)


def run_classification(
    i_data: np.ndarray,
    v_data: np.ndarray,
    v_g: float,
    segms: list[dict] | None = None,
    curve_type_override: str | None = None,
) -> ClassificationResult:
    """将曲线分类纯函数包装为结构化结果对象。"""

    if curve_type_override is not None:
        return ClassificationResult(
            status=ResultStatus.OK,
            curve_type=curve_type_override,
            source="override",
        )

    try:
        curve_type = classify_curve(i_data, v_data, v_g)
        if curve_type == "JJo":
            if segms:
                curve_type = classify_JJo_JJs(i_data, v_data, v_g, segms)
            else:
                return ClassificationResult(
                    status=ResultStatus.INSUFFICIENT_DATA,
                    curve_type="JJo",
                    source="auto",
                    issue=ResultIssue(
                        code=IssueCode.EMPTY_SEGMENT,
                        message="分段数据为空，未能进一步区分 JJo 和 JJs。",
                    ),
                )
        return ClassificationResult(
            status=ResultStatus.OK,
            curve_type=curve_type,
            source="auto",
        )
    except Exception as exc:
        return ClassificationResult(
            status=ResultStatus.ERROR,
            issue=ResultIssue(
                code=IssueCode.UNKNOWN,
                message="曲线分类失败。",
                detail=str(exc),
            ),
        )


def run_vg_analysis(curve_type: str, segms: list[dict] | None) -> VgResult:
    """将 Vg 提取纯函数包装为结构化结果对象。"""

    if curve_type not in ("JJu", "JJa"):
        return VgResult(
            status=ResultStatus.NOT_APPLICABLE,
            issue=ResultIssue(
                code=IssueCode.CURVE_TYPE_MISMATCH,
                message="当前曲线类型不适用 Vg 提取。",
            ),
        )

    if not segms:
        return VgResult(
            status=ResultStatus.INSUFFICIENT_DATA,
            issue=ResultIssue(
                code=IssueCode.EMPTY_SEGMENT,
                message="分段数据为空，无法提取 Vg。",
            ),
        )

    try:
        vg_fitp, vg_fitm = get_Vg_func(curve_type, segms)
        if vg_fitp == 0.0 and vg_fitm == 0.0:
            return VgResult(
                status=ResultStatus.INSUFFICIENT_DATA,
                issue=ResultIssue(
                    code=IssueCode.NO_HYSTERESIS_REGION,
                    message="未能提取到有效的 Vg。",
                ),
            )

        return VgResult(
            status=ResultStatus.OK,
            vg=float(vg_fitp) if vg_fitp != 0.0 else float(vg_fitm),
            vg_fitp=float(vg_fitp) if vg_fitp != 0.0 else None,
            vg_fitm=float(vg_fitm) if vg_fitm != 0.0 else None,
        )
    except Exception as exc:
        return VgResult(
            status=ResultStatus.ERROR,
            issue=ResultIssue(
                code=IssueCode.UNKNOWN,
                message="Vg 提取失败。",
                detail=str(exc),
            ),
        )


def run_ic_analysis(
    curve_type: str,
    i_data: np.ndarray,
    v_data: np.ndarray,
    n_convolve: int,
    segms: list[dict],
    ic_ests: list[float | None] | None = None,
) -> IcResult:
    """将 Ic 提取纯函数包装为结构化结果对象。"""

    if ic_ests is None:
        ic_ests = [None, None]

    if curve_type == "R":
        return IcResult(
            status=ResultStatus.NOT_APPLICABLE,
            ic_fitp=0.0,
            ic_fitm=0.0,
            n_convolve=n_convolve,
            issue=ResultIssue(
                code=IssueCode.CURVE_TYPE_MISMATCH,
                message="R 型曲线不适用 Ic 提取。",
            ),
        )

    if not segms:
        return IcResult(
            status=ResultStatus.INSUFFICIENT_DATA,
            n_convolve=n_convolve,
            issue=ResultIssue(
                code=IssueCode.EMPTY_SEGMENT,
                message="分段数据为空，无法提取 Ic。",
            ),
        )

    try:
        ic_fitp, ic_fitm = get_Ic_func(curve_type, i_data, v_data, n_convolve, segms, ic_ests)
        return IcResult(
            status=ResultStatus.OK,
            ic_fitp=float(ic_fitp),
            ic_fitm=float(ic_fitm),
            n_convolve=n_convolve,
        )
    except Exception as exc:
        return IcResult(
            status=ResultStatus.ERROR,
            n_convolve=n_convolve,
            issue=ResultIssue(
                code=IssueCode.UNKNOWN,
                message="Ic 提取失败。",
                detail=str(exc),
            ),
        )


def run_ic_list_analysis(
    curve_type: str,
    segms: list[dict] | None,
    ic_fitp: float,
    ic_fitm: float,
    ic_interval: float = 5e-05,
) -> IcResult:
    """补充 JJs 曲线的 Ic 列表结果。"""

    if curve_type != "JJs":
        return IcResult(
            status=ResultStatus.NOT_APPLICABLE,
            ic_fitp=ic_fitp,
            ic_fitm=ic_fitm,
            issue=ResultIssue(
                code=IssueCode.CURVE_TYPE_MISMATCH,
                message="当前曲线类型不适用 Ic 列表提取。",
            ),
        )

    if not segms:
        return IcResult(
            status=ResultStatus.INSUFFICIENT_DATA,
            ic_fitp=ic_fitp,
            ic_fitm=ic_fitm,
            issue=ResultIssue(
                code=IssueCode.EMPTY_SEGMENT,
                message="分段数据为空，无法提取 Ic 列表。",
            ),
        )

    try:
        ic_listp, ic_listm = get_Ic_list_func(curve_type, segms, ic_fitp, ic_fitm, ic_interval)
        return IcResult(
            status=ResultStatus.OK,
            ic_fitp=ic_fitp,
            ic_fitm=ic_fitm,
            ic_listp=ic_listp,
            ic_listm=ic_listm,
        )
    except Exception as exc:
        return IcResult(
            status=ResultStatus.ERROR,
            ic_fitp=ic_fitp,
            ic_fitm=ic_fitm,
            issue=ResultIssue(
                code=IssueCode.UNKNOWN,
                message="Ic 列表提取失败。",
                detail=str(exc),
            ),
        )


def run_resistance_fit(
    curve_type: str,
    i_data: np.ndarray,
    v_data: np.ndarray,
    v_g: float,
    ic_fitp: float = 0.0,
    ic_fitm: float = 0.0,
    ic_listp: list[float] | None = None,
    ic_listm: list[float] | None = None,
    num_jj: int = 1,
) -> ResistanceFitResult:
    """将 R 拟合纯函数包装为结构化结果对象。"""

    try:
        r_fitp, r_fitm, vintcp_p, vintcp_m = fit_R_func(
            curve_type,
            i_data,
            v_data,
            v_g,
            ic_listp,
            ic_listm,
            ic_fitp,
            ic_fitm,
            num_jj,
        )
        return ResistanceFitResult(
            status=ResultStatus.OK,
            r_fitp=float(r_fitp),
            r_fitm=float(r_fitm),
            vintcp_p=float(vintcp_p),
            vintcp_m=float(vintcp_m),
        )
    except Exception as exc:
        return ResistanceFitResult(
            status=ResultStatus.ERROR,
            issue=ResultIssue(
                code=IssueCode.FIT_FAILED,
                message="电阻拟合失败。",
                detail=str(exc),
            ),
        )


def run_rsg_analysis(curve_type: str, segms: list[dict] | None, v_sg: float = 2.0e-3,
                     rsg_method: str = "static") -> RsgResult:
    """将 Rsg 提取纯函数包装为结构化结果对象。"""

    if curve_type != "JJu":
        return RsgResult(
            status=ResultStatus.NOT_APPLICABLE,
            v_sg=v_sg,
            rsg_method=rsg_method,
            issue=ResultIssue(
                code=IssueCode.CURVE_TYPE_MISMATCH,
                message="当前曲线类型不适用 Rsg 提取。",
            ),
        )

    if not segms or len(segms) < 4:
        return RsgResult(
            status=ResultStatus.INSUFFICIENT_DATA,
            v_sg=v_sg,
            rsg_method=rsg_method,
            issue=ResultIssue(
                code=IssueCode.EMPTY_SEGMENT,
                message="分段数据为空，无法提取 Rsg。",
            ),
        )

    try:
        rp, v1p, v2p, rm, v1m, v2m, ip, im = get_Rsg_func(
            curve_type, segms, v_sg, rsg_method, return_isg=True)
        missing = [side for side, current in (("positive", ip), ("negative", im)) if current is None]
        return RsgResult(
            status=ResultStatus.INSUFFICIENT_DATA if len(missing) == 2 else ResultStatus.OK,
            v_sg=v_sg,
            rsg_method=rsg_method,
            rsg_p=rp if ip is not None else None,
            v1_p=v1p if ip is not None else None, v2_p=v2p if ip is not None else None,
            isg_p=ip,
            rsg_m=rm if im is not None else None,
            v1_m=v1m if im is not None else None, v2_m=v2m if im is not None else None,
            isg_m=im,
            issue=ResultIssue(
                code=IssueCode.NO_VALID_POINTS,
                message="部分或全部支路未找到可用于计算 Rsg 的有效点。",
                detail=", ".join(missing),
            ) if missing else None,
        )
    except Exception as exc:
        return RsgResult(
            status=ResultStatus.ERROR,
            v_sg=v_sg,
            rsg_method=rsg_method,
            issue=ResultIssue(
                code=IssueCode.INTERPOLATION_FAILED,
                message="Rsg 提取失败。",
                detail=str(exc),
            ),
        )


def run_ic_spread_analysis(
    curve_type: str,
    segms: list[dict] | None,
    v_g: float,
    sigma: float = 0.02,
    print_info: bool = False,
) -> IcSpreadResult:
    """将 Ic spread 分析纯函数包装为结构化结果对象。"""

    if curve_type != "JJa":
        return IcSpreadResult(
            status=ResultStatus.NOT_APPLICABLE,
            vg_optimal=v_g,
            num_jj=0 if curve_type == "R" else None,
            sigma=sigma,
            issue=ResultIssue(
                code=IssueCode.CURVE_TYPE_MISMATCH,
                message="当前曲线类型不适用 Ic spread 分析。",
            ),
        )

    if not segms:
        return IcSpreadResult(
            status=ResultStatus.INSUFFICIENT_DATA,
            vg_optimal=v_g,
            sigma=sigma,
            issue=ResultIssue(
                code=IssueCode.EMPTY_SEGMENT,
                message="分段数据为空，无法进行 Ic spread 分析。",
            ),
        )

    try:
        ic_array, jj_counts, vg_optimal, num_jj = get_Ic_spread_func(
            curve_type,
            segms,
            v_g,
            sigma,
            print_info,
        )
        if len(ic_array) == 0:
            return IcSpreadResult(
                status=ResultStatus.INSUFFICIENT_DATA,
                ic_array=ic_array,
                jj_counts=jj_counts,
                vg_optimal=vg_optimal,
                num_jj=num_jj,
                sigma=sigma,
                issue=ResultIssue(
                    code=IssueCode.NO_VALID_POINTS,
                    message="未找到可用于 Ic spread 分析的有效跳变。",
                ),
            )

        return IcSpreadResult(
            status=ResultStatus.OK,
            ic_array=ic_array,
            jj_counts=jj_counts,
            vg_optimal=vg_optimal,
            num_jj=num_jj,
            sigma=sigma,
        )
    except Exception as exc:
        return IcSpreadResult(
            status=ResultStatus.ERROR,
            sigma=sigma,
            issue=ResultIssue(
                code=IssueCode.UNKNOWN,
                message="Ic spread 分析失败。",
                detail=str(exc),
            ),
        )
