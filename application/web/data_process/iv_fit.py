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
from IV_data_process.plotting.utils import number_suffix


STORAGE_UNIT = {"x_v_unit": "nV", "y_i_unit": "nA"}
V_STORAGE_SCALE = 1e9
I_STORAGE_SCALE = 1e9


def _round_array_to_int(values, scale):
    """按固定存储单位缩放数组，并转成 JSON 中更省空间的整数列表。"""
    if values is None:
        return []
    return np.round(np.asarray(values) * scale).astype(np.int64).tolist()


def _round_value_to_int(value, scale):
    """按固定存储单位缩放单个数值，并转成 JSON 中更省空间的整数。"""
    if value is None:
        return None

    value = float(value)
    if not np.isfinite(value):
        return None
    return int(np.round(value * scale))


def _finite_max(values):
    """返回数组中有限数值的最大值。"""
    if values is None:
        return 0.0

    arr = np.asarray(values, dtype=float)
    finite_arr = arr[np.isfinite(arr)]
    if finite_arr.size == 0:
        return 0.0
    return float(np.max(finite_arr))


def _build_plot_units(i_data, v_data):
    """为 ECharts 数据选择与 PNG 绘图一致的显示单位。"""
    i_suffix, i_multiplier = number_suffix(_finite_max(i_data))
    # 与 PNG 绘图保持一致：电压按 max(V) * 10 选单位，
    # 避免坐标轴显示成几百个微伏/纳伏这样不便阅读的数值。
    v_suffix, v_multiplier = number_suffix(_finite_max(v_data) * 10)
    return {
        "axis_unit": {
            "x_v_unit": f"{v_suffix}V",
            "y_i_unit": f"{i_suffix}A",
        },
    }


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
        "x_v": _round_array_to_int(arr_v, V_STORAGE_SCALE),
        "y_i": _round_array_to_int(arr_i, I_STORAGE_SCALE),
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
            "x_ic": _round_array_to_int(ic_values, I_STORAGE_SCALE),
            "y_count": [1] * len(ic_values),
            "meta": {
                "num_jj": len(ic_values),
                "vg_opt": _round_value_to_int(iv.V_g, V_STORAGE_SCALE),
            },
        }

    if spread.status is not ResultStatus.OK or spread.ic_array is None or len(spread.ic_array) == 0:
        return None

    return {
        "x_ic": _round_array_to_int(spread.ic_array, I_STORAGE_SCALE),
        "y_count": list(spread.jj_counts),
        "meta": {
            "num_jj": int(spread.num_jj) if spread.num_jj is not None else None,
            "vg_opt": _round_value_to_int(spread.vg_optimal, V_STORAGE_SCALE),
        },
    }


def _build_rsg_line(iv, positive):
    """仅导出实际绘图端点，差分线保留局部拟合截距。"""
    result = iv.results.rsg
    if iv.results.classification.curve_type != "JJu":
        return {"x_v": [], "y_i": []}
    resistance = result.rsg_p if positive else result.rsg_m
    isg = result.isg_p if positive else result.isg_m
    voltage = np.asarray(iv.V_data)[np.asarray(iv.I_data) > 0 if positive else np.asarray(iv.I_data) < 0]
    if resistance is None or not np.isfinite(resistance) or resistance == 0 or voltage.size == 0:
        return {"x_v": [], "y_i": []}
    intercept = 0.0
    if result.rsg_method == "differential":
        if isg is None or not np.isfinite(isg) or result.v_sg is None:
            return {"x_v": [], "y_i": []}
        intercept = (result.v_sg if positive else -result.v_sg) - resistance * isg
    endpoints = np.array([np.min(voltage), np.max(voltage)])
    return {"x_v": _round_array_to_int(endpoints, V_STORAGE_SCALE),
            "y_i": _round_array_to_int((endpoints - intercept) / resistance, I_STORAGE_SCALE)}


