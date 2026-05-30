import json
import os
import sys
from pathlib import Path

import numpy as np

# iv_fit.py 位于 application/web/data_process 下，而新版核心包位于项目根目录。
# 这里从当前文件反推项目根目录，并把它放到 sys.path 最前面，确保后续
# `import IV_data_process` 使用的是根目录下唯一维护的新版核心代码。
PROJECT_ROOT = Path(__file__).resolve().parents[3]
PROJECT_ROOT_STR = str(PROJECT_ROOT)
if PROJECT_ROOT_STR in sys.path:
    # 先移除再插入，避免项目根目录已存在但排在 Web 旧拷贝路径后面。
    sys.path.remove(PROJECT_ROOT_STR)
sys.path.insert(0, PROJECT_ROOT_STR)

from IV_data_process.IVDataProcess_class import IVDataProcess
from IV_data_process.IV_dataprocess_aux import create_table
from IV_data_process.core import PipelineConfig
from IV_data_process.core.result_status import ResultStatus


def _round_array_to_int(values, scale):
    """按指定比例缩放数组，并转成前端 JSON 使用的整数列表。"""
    if values is None:
        return []
    return np.round(np.asarray(values) * scale).astype(int).tolist()


def _build_fit_result(iv):
    """从新版结构化结果中取出旧 JSON 导出所需的六个拟合量。"""
    results = iv.results
    return (
        results.ic.ic_fitp,
        results.ic.ic_fitm,
        results.resistance.r_fitp,
        results.resistance.r_fitm,
        results.resistance.vintcp_p,
        results.resistance.vintcp_m,
    )


def _build_fit_line(i_min, i_max, resistance, intercept):
    """根据拟合电阻和截距生成 ECharts 中的直线端点数据。"""
    if resistance is None or intercept is None:
        return {"x_v": [], "y_i": []}

    arr_i = np.array([i_min, i_max])
    arr_v = arr_i * resistance + intercept
    return {
        "x_v": _round_array_to_int(arr_v, 1e9),
        "y_i": _round_array_to_int(arr_i, 1e9),
    }


def _build_ic_spread_data(iv):
    """把 JJa/JJs 的 Ic 分布结果转换为前端柱状图 JSON 结构。"""
    spread = iv.results.ic_spread
    curve_type = iv.results.classification.curve_type

    if curve_type not in ["JJa", "JJs"]:
        return None

    if curve_type == "JJs":
        ic_values = list(iv.results.ic.ic_listp) + list(iv.results.ic.ic_listm)
        if not ic_values:
            return None
        return {
            "x_ic": _round_array_to_int(ic_values, 1e9),
            "y_count": [1] * len(ic_values),
            "meta": {
                "num_jj": len(ic_values),
                "vg_opt": int(np.round(iv.V_g * 1e9)),
            },
        }

    if spread.status is not ResultStatus.OK or spread.ic_array is None or len(spread.ic_array) == 0:
        return None

    return {
        "x_ic": _round_array_to_int(spread.ic_array, 1e9),
        "y_count": list(spread.jj_counts),
        "meta": {
            "num_jj": int(spread.num_jj) if spread.num_jj is not None else None,
            "vg_opt": int(np.round(spread.vg_optimal * 1e9))
            if spread.vg_optimal is not None
            else None,
        },
    }


def export_iv_data_to_json(iv, output_folder):
    """将新版结构化分析结果导出为 JSON，供前端 ECharts 渲染使用。"""
    try:
        base_filename = os.path.splitext(iv.filename)[0]
        results = iv.results
        ic_pos, ic_neg, r_pos, r_neg, vintcp_pos, vintcp_neg = _build_fit_result(iv)
        i_data = iv.I_data
        v_data = iv.V_data
        i_min, i_max = np.min(i_data), np.max(i_data)

        aux_data = {
            "curve_type": results.classification.curve_type,
            "ic_pos": int(np.round(ic_pos * 1e9)) if ic_pos is not None else None,
            "ic_neg": int(np.round(ic_neg * 1e9)) if ic_neg is not None else None,
            "r_pos": float(r_pos) if r_pos is not None else None,
            "r_neg": float(r_neg) if r_neg is not None else None,
            "v_g": int(np.round(iv.V_g * 1e9)) if iv.V_g is not None else None,
            "rsg_pos": float(results.rsg.rsg_p) if results.rsg.rsg_p is not None else None,
            "rsg_neg": float(results.rsg.rsg_m) if results.rsg.rsg_m is not None else None,
        }

        fit_json_data = {
            "schema_version": 1,
            "file": iv.filename,
            "axis_unit": {"x_v_unit": "nV", "y_i_unit": "nA"},
            "chart": {
                "iv": {
                    "x_v": _round_array_to_int(v_data, 1e9),
                    "y_i": _round_array_to_int(i_data, 1e9),
                    "fit_pos": _build_fit_line(i_min, i_max, r_pos, vintcp_pos),
                    "fit_neg": _build_fit_line(i_min, i_max, r_neg, vintcp_neg),
                    "aux": aux_data,
                }
            },
        }

        ic_spread_data = _build_ic_spread_data(iv)
        if ic_spread_data is not None:
            fit_json_data["chart"]["ic_spread"] = ic_spread_data

        json_v_path = os.path.join(output_folder, f"{base_filename}_fit.json")
        with open(json_v_path, "w", encoding="utf-8") as f:
            json.dump(fit_json_data, f, ensure_ascii=False)

        if ic_spread_data is not None:
            spread_json_data = {
                "schema_version": 1,
                "file": iv.filename,
                "axis_unit": {"x_v_unit": "nV", "y_i_unit": "nA"},
                "chart": {"ic_spread": ic_spread_data},
            }
            json_spread_path = os.path.join(output_folder, f"{base_filename}_Ic_spread.json")
            with open(json_spread_path, "w", encoding="utf-8") as f:
                json.dump(spread_json_data, f, ensure_ascii=False)

    except Exception as j_err:
        print(f"JSON 导出错误: {j_err}")


def _iter_input_files(input_folder):
    """遍历 Web 上传目录中可作为原始 IV 数据处理的普通文件。"""
    for filename in os.listdir(input_folder):
        file_path = os.path.join(input_folder, filename)
        if not os.path.isfile(file_path):
            continue
        yield file_path


def iv_fit(input_folder):
    """批量处理 Web 上传目录中的 IV 数据，并生成图片、JSON 和汇总表。"""
    # Web 端上传数据格式为 VI：第一列电压、第二列电流，电流单位 mA，电压单位 V。
    config = PipelineConfig(data_type="VI", i_unit="mA", v_unit="V")
    ivs = []

    for file_path in _iter_input_files(input_folder):
        try:
            iv = IVDataProcess(file_path, config.data_type, config.i_unit, config.v_unit)
            iv.run_pipeline(config)

            curve_type = iv.results.classification.curve_type
            linestyle = "-" if curve_type == "JJu" else "o"
            iv.plot_IV(linestyle=linestyle, save_fig=True)
            iv.plot_Ic_spread(save_fig=True)

            export_iv_data_to_json(iv, input_folder)
            ivs.append(iv)

        except Exception as e:
            print(f"发生错误: {e}")
            print(f"文件{file_path}处理失败")
            continue

    if ivs:
        create_table(ivs, save_table=True)