def export_iv_data_to_json(iv, output_folder):
    """将新版结构化分析结果导出为 JSON，供前端 ECharts 渲染使用。"""
    try:
        base_filename = os.path.splitext(iv.filename)[0]
        results = iv.results
        ic_pos, ic_neg, r_pos, r_neg, vintcp_pos, vintcp_neg = _build_fit_result(iv)
        i_data = iv.I_data
        v_data = iv.V_data
        i_min, i_max = np.min(i_data), np.max(i_data)
        plot_units = _build_plot_units(i_data, v_data)

        aux_data = {
            "curve_type": results.classification.curve_type,
            "ic_pos": _round_value_to_int(ic_pos, I_STORAGE_SCALE),
            "ic_neg": _round_value_to_int(ic_neg, I_STORAGE_SCALE),
            "r_pos": float(r_pos) if r_pos is not None else None,
            "r_neg": float(r_neg) if r_neg is not None else None,
            "v_g": _round_value_to_int(iv.V_g, V_STORAGE_SCALE),
            "vg_fitp": _round_value_to_int(results.vg.vg_fitp, V_STORAGE_SCALE),
            "vg_fitm": _round_value_to_int(results.vg.vg_fitm, V_STORAGE_SCALE),
            "rsg_pos": float(results.rsg.rsg_p) if results.rsg.rsg_p is not None else None,
            "rsg_neg": float(results.rsg.rsg_m) if results.rsg.rsg_m is not None else None,
        }

        fit_json_data = {
            "schema_version": 1,
            "file": iv.filename,
            "storage_unit": STORAGE_UNIT,
            "axis_unit": plot_units["axis_unit"],
            "chart": {
                "iv": {
                    "x_v": _round_array_to_int(v_data, V_STORAGE_SCALE),
                    "y_i": _round_array_to_int(i_data, I_STORAGE_SCALE),
                    "fit_pos": _build_fit_line(i_min, i_max, r_pos, vintcp_pos),
                    "fit_neg": _build_fit_line(i_min, i_max, r_neg, vintcp_neg),
                    "rsg_pos": _build_rsg_line(iv, True),
                    "rsg_neg": _build_rsg_line(iv, False),
                    "aux": aux_data,
                }
            },
        }

        ic_spread_data = _build_ic_spread_data(iv)
        if ic_spread_data is not None:
            fit_json_data["chart"]["ic_spread"] = ic_spread_data

        json_v_path = os.path.join(output_folder, f"{base_filename}_fit.json")
        with open(json_v_path, "w", encoding="utf-8") as f:
            json.dump(fit_json_data, f, ensure_ascii=False, separators=(",", ":"))

        if ic_spread_data is not None:
            spread_json_data = {
                "schema_version": 1,
                "file": iv.filename,
                "storage_unit": STORAGE_UNIT,
                "axis_unit": plot_units["axis_unit"],
                "chart": {"ic_spread": ic_spread_data},
            }
            json_spread_path = os.path.join(output_folder, f"{base_filename}_Ic_spread.json")
            with open(json_spread_path, "w", encoding="utf-8") as f:
                json.dump(spread_json_data, f, ensure_ascii=False, separators=(",", ":"))

    except Exception as j_err:
        print(f"JSON 导出错误: {j_err}")
        raise


def _iter_input_files(input_folder):
    """遍历 Web 上传目录中可作为原始 IV 数据处理的普通文件。"""
    for filename in os.listdir(input_folder):
        file_path = os.path.join(input_folder, filename)
        if not os.path.isfile(file_path):
            continue
        if filename.lower().endswith((".png", ".jpg", ".jpeg", ".json")):
            continue
        yield file_path


def iv_fit(input_folder, config=None):
    """批量处理 Web 上传目录中的 IV 数据，并生成图片、JSON 和汇总表。"""
    # Web 端上传数据格式为 VI：第一列电压、第二列电流，电流单位 mA，电压单位 V。
    config = config or PipelineConfig(data_type="VI", i_unit="mA", v_unit="V")
    ivs = []
    outcomes = {}

    # 固定本轮输入列表；循环中产生的图片和 JSON 不参与拟合。
    for file_path in list(_iter_input_files(input_folder)):
        filename = os.path.basename(file_path)
        outcomes[filename] = False
        try:
            iv = IVDataProcess(file_path, config.data_type, config.i_unit, config.v_unit)
            iv.run_pipeline(config)

            curve_type = iv.results.classification.curve_type
            linestyle = "-" if curve_type == "JJu" else "o"
            iv.plot_IV(linestyle=linestyle, save_fig=True)
            iv.plot_Ic_spread(save_fig=True)

            export_iv_data_to_json(iv, input_folder)
            ivs.append(iv)
            outcomes[filename] = True

        except Exception as e:
            print(f"发生错误: {e}")
            print(f"文件{file_path}处理失败")
            continue

    if ivs:
        create_table(ivs, save_table=True)
    return outcomes
