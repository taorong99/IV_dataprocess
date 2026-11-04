import os
import shutil
import time
import re
import logging
import json
import math
from collections import Counter
from logging.handlers import RotatingFileHandler
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import pandas as pd
from flask import Flask, request, jsonify, render_template, send_file, url_for, g
from werkzeug.utils import secure_filename
import sys
from pathlib import Path
from datetime import datetime
import urllib.parse

# 应用目录锚点：所有 Web 端自有文件夹都基于 app_iv.py 所在目录，
# 不再依赖启动 python 时的当前工作目录。
APP_DIR = Path(__file__).resolve().parent
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))
from fit_config import (
    DEFAULT_SETTINGS, validate_settings, dataset_path, load_config, config_exists, save_config,
    mark_unfitted, build_pipeline_config, acquire_dataset_lock,
)

# 导入IV拟合函数
data_process_dir = APP_DIR / "data_process"
if str(data_process_dir) not in sys.path:
    sys.path.insert(0, str(data_process_dir))

try:
    from iv_fit import iv_fit
    IV_FIT_AVAILABLE = True
except ImportError as e:
    print(f"警告: 无法导入iv_fit模块: {e}")
    print("IV 拟合将返回模块不可用错误")
    IV_FIT_AVAILABLE = False

from IV_data_process.tools import fit_jc, plot_jc_fit, plot_multi_iv_curves
from IV_data_process.io import read_iv_file

def custom_secure_filename(filename):
    """
    Custom filename sanitization that preserves non-ASCII characters (e.g. Chinese).
    Replaces secure_filename which strips all non-ASCII.
    """
    if not filename:
        return ""
    
    # Decode if bytes
    if isinstance(filename, bytes):
        filename = filename.decode("utf-8")
        
    # Strip path: take only the basename (stripping both / and \)
    if '/' in filename:
        filename = filename.rsplit('/', 1)[-1]
    if '\\' in filename:
        filename = filename.rsplit('\\', 1)[-1]
        
    # Replace dangerous characters for Windows/Linux filesystems
    # Forbidden: < > : " / \ | ? *
    filename = re.sub(r'[<>:"/\\|?*]', '_', filename)
    
    # Remove control characters
    filename = "".join(ch for ch in filename if ch.isprintable())
    
    # Trim spaces and dots
    filename = filename.strip().strip('.')
    
    if not filename:
        filename = f"unnamed_file_{int(time.time())}"
        
    return filename

app = Flask(
    __name__,
    static_folder=str(APP_DIR / "static"),
    template_folder=str(APP_DIR / "templates"),
)

# 配置路径
BASE_FOLDER = str(APP_DIR / "static")
INPUTS_FOLDER = os.path.join(BASE_FOLDER, "inputs")
RESULTS_FOLDER = os.path.join(BASE_FOLDER, "results")
LOGS_FOLDER = str(APP_DIR / "logs")
DEFAULT_USER = "默认用户"
DATASET_META_FILENAME = ".datasets_meta.json"
STATIC_JS_CACHE_MAX_AGE = 31536000  # 1年；JS URL 带版本号后可以安全使用长缓存
RESULT_FILE_CACHE_MAX_AGE = 7 * 24 * 60 * 60  # 7天；结果文件用 mtime 版本号控制更新
# Web 工具输出文件名禁止使用的字符，和 Windows/Linux 路径安全规则保持一致。
TOOL_OUTPUT_INVALID_CHARS = set('<>:"/\\|?*')
# 输入文件收集时需要排除的派生结果后缀，避免把历史 PNG/JSON 结果当作原始数据。
GENERATED_RESULT_SUFFIXES = (".png", ".jpg", ".jpeg", ".json")
PREFILL_IC_UNITS = ("nA", "uA", "mA", "A")
MULTI_IV_DEFAULT_DATA_TYPE = "VI"
MULTI_IV_DEFAULT_I_UNIT = "mA"
MULTI_IV_DEFAULT_V_UNIT = "V"
TOOL_JC_PREFIX = "_tool_jc_"
TOOL_MULTI_IV_PREFIX = "_tool_multi_iv_"
TOOL_RESULT_PREFIXES = (TOOL_JC_PREFIX, TOOL_MULTI_IV_PREFIX)
WEB_JS_FILES = (
    "js/utils.js",
    "js/api.js",
    "js/local-storage-manager.js",
    "js/iv-chart-cache-manager.js",
    "js/iv-echarts-manager.js",
    "js/fit-settings.js",
    "js/dataset-manager.js",
    "js/upload.js",
    "js/download.js",
    "js/image-viewer.js",
    "js/ui-handlers.js",
    "js/web-tools.js",
    "js/main.js",
)
upload_progress = {}

# 创建必要的文件夹
os.makedirs(INPUTS_FOLDER, exist_ok=True)
os.makedirs(RESULTS_FOLDER, exist_ok=True)
os.makedirs(LOGS_FOLDER, exist_ok=True)

def _file_mtime_version(file_path):
    """返回文件修改时间版本号，用于让浏览器在文件更新后请求新 URL。"""
    try:
        return str(Path(file_path).stat().st_mtime_ns)
    except OSError:
        return None

def _static_file_version(filename):
    """返回静态文件的修改时间版本号。"""
    return _file_mtime_version(APP_DIR / "static" / filename)

def _js_asset_versions():
    """返回当前页面会加载的本地 JS 文件版本表。"""
    return {
        filename: _static_file_version(filename)
        for filename in WEB_JS_FILES
    }

def _result_file_url(username, dataset, filename):
    """生成带 mtime 版本号的结果文件 URL。"""
    encoded_username = urllib.parse.quote(username, safe='')
    encoded_dataset = urllib.parse.quote(dataset, safe='')
    encoded_filename = urllib.parse.quote(filename, safe='')
    url = f"/static/results/{encoded_username}/{encoded_dataset}/{encoded_filename}"

    file_path = os.path.join(RESULTS_FOLDER, username, dataset, filename)
    version = _file_mtime_version(file_path)
    if not version:
        return url
    return f"{url}?v={version}"

def _validate_tool_output_filename(name):
    """校验工具输出文件名主体，并返回补充 `.png` 后的真实文件名。

    Web 工具弹窗只允许用户输入文件名主体，不允许输入扩展名或路径。
    这里在后端再次校验，避免绕过前端校验后写入非法路径或异常文件名。
    """
    filename_stem = "" if name is None else str(name).strip()
    if not filename_stem:
        raise ValueError("输出文件名不能为空")
    if "." in filename_stem:
        raise ValueError("输出文件名不能包含点号，后台会自动补充 .png")
    if any(not char.isprintable() for char in filename_stem):
        raise ValueError("输出文件名不能包含控制字符")

    invalid_chars = sorted(set(filename_stem) & TOOL_OUTPUT_INVALID_CHARS)
    if invalid_chars:
        invalid_text = " ".join(invalid_chars)
        raise ValueError(f"输出文件名包含非法字符: {invalid_text}")

    return f"{filename_stem}.png"

def _dataset_result_dir(username, dataset):
    """返回指定用户、指定数据集对应的 results 目录绝对路径。"""
    dataset_dir = os.path.abspath(os.path.join(RESULTS_FOLDER, username, dataset))
    results_root = os.path.abspath(RESULTS_FOLDER)
    if os.path.commonpath([results_root, dataset_dir]) != results_root:
        raise ValueError("结果目录路径非法")
    return dataset_dir

def _tool_result_path(username, dataset, filename):
    """返回工具输出图片的绝对路径，并确保路径仍位于当前数据集 results 目录内。"""
    dataset_dir = _dataset_result_dir(username, dataset)
    file_path = os.path.abspath(os.path.join(dataset_dir, filename))
    if os.path.commonpath([dataset_dir, file_path]) != dataset_dir:
        raise ValueError("输出文件路径非法")
    return file_path

def _tool_result_url(username, dataset, filename):
    """返回工具输出图片对应的带 mtime 版本号 URL。"""
    return _result_file_url(username, dataset, filename)

def _prefixed_tool_filename(filename, prefix):
    """返回工具图在 results 目录中的真实文件名。"""
    if filename.startswith(prefix):
        return filename
    return f"{prefix}{filename}"

def _is_tool_result_filename(filename):
    """判断结果文件是否为 Web 独立工具生成的 PNG。"""
    return filename.startswith(TOOL_RESULT_PREFIXES)

def _display_tool_filename(filename):
    """去掉工具图内部前缀，返回前端显示用文件名。"""
    for prefix in TOOL_RESULT_PREFIXES:
        if filename.startswith(prefix):
            return filename[len(prefix):]
    return filename

def _tool_conflict_filenames(display_filename):
    """返回同一显示文件名可能对应的真实结果文件名。"""
    return [
        display_filename,
        *(f"{prefix}{display_filename}" for prefix in TOOL_RESULT_PREFIXES),
    ]

def _result_file_sort_key(batch_folder, file_url):
    """结果图排序规则：普通 IV 图在前，工具图在后；组内按 mtime 升序。"""
    filename = urllib.parse.unquote(file_url.split("?")[0].rsplit("/", 1)[-1])
    file_path = os.path.join(batch_folder, filename)
    try:
        mtime = os.path.getmtime(file_path)
    except OSError:
        mtime = 0
    return (1 if _is_tool_result_filename(filename) else 0, mtime, filename)

def _current_unit_multiplier(unit):
    """返回电流单位换算到 A 的倍率。"""
    unit_text = _normalize_current_unit(unit) or "nA"
    unit_map = {
        "A": 1.0,
        "mA": 1e-3,
        "uA": 1e-6,
        "nA": 1e-9,
        "pA": 1e-12,
    }
    return unit_map.get(unit_text, 1e-9)

def _normalize_current_unit(unit):
    """规范化 JSON 或前端使用的电流单位文本。"""
    unit_text = (unit or "").strip()
    if unit_text == "μA":
        return "uA"
    return unit_text if unit_text in ("pA", "nA", "uA", "mA", "A") else None

def _normalize_prefill_ic_unit(unit):
    """把绘图电流单位规范化为 Jc 预填弹窗可选择的单位。"""
    unit_text = _normalize_current_unit(unit)
    return unit_text if unit_text in PREFILL_IC_UNITS else None

def _payload_list_value(payload, key):
    """兼容 JSON 数组、FormData 重复字段和 JSON 字符串数组。"""
    if isinstance(payload, dict):
        return payload.get(key)

    values = payload.getlist(key)
    if len(values) > 1:
        return values
    return payload.get(key)

def _parse_positive_number_list(raw_values, field_name):
    """解析正数列表，返回 `(values, error_message)` 供接口直接反馈前端。"""
    if raw_values is None:
        return [], f"{field_name} 不能为空"

    if isinstance(raw_values, str):
        text = raw_values.strip()
        if not text:
            items = []
        elif text.startswith("["):
            try:
                items = json.loads(text)
            except json.JSONDecodeError as e:
                return [], f"{field_name} 不是有效的 JSON 数组"
        else:
            items = [item for item in re.split(r"[\s,]+", text) if item]
    elif isinstance(raw_values, (list, tuple)):
        items = raw_values
    else:
        return [], f"{field_name} 必须是数组"

    values = []
    for item in items:
        try:
            value = float(item)
        except (TypeError, ValueError):
            return [], f"{field_name} 包含非数字值"
        if not math.isfinite(value) or value <= 0:
            return [], f"{field_name} 必须全部为正数"
        values.append(value)

    return values, None

def _parse_bool(value, default=False):
    """解析 JSON/FormData 中的布尔值。"""
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    if isinstance(value, str):
        return value.strip().lower() in ("1", "true", "yes", "y", "on")
    return default

def _parse_filename_list(raw_values):
    """解析前端传入的文件名列表，返回 `(filenames, error_message)`。

    支持 JSON 数组、FormData 重复字段，以及包含 JSON 数组的字符串。普通字符串会被
    视为单个文件名，避免按空格拆分时误伤带空格的真实文件名。
    """
    if raw_values is None:
        return [], "请选择要绘制的文件"

    if isinstance(raw_values, str):
        text = raw_values.strip()
        if not text:
            return [], "请选择要绘制的文件"
        if text.startswith("["):
            try:
                items = json.loads(text)
            except json.JSONDecodeError:
                return [], "文件列表不是有效的 JSON 数组"
        else:
            items = [text]
    elif isinstance(raw_values, (list, tuple)):
        items = raw_values
    else:
        return [], "文件列表必须是数组"

    filenames = []
    for item in items:
        filename = str(item).strip()
        if not filename:
            continue
        filenames.append(filename)

    if not filenames:
        return [], "请选择要绘制的文件"
    return filenames, None

def _multi_iv_input_read_config(username, dataset, filename):
    """返回多 IV 绘图读取原始输入文件时使用的 IV 配置。

    当前 `_fit.json` 尚未保存 `data_type`、`i_unit` 和 `v_unit`，因此先和 Web
    拟合流程保持一致，固定使用 `VI / mA / V`。后续若把读取配置写入 JSON 或
    数据集元数据，只需要在这里优先读取并返回即可。

    Args:
        username (str): 当前用户名，预留给后续按用户/数据集查找配置使用。
        dataset (str): 当前数据集名，预留给后续查找同名 `_fit.json` 使用。
        filename (str): 当前原始输入文件名。

    Returns:
        dict: 包含 `data_type`、`i_unit`、`v_unit` 和 `data_sep` 的读取配置。
    """
    return {
        "data_type": MULTI_IV_DEFAULT_DATA_TYPE,
        "i_unit": MULTI_IV_DEFAULT_I_UNIT,
        "v_unit": MULTI_IV_DEFAULT_V_UNIT,
        "data_sep": None,
    }

def _read_multi_iv_curve_from_input_file(input_folder, filename, username, dataset):
    """按 Web 拟合读取配置读取单个输入文件，返回多 IV 绘图需要的 I/V 数组。

    Args:
        input_folder (str): 当前数据集的 inputs 文件夹路径。
        filename (str): 已通过数据集文件列表校验的原始文件名。
        username (str): 当前用户名，用于读取多 IV 文件配置。
        dataset (str): 当前数据集名，用于读取多 IV 文件配置。

    Returns:
        dict: 包含 `I` 和 `V` 两个一维数组的字典，单位分别为 A 和 V。

    Raises:
        ValueError: 文件路径非法、列顺序配置非法或文件无法读取时抛出。
    """
    file_path = os.path.abspath(os.path.join(input_folder, filename))
    input_root = os.path.abspath(input_folder)
    if os.path.commonpath([input_root, file_path]) != input_root:
        raise ValueError(f"文件路径非法: {filename}")

    read_config = _multi_iv_input_read_config(username, dataset, filename)
    i_data, v_data, _, _, _ = read_iv_file(
        file_path,
        read_config["data_type"],
        read_config["i_unit"],
        read_config["v_unit"],
        read_config["data_sep"],
    )

    return {
        "I": i_data,
        "V": v_data,
    }

def _related_json_filename(image_filename):
    """返回 PNG 图对应的 ECharts JSON 文件名，没有对应关系时返回 None。"""
    lower_name = image_filename.lower()
    if lower_name.endswith("_fit.png"):
        return image_filename[:-len("_fit.png")] + "_fit.json"
    if lower_name.endswith("_ic_spread.png"):
        return image_filename[:-len("_Ic_spread.png")] + "_Ic_spread.json"
    return None

@app.context_processor
def inject_static_url():
    """向模板注入带版本号的本地静态文件 URL 生成函数和 JS 版本表。"""
    def static_url(filename):
        url = url_for("static", filename=filename)
        version = _static_file_version(filename)
        if not version:
            return url
        return f"{url}?v={version}"

    return {
        "static_url": static_url,
        "js_asset_versions": _js_asset_versions,
    }

# 配置日志
def setup_logger():
    """配置日志记录器"""
    # 创建日志格式
    log_format = '%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    formatter = logging.Formatter(log_format)
    
    # 文件处理器 - 按日期分割日志
    log_date = datetime.now().strftime('%Y-%m-%d')
    log_file = os.path.join(LOGS_FOLDER, f'flask_app_{log_date}.log')
    
    # 使用 RotatingFileHandler，每个文件最大10MB，保留5个备份
    file_handler = RotatingFileHandler(
        log_file, 
        maxBytes=10*1024*1024,  # 10MB
        backupCount=5,
        encoding='utf-8'
    )
    file_handler.setLevel(logging.INFO)
    file_handler.setFormatter(formatter)
    
    # 控制台处理器
    console_handler = logging.StreamHandler()
    console_handler.setLevel(logging.INFO)
    console_handler.setFormatter(formatter)
    
    # 获取Flask应用日志记录器
    app_logger = logging.getLogger('flask_app')
    app_logger.setLevel(logging.INFO)
    
    # 移除所有现有的处理器
    app_logger.handlers.clear()
    
    # 添加处理器
    app_logger.addHandler(file_handler)
    app_logger.addHandler(console_handler)
    
    # 配置Flask内部日志
    werkzeug_logger = logging.getLogger('werkzeug')
    werkzeug_logger.setLevel(logging.INFO)
    
    # 为werkzeug添加文件处理器
    werkzeug_file_handler = RotatingFileHandler(
        os.path.join(LOGS_FOLDER, f'werkzeug_{log_date}.log'),
        maxBytes=10*1024*1024,
        backupCount=5,
        encoding='utf-8'
    )
    werkzeug_file_handler.setLevel(logging.INFO)
    werkzeug_file_handler.setFormatter(formatter)
    
    # 移除werkzeug默认的处理器，添加文件处理器
    werkzeug_logger.handlers.clear()
    werkzeug_logger.addHandler(werkzeug_file_handler)
    
    return app_logger

# 初始化日志
logger = setup_logger()

# 保证默认用户存在
def ensure_default_user():
    default_input_path = os.path.join(INPUTS_FOLDER, DEFAULT_USER)
    default_result_path = os.path.join(RESULTS_FOLDER, DEFAULT_USER)
    os.makedirs(default_input_path, exist_ok=True)
    os.makedirs(default_result_path, exist_ok=True)
    logger.info(f"确保默认用户文件夹存在: {default_input_path}, {default_result_path}")

ensure_default_user()


@app.before_request
def guard_dataset_mutation():
    """一次拟合期间拒绝同一数据集的配置、上传和删除请求。"""
    if request.path not in ("/fit-config", "/process", "/upload", "/delete", "/datasets/delete"):
        return
    if request.method not in ("POST", "PUT"):
        return
    # 锁的目标必须与路由实际读取的字段来源一致；旧上传/处理路由仍只读取 FormData。
    payload = request.get_json(silent=True) if request.path == "/fit-config" else request.form
    if not isinstance(payload, (dict, type(request.form))):
        return jsonify(success=False, message="请求必须是参数对象"), 400
    if request.path in ("/fit-config", "/datasets/delete"):
        username, dataset = payload.get("username"), payload.get("dataset")
    else:
        username = payload.get("username", DEFAULT_USER)
        dataset = payload.get("batchname", "dataset1")
    if isinstance(username, str):
        username = username.strip()
    if isinstance(dataset, str):
        dataset = dataset.strip()
    try:
        folder = dataset_path(INPUTS_FOLDER, username, dataset)
        dataset_path(RESULTS_FOLDER, username, dataset)
        lock = acquire_dataset_lock(folder)
    except (ValueError, OSError) as error:
        return jsonify(success=False, message=str(error)), 400
    if lock is None:
        return jsonify(success=False, message="该数据集正在处理，请完成后重试"), 409
    g.dataset_mutation_lock = lock


@app.teardown_request
def release_dataset_mutation_lock(error=None):
    lock = g.pop("dataset_mutation_lock", None)
    if lock is not None:
        lock.close()


@app.route('/fit-config', methods=['GET', 'PUT'])
def fit_config_resource():
    payload = request.args if request.method == "GET" else request.get_json(silent=True)
    if not isinstance(payload, (dict, type(request.args))):
        return jsonify(success=False, message="请求必须是 JSON 对象"), 400
    try:
        username, dataset = payload.get("username"), payload.get("dataset")
        folder = dataset_path(INPUTS_FOLDER, username, dataset)
        result_folder = dataset_path(RESULTS_FOLDER, username, dataset)
        if not folder.is_dir() and not result_folder.is_dir():
            return jsonify(success=False, message="数据集不存在"), 404
        if request.method == "PUT":
            if set(payload) - {"username", "dataset", "settings"}:
                raise ValueError("请求包含不支持的字段，拟合状态由服务端管理")
            config = save_config(folder, payload.get("settings"))
        else:
            config = load_config(folder)
        return jsonify(success=True, **config, defaults=DEFAULT_SETTINGS,
                       config_exists=config_exists(folder))
    except (ValueError, TypeError) as error:
        return jsonify(success=False, message=str(error)), 400
    except OSError as error:
        logger.exception("分析设置读写失败")
        return jsonify(success=False, message=f"分析设置读写失败: {error}"), 500


def _dataset_meta_path(username):
    """返回用户级数据集元数据文件路径。"""
    return os.path.join(INPUTS_FOLDER, username, DATASET_META_FILENAME)


def _load_dataset_meta(username):
    """读取用户的数据集排序元数据。"""
    meta_path = _dataset_meta_path(username)
    if not os.path.exists(meta_path):
        return {}

    try:
        with open(meta_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        datasets = data.get("datasets", {})
        return datasets if isinstance(datasets, dict) else {}
    except Exception as e:
        logger.warning(f"读取数据集元数据失败: {meta_path}, {e}")
        return {}


def _save_dataset_meta(username, datasets_meta):
    """写入用户的数据集排序元数据。"""
    user_input_folder = os.path.join(INPUTS_FOLDER, username)
    os.makedirs(user_input_folder, exist_ok=True)
    meta_path = _dataset_meta_path(username)
    with open(meta_path, "w", encoding="utf-8") as f:
        json.dump({"datasets": datasets_meta}, f, ensure_ascii=False, indent=2)


def _dataset_fallback_created_at(user_input_folder, user_result_folder, dataset):
    """为没有元数据的旧数据集提供一次性兜底时间。"""
    candidates = []
    for base_folder in (user_input_folder, user_result_folder):
        dataset_folder = os.path.join(base_folder, dataset)
        if os.path.exists(dataset_folder):
            candidates.append(os.path.getctime(dataset_folder))
    return min(candidates) if candidates else time.time()


def _record_dataset_created(username, dataset, created_at=None, overwrite=False):
    """记录数据集创建时间，作为跨复制操作稳定存在的排序依据。"""
    datasets_meta = _load_dataset_meta(username)
    if overwrite or dataset not in datasets_meta or "created_at" not in datasets_meta[dataset]:
        datasets_meta[dataset] = {
            "created_at": created_at if created_at is not None else time.time()
        }
        _save_dataset_meta(username, datasets_meta)


def _remove_dataset_meta(username, dataset):
    """删除数据集对应的排序元数据。"""
    datasets_meta = _load_dataset_meta(username)
    if dataset in datasets_meta:
        datasets_meta.pop(dataset, None)
        _save_dataset_meta(username, datasets_meta)


def _sync_dataset_meta(username, datasets, user_input_folder, user_result_folder):
    """为没有元数据的历史数据集补齐创建时间，并返回完整元数据。"""
    datasets_meta = _load_dataset_meta(username)
    changed = False
    for dataset in datasets:
        if dataset not in datasets_meta or "created_at" not in datasets_meta[dataset]:
            datasets_meta[dataset] = {
                "created_at": _dataset_fallback_created_at(
                    user_input_folder, user_result_folder, dataset
                )
            }
            changed = True
    if changed:
        _save_dataset_meta(username, datasets_meta)
    return datasets_meta

def smart_read(file_path, filename):
    ext = os.path.splitext(filename)[1].lower().strip()
    try:
        if ext == ".csv":
            return pd.read_csv(file_path)
        elif ext == ".txt" or ext == "":
            try:
                return pd.read_csv(file_path, sep="\t", comment="#", header=None)
            except Exception:
                return pd.read_csv(file_path, header=None)
        elif ext in [".xls", ".xlsx"]:
            return pd.read_excel(file_path)
        else:
            try:
                return pd.read_csv(file_path, sep="\t", comment="#", header=None)
            except Exception:
                return pd.read_csv(file_path, header=None)
    except Exception as e:
        error_msg = f"无法解析文件 {filename}: {e}"
        logger.error(error_msg)
        raise ValueError(error_msg)

def process_data(input_folder, output_folder, filename):
    """原有的process_data函数作为备用"""
    input_path = os.path.join(input_folder, filename)
    logger.info(f"处理文件: {filename}")
    
    try:
        df = smart_read(input_path, filename)
        
        if df.shape[1] < 2:
            error_msg = f"文件 {filename} 列数不足，至少需要两列数据"
            logger.error(error_msg)
            raise ValueError(error_msg)
        
        plt.figure()
        try:
            plt.plot(df.iloc[:, 0], df.iloc[:, 1], 'o-')
            plt.xlabel("X")
            plt.ylabel("Y")
            plt.title(f"{filename}")
            
            # 生成对应的图片文件名（保持原名，只改扩展名）
            img_filename = os.path.splitext(filename)[0] + ".png"
            img_path = os.path.join(output_folder, img_filename)
            plt.savefig(img_path, bbox_inches='tight')
            logger.info(f"生成图片: {img_filename}")
        finally:
            plt.close('all')
        
        return img_filename  # 只返回文件名，不返回完整路径
    except Exception as e:
        logger.error(f"处理文件 {filename} 失败: {e}")
        raise

def _fallback_process_one_by_one(input_folder, output_folder):
    """Auxiliary function: Process files one by one using the legacy process_data"""
    results = {}
    input_files = [f for f in os.listdir(input_folder) 
                  if f.lower().endswith(('.txt', '.csv'))
                  and os.path.isfile(os.path.join(input_folder, f))]
    
    for filename in input_files:
        try:
            img_filename = process_data(input_folder, output_folder, filename)
            results[filename] = [img_filename]
        except Exception as e:
            logger.error(f"处理文件 {filename} 失败: {e}")
            results[filename] = []
    return results

def _input_files_for_iv_fit(input_folder):
    """收集本轮需要参与 IV 拟合的原始输入文件名。

    Web 端的拟合函数会遍历输入目录中的普通文件。这里需要先排除历史异常中断
    可能残留在输入目录中的 PNG/JSON 派生文件，避免把旧结果文件当成原始数据处理。

    Args:
        input_folder (str): 当前用户、当前数据集对应的输入目录。

    Returns:
        list[str]: 原始输入文件名列表，不包含目录和已知的结果派生文件。
    """
    input_files = []
    for filename in os.listdir(input_folder):
        file_path = os.path.join(input_folder, filename)
        if not os.path.isfile(file_path):
            continue
        if filename.lower().endswith(GENERATED_RESULT_SUFFIXES):
            continue
        input_files.append(filename)
    return input_files

def _list_input_data_files(username, dataset):
    """列出当前用户、当前数据集中的原始输入文件名。

    该函数供后续 Web 工具复用，只返回 inputs 目录下的普通原始数据文件，
    排除 PNG/JSON 等派生结果文件，避免工具把历史输出当作输入数据。
    """
    input_folder = os.path.join(INPUTS_FOLDER, username, dataset)
    if not os.path.isdir(input_folder):
        return []
    return _input_files_for_iv_fit(input_folder)

def _resolve_input_filename_for_delete(input_folder, requested_filename):
    """根据前端传入的文件名解析真实的 inputs 源文件名。

    旧前端会把 `xxx_fit.png` 反推成 `xxx.txt`。当真实源文件没有后缀或不是
    `.txt` 时，这里按文件名主体兜底匹配，避免只删除结果图而漏删源文件。
    """
    if not os.path.isdir(input_folder):
        return requested_filename
    requested_path = os.path.join(input_folder, requested_filename)
    if os.path.isfile(requested_path):
        return requested_filename

    requested_stem = os.path.splitext(requested_filename)[0]
    for candidate in os.listdir(input_folder):
        candidate_path = os.path.join(input_folder, candidate)
        if not os.path.isfile(candidate_path):
            continue
        if os.path.splitext(candidate)[0] == requested_stem:
            return candidate

    return requested_filename

def _extract_single_ic_from_fit_json(json_path):
    """从单个 `_fit.json` 结果文件中提取用于 Jc 预填的 Ic。

    Jc 预填只使用已经完成拟合的 JJu/JJo 结果，跳过 JJa/JJs 和 R 等
    不适合直接用于单结 Jc 拟合的曲线类型。返回的 Ic 先统一为 A，
    具体预填显示单位由接口根据有效 JSON 中最常见的绘图单位决定。
    """
    try:
        with open(json_path, "r", encoding="utf-8") as f:
            data = json.load(f)

        iv_chart = data.get("chart", {}).get("iv", {})
        aux = iv_chart.get("aux", {})
        curve_type = aux.get("curve_type")
        if curve_type not in ("JJu", "JJo"):
            return None, None, None

        storage_unit = data.get("storage_unit", {})
        current_multiplier = _current_unit_multiplier(storage_unit.get("y_i_unit"))
        ic_candidates = []
        for key in ("ic_pos", "ic_neg"):
            value = aux.get(key)
            if value is None:
                continue
            try:
                abs_value = abs(float(value) * current_multiplier)
            except (TypeError, ValueError):
                continue
            ic_candidates.append(abs_value)

        if not ic_candidates:
            return None, None, "未提取到有效 Ic"

        ic_value = max(ic_candidates)
        if ic_value <= 0:
            # Ic+ 和 Ic- 都为 0 的结果不适合预填，静默跳过。
            return None, None, None

        axis_unit = data.get("axis_unit", {})
        prefill_unit = _normalize_prefill_ic_unit(axis_unit.get("y_i_unit"))
        return ic_value, prefill_unit, None
    except Exception as e:
        return None, None, str(e)

def _cleanup_previous_iv_results(input_files, input_folder, output_folder):
    """清理本轮拟合文件对应的旧 PNG/JSON 派生结果。

    当后端算法更新后，同一个原始文件的曲线类型可能从 JJa/JJs 变成 JJu/JJo。
    如果不先删除旧的 Ic spread 图片和 JSON，历史 results 目录中的残留文件仍会被
    Web 端扫描并展示，导致 JJu/JJo 看起来也有 Ic spread 图。

    Args:
        input_files (list[str]): 本轮要处理的原始输入文件名。
        input_folder (str): 输入目录。这里也会清理异常中断时残留的派生文件。
        output_folder (str): 结果目录。这里保存前端历史记录实际展示的结果文件。

    Returns:
        int: 成功删除的旧派生文件数量。
    """
    deleted_count = 0
    for input_file in input_files:
        base_name = os.path.splitext(input_file)[0]
        # 只删除固定后缀的派生结果，避免误删名称相近的其他原始数据文件。
        derived_filenames = (
            base_name + ".png",
            base_name + "_fit.png",
            base_name + "_fit.json",
            base_name + "_Ic_spread.png",
            base_name + "_Ic_spread.json",
            base_name + "_Ic_spread_JJs.png",
        )
        for filename in derived_filenames:
            for folder in (input_folder, output_folder):
                file_path = os.path.join(folder, filename)
                if not os.path.isfile(file_path):
                    continue
                try:
                    os.remove(file_path)
                    deleted_count += 1
                    logger.info(f"已清理旧IV结果文件: {file_path}")
                except OSError as e:
                    logger.warning(f"清理旧IV结果文件失败 {file_path}: {e}")
    return deleted_count

def process_iv_data(input_folder, output_folder, config=None):
    """整批共用配置；只报告本轮真实成功的文件，不回退到旧绘图流程。"""
    if not IV_FIT_AVAILABLE:
        raise RuntimeError("IV 拟合模块不可用，无法执行分析设置")
    input_files = _input_files_for_iv_fit(input_folder)
    _cleanup_previous_iv_results(input_files, input_folder, output_folder)
    original_files = set(os.listdir(input_folder))
    outcomes = iv_fit(input_folder, config)
    generated = set()
    for filename in set(os.listdir(input_folder)) - original_files:
        src = os.path.join(input_folder, filename)
        if not os.path.isfile(src) or not filename.lower().endswith(GENERATED_RESULT_SUFFIXES):
            continue
        dst = os.path.join(output_folder, filename)
        os.replace(src, dst)
        generated.add(filename)

    results = {}
    for filename in input_files:
        base = os.path.splitext(filename)[0]
        expected = (base + "_fit.png", base + "_fit.json", base + "_Ic_spread.png",
                    base + "_Ic_spread.json", base + "_Ic_spread_JJs.png")
        if outcomes.get(filename) and base + "_fit.png" in generated and base + "_fit.json" in generated:
            results[filename] = [name for name in expected if name in generated]
        else:
            results[filename] = []
    return results

@app.route('/')
def index():
    logger.info("访问首页")
    return render_template("index.html")

@app.route('/app-js-versions', methods=['GET'])
def app_js_versions():
    """返回当前 Web 端本地 JS 文件版本，用于旧页面在执行关键操作前自检。"""
    response = jsonify({"versions": _js_asset_versions()})
    response.headers['Cache-Control'] = 'no-store'
    return response

# 列出所有用户
@app.route('/users', methods=['GET'])
def list_users():
    ensure_default_user()
    # 同时检查inputs和results文件夹
    input_users = [name for name in os.listdir(INPUTS_FOLDER) 
                   if os.path.isdir(os.path.join(INPUTS_FOLDER, name))]
    result_users = [name for name in os.listdir(RESULTS_FOLDER) 
                    if os.path.isdir(os.path.join(RESULTS_FOLDER, name))]
    
    # 合并用户列表，去重
    all_users = list(set(input_users + result_users))
    all_users = sorted(all_users)
    
    if DEFAULT_USER in all_users:
        all_users.remove(DEFAULT_USER)
        all_users.insert(0, DEFAULT_USER)
    
    logger.info(f"列出用户，共 {len(all_users)} 个用户")
    return jsonify(all_users)

# 创建用户
@app.route('/users/create', methods=['POST'])
def create_user():
    username = request.form.get("username", "").strip()
    logger.info(f"创建用户请求，用户名: {username}")
    
    if not username:
        logger.warning("创建用户失败: 用户名为空")
        return jsonify({"success": False, "message": "用户名不能为空"})
    
    # 在inputs和results中都创建用户文件夹
    user_input_folder = os.path.join(INPUTS_FOLDER, username)
    user_result_folder = os.path.join(RESULTS_FOLDER, username)
    os.makedirs(user_input_folder, exist_ok=True)
    os.makedirs(user_result_folder, exist_ok=True)
    
    logger.info(f"用户创建成功: {username}, 路径: {user_input_folder}")
    return jsonify({"success": True, "username": username})

# 列出某用户的所有数据集
@app.route('/datasets', methods=['GET'])
def list_datasets():
    username = request.args.get("username", "").strip()
    logger.info(f"列出数据集请求，用户: {username}")
    
    if not username:
        logger.warning("列出数据集失败: 用户名为空")
        return jsonify([])
    
    user_input_folder = os.path.join(INPUTS_FOLDER, username)
    user_result_folder = os.path.join(RESULTS_FOLDER, username)
    
    # 获取inputs和results中的数据集，合并去重
    input_datasets = []
    result_datasets = []
    
    if os.path.exists(user_input_folder):
        input_datasets = [name for name in os.listdir(user_input_folder)
                         if os.path.isdir(os.path.join(user_input_folder, name))
                         and not name.startswith("_deleted_")]  # 跳过标记删除的文件夹
    
    if os.path.exists(user_result_folder):
        result_datasets = [name for name in os.listdir(user_result_folder)
                          if os.path.isdir(os.path.join(user_result_folder, name)) 
                          and not name.startswith("_deleted_")]  # 跳过标记删除的文件夹
    
    # 合并数据集列表，去重
    all_datasets = list(set(input_datasets + result_datasets))
    
    datasets_meta = _sync_dataset_meta(
        username, all_datasets, user_input_folder, user_result_folder
    )
    
    # 按应用记录的创建时间排序 - 升序（老的在前，新的在后）。
    # 不直接依赖目录 ctime，因为复制 static 文件夹会重置文件系统创建时间。
    all_datasets.sort(
        key=lambda d: (datasets_meta.get(d, {}).get("created_at", float("inf")), d)
    )
    
    # 返回原始数据集名称，不要编码！
    # 之前错误的代码：encoded_datasets = [urllib.parse.quote(dataset, safe='') for dataset in all_datasets]
    # 应该直接返回原始名称
    logger.info(f"用户 {username} 共有 {len(all_datasets)} 个数据集")
    return jsonify(all_datasets)  # 直接返回原始名称

# 创建数据集
@app.route('/datasets/create', methods=['POST'])
def create_dataset():
    username = request.form.get("username", "").strip()
    dataset = request.form.get("dataset", "").strip()
    logger.info(f"创建数据集请求，用户: {username}, 数据集: {dataset}")
    
    if not username or not dataset:
        logger.warning("创建数据集失败: 用户名或数据集名为空")
        return jsonify({"success": False, "message": "用户名或数据集不能为空"})
    
    user_input_folder = os.path.join(INPUTS_FOLDER, username)
    user_result_folder = os.path.join(RESULTS_FOLDER, username)
    
    if not os.path.exists(user_input_folder):
        os.makedirs(user_input_folder, exist_ok=True)
    if not os.path.exists(user_result_folder):
        os.makedirs(user_result_folder, exist_ok=True)
    
    # 在inputs和results中都创建数据集文件夹
    ds_input_folder = os.path.join(user_input_folder, dataset)
    ds_result_folder = os.path.join(user_result_folder, dataset)
    os.makedirs(ds_input_folder, exist_ok=True)
    os.makedirs(ds_result_folder, exist_ok=True)
    _record_dataset_created(username, dataset)
    
    logger.info(f"数据集创建成功: {dataset}, 路径: {ds_input_folder}")
    return jsonify({"success": True, "dataset": dataset})

# 删除数据集
@app.route('/datasets/delete', methods=['POST'])
def delete_dataset():
    username = request.form.get("username", "").strip()
    dataset = request.form.get("dataset", "").strip()
    logger.info(f"删除数据集请求，用户: {username}, 数据集: {dataset}")
    
    if not username or not dataset:
        logger.warning("删除数据集失败: 用户名或数据集名为空")
        return jsonify({"success": False, "message": "用户名或数据集不能为空"})
    
    user_input_folder = os.path.join(INPUTS_FOLDER, username)
    user_result_folder = os.path.join(RESULTS_FOLDER, username)
    ds_input_folder = os.path.join(user_input_folder, dataset)
    ds_result_folder = os.path.join(user_result_folder, dataset)
    
    if not os.path.exists(user_input_folder):
        logger.warning(f"删除数据集失败: 用户 {username} 不存在")
        return jsonify({"success": False, "message": "用户不存在"})
    
    try:
        # 标记删除inputs文件夹
        if os.path.exists(ds_input_folder):
            timestamp = int(time.time())
            deleted_input_folder = os.path.join(user_input_folder, f"_deleted_{dataset}_{timestamp}")
            
            # 如果已存在同名的删除标记文件夹，先删除它
            if os.path.exists(deleted_input_folder):
                shutil.rmtree(deleted_input_folder, ignore_errors=True)
                logger.info(f"已清理旧的inputs删除标记文件夹: {deleted_input_folder}")
            
            os.rename(ds_input_folder, deleted_input_folder)
            logger.info(f"已标记删除inputs文件夹: {ds_input_folder} -> {deleted_input_folder}")
        else:
            logger.info(f"inputs文件夹不存在: {ds_input_folder}")
        
        # 标记删除results文件夹
        if os.path.exists(ds_result_folder):
            timestamp = int(time.time())
            deleted_result_folder = os.path.join(user_result_folder, f"_deleted_{dataset}_{timestamp}")
            
            # 如果已存在同名的删除标记文件夹，先删除它
            if os.path.exists(deleted_result_folder):
                shutil.rmtree(deleted_result_folder, ignore_errors=True)
                logger.info(f"已清理旧的results删除标记文件夹: {deleted_result_folder}")
            
            os.rename(ds_result_folder, deleted_result_folder)
            logger.info(f"已标记删除results文件夹: {ds_result_folder} -> {deleted_result_folder}")
        else:
            logger.info(f"results文件夹不存在: {ds_result_folder}")
        
        logger.info(f"数据集 '{dataset}' 标记删除成功")
        _remove_dataset_meta(username, dataset)
        return jsonify({"success": True, "message": f"数据集 '{dataset}' 已标记删除"})
    
    except Exception as e:
        error_msg = f"删除数据集失败: {str(e)}"
        logger.error(error_msg)
        return jsonify({"success": False, "message": error_msg})

@app.route('/upload', methods=['POST'])
def upload_files():
    username = request.form.get("username", DEFAULT_USER).strip()
    batchname = request.form.get("batchname", "dataset1").strip()
    user_input_folder = os.path.join(INPUTS_FOLDER, username)
    batch_input_folder = os.path.join(user_input_folder, batchname)
    
    logger.info(f"上传文件请求，用户: {username}, 数据集: {batchname}")
    
    # 创建必要的文件夹
    os.makedirs(batch_input_folder, exist_ok=True)
    
    files = request.files.getlist("datafiles")
    results = []
    
    logger.info(f"共收到 {len(files)} 个文件")
    
    for i, f in enumerate(files):
        try:
            # 清理是否有不安全的文件名
            if not f.filename:
                continue
            # safe_name = secure_filename(f.filename) # secure_filename strips Chinese characters
            safe_name = custom_secure_filename(f.filename)
            if f.filename.replace('\\', '/').rsplit('/', 1)[-1].lower() == '.config':
                raise ValueError(".config 是系统保留目录名")
            
            # 保存原始文件到inputs文件夹
            input_path = os.path.join(batch_input_folder, safe_name)
            mark_unfitted(batch_input_folder)
            f.save(input_path)
            
            logger.info(f"文件上传成功: {safe_name} -> {input_path}")
            results.append({
                "success": True, 
                "filename": safe_name,
                "message": f"{safe_name} 上传成功"
            })
        except Exception as e:
            error_msg = f"文件上传失败 {f.filename}: {e}"
            logger.error(error_msg)
            results.append({
                "success": False, 
                "filename": f.filename if f else "unknown",
                "error": str(e)
            })
    
    return jsonify(results)

# 如果需要更精确的进度跟踪，可以添加以下路由（可选）
@app.route('/upload-progress', methods=['GET'])
def get_upload_progress():
    """获取上传进度（可选功能）"""
    upload_id = request.args.get('upload_id')
    if upload_id in upload_progress:
        return jsonify(upload_progress[upload_id])
    return jsonify({"progress": 0, "status": "unknown"})

@app.route('/tools/check-output-file', methods=['POST'])
def check_tool_output_file():
    """检查当前数据集 results 目录下是否存在同名工具输出 PNG。"""
    payload = request.get_json(silent=True) or request.form
    username = (payload.get("username") or DEFAULT_USER).strip()
    dataset = (payload.get("dataset") or "").strip()
    output_filename = (payload.get("output_filename") or "").strip()

    if not username or not dataset:
        return jsonify({"success": False, "message": "用户名或数据集不能为空"})

    try:
        filename = _validate_tool_output_filename(output_filename)
        conflict_paths = [
            _tool_result_path(username, dataset, candidate)
            for candidate in _tool_conflict_filenames(filename)
        ]
    except ValueError as e:
        logger.warning(f"工具输出文件检查参数非法: {e}")
        return jsonify({"success": False, "message": str(e)})

    exists = any(os.path.isfile(file_path) for file_path in conflict_paths)
    return jsonify({
        "success": True,
        "exists": exists,
        "filename": filename,
    })

@app.route('/tools/input-files', methods=['GET'])
def get_tool_input_files():
    """返回当前数据集可供 Web 绘图工具选择的原始输入文件。"""
    username = request.args.get("username", DEFAULT_USER).strip()
    dataset = request.args.get("dataset", "").strip()

    if not username or not dataset:
        return jsonify({"success": False, "message": "用户名或数据集不能为空"})

    try:
        return jsonify({
            "success": True,
            "files": _list_input_data_files(username, dataset),
        })
    except ValueError as e:
        logger.warning(f"工具输入文件列表参数非法: {e}")
        return jsonify({"success": False, "message": str(e)})
    except Exception as e:
        logger.exception(f"获取工具输入文件列表失败: {e}")
        return jsonify({"success": False, "message": f"获取工具输入文件列表失败: {e}"})

@app.route('/tools/jc-fit/prefill', methods=['GET'])
def prefill_jc_fit():
    """从当前数据集已有 `_fit.json` 结果中提取 Ic，用于预填 Jc 拟合表格。"""
    username = request.args.get("username", DEFAULT_USER).strip()
    dataset = request.args.get("dataset", "").strip()

    if not username or not dataset:
        return jsonify({"success": False, "message": "用户名或数据集不能为空"})

    result_folder = _dataset_result_dir(username, dataset)
    ic_values = []
    warnings = []

    if not os.path.isdir(result_folder):
        return jsonify({
            "success": True,
            "ic_values": [],
            "ic_unit": "uA",
            "warnings": [],
        })

    fit_json_files = sorted(
        filename for filename in os.listdir(result_folder)
        if filename.lower().endswith("_fit.json")
        and os.path.isfile(os.path.join(result_folder, filename))
    )

    for filename in fit_json_files:
        json_path = os.path.join(result_folder, filename)
        ic_value, prefill_unit, warning = _extract_single_ic_from_fit_json(json_path)
        if ic_value is not None:
            ic_values.append((ic_value, prefill_unit))
        if warning:
            warnings.append(f"{filename}: {warning}")

    unit_counter = Counter(unit for _, unit in ic_values if unit)
    ic_unit = unit_counter.most_common(1)[0][0] if unit_counter else "uA"
    ic_multiplier = _current_unit_multiplier(ic_unit)
    converted_ic_values = sorted(value / ic_multiplier for value, _ in ic_values)

    return jsonify({
        "success": True,
        "ic_values": converted_ic_values,
        "ic_unit": ic_unit,
        "warnings": warnings,
    })

@app.route('/tools/jc-fit', methods=['POST'])
def create_jc_fit_plot():
    """根据前端参数执行 Jc 拟合，并在当前数据集 results 目录生成 PNG。"""
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        payload = request.form

    username = (payload.get("username") or DEFAULT_USER).strip()
    dataset = (payload.get("dataset") or "").strip()
    output_filename = (payload.get("output_filename") or "").strip()
    title = (payload.get("title") or "").strip()
    overwrite = _parse_bool(payload.get("overwrite", False))

    if not username or not dataset:
        return jsonify({"success": False, "message": "用户名或数据集不能为空"})

    try:
        display_filename = _validate_tool_output_filename(output_filename)
        filename = _prefixed_tool_filename(display_filename, TOOL_JC_PREFIX)
        shape_text = (payload.get("junction_shape") or "").strip()
        shape_map = {
            "方结": "square",
            "圆结": "circle",
            "square": "square",
            "circle": "circle",
        }
        if shape_text not in shape_map:
            return jsonify({"success": False, "message": "结类型只支持方结或圆结"})
        junction_shape = shape_map[shape_text]

        sizes_um, sizes_error = _parse_positive_number_list(
            _payload_list_value(payload, "sizes_um"), "结尺寸"
        )
        if sizes_error:
            return jsonify({"success": False, "message": sizes_error})

        ic_values, ic_error = _parse_positive_number_list(
            _payload_list_value(payload, "ic_values"), "Ic"
        )
        if ic_error:
            return jsonify({"success": False, "message": ic_error})

        if len(sizes_um) != len(ic_values):
            raise ValueError("结尺寸和 Ic 数量必须一致")
        if len(sizes_um) < 2:
            raise ValueError("Jc 拟合至少需要 2 组有效数据")

        ic_unit = _normalize_prefill_ic_unit(payload.get("ic_unit", "A"))
        if not ic_unit:
            raise ValueError("Ic 单位只支持 nA、uA、mA、A")
        ic_multiplier = _current_unit_multiplier(ic_unit)
        ic_values_a = [value * ic_multiplier for value in ic_values]

        result_folder = _dataset_result_dir(username, dataset)
        os.makedirs(result_folder, exist_ok=True)
        file_path = _tool_result_path(username, dataset, filename)
        conflict_paths = [
            _tool_result_path(username, dataset, candidate)
            for candidate in _tool_conflict_filenames(display_filename)
        ]

        if any(os.path.exists(path) for path in conflict_paths) and not overwrite:
            return jsonify({
                "success": False,
                "conflict": True,
                "message": "同名图片已存在",
                "filename": display_filename,
                "stored_filename": filename,
            })

        if overwrite:
            for conflict_path in conflict_paths:
                if conflict_path != file_path and os.path.isfile(conflict_path):
                    os.remove(conflict_path)

        fit_result = fit_jc(sizes_um, ic_values_a, junction_shape)
        fig = plot_jc_fit(
            sizes_um,
            ic_values_a,
            fit_result,
            title=title or None,
            save_path=file_path,
            show=False,
        )
        if fig is not None:
            plt.close(fig)

        return jsonify({
            "success": True,
            "filename": display_filename,
            "stored_filename": filename,
            "img_url": _tool_result_url(username, dataset, filename),
        })
    except ValueError as e:
        logger.warning(f"Jc 拟合参数非法: {e}")
        return jsonify({"success": False, "message": str(e)})
    except Exception as e:
        logger.exception(f"Jc 拟合图片生成失败: {e}")
        return jsonify({"success": False, "message": f"Jc 拟合图片生成失败: {e}"})

@app.route('/tools/multi-iv-plot', methods=['POST'])
def create_multi_iv_plot():
    """根据前端选择的当前数据集文件生成多 IV 曲线 PNG。"""
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        payload = request.form

    username = (payload.get("username") or DEFAULT_USER).strip()
    dataset = (payload.get("dataset") or "").strip()
    output_filename = (payload.get("output_filename") or "").strip()
    title = (payload.get("title") or "").strip()
    show_labels = _parse_bool(payload.get("show_labels", True), default=True)
    offset_enabled = _parse_bool(payload.get("offset_enabled", False))
    overwrite = _parse_bool(payload.get("overwrite", False))

    if not username or not dataset:
        return jsonify({"success": False, "message": "用户名或数据集不能为空"})

    try:
        display_filename = _validate_tool_output_filename(output_filename)
        filename = _prefixed_tool_filename(display_filename, TOOL_MULTI_IV_PREFIX)
        selected_files, filenames_error = _parse_filename_list(
            _payload_list_value(payload, "filenames")
        )
        if filenames_error:
            return jsonify({"success": False, "message": filenames_error})

        input_folder = os.path.join(INPUTS_FOLDER, username, dataset)
        if not os.path.isdir(input_folder):
            raise ValueError("数据集输入文件夹不存在")

        available_files = set(_list_input_data_files(username, dataset))
        invalid_files = [
            selected_file
            for selected_file in selected_files
            if selected_file not in available_files
        ]
        if invalid_files:
            raise ValueError(f"文件不属于当前数据集或不存在: {', '.join(invalid_files)}")

        result_folder = _dataset_result_dir(username, dataset)
        os.makedirs(result_folder, exist_ok=True)
        file_path = _tool_result_path(username, dataset, filename)

        conflict_paths = [
            _tool_result_path(username, dataset, candidate)
            for candidate in _tool_conflict_filenames(display_filename)
        ]

        if any(os.path.exists(path) for path in conflict_paths) and not overwrite:
            return jsonify({
                "success": False,
                "conflict": True,
                "message": "同名图片已存在",
                "filename": display_filename,
                "stored_filename": filename,
            })

        if overwrite:
            for conflict_path in conflict_paths:
                if conflict_path != file_path and os.path.isfile(conflict_path):
                    os.remove(conflict_path)

        iv_data = [
            _read_multi_iv_curve_from_input_file(input_folder, selected_file, username, dataset)
            for selected_file in selected_files
        ]
        labels = [
            os.path.splitext(selected_file)[0]
            for selected_file in selected_files
        ] if show_labels else None

        fig = plot_multi_iv_curves(
            iv_data,
            title=title or None,
            labels=labels,
            offset_enabled=offset_enabled,
            save_path=file_path,
            show=False,
        )
        if fig is None:
            return jsonify({"success": False, "message": "多 IV 曲线绘图失败：存在无效 V 数据"})
        plt.close(fig)

        return jsonify({
            "success": True,
            "filename": display_filename,
            "stored_filename": filename,
            "img_url": _tool_result_url(username, dataset, filename),
        })
    except ValueError as e:
        logger.warning(f"多 IV 曲线绘图参数非法: {e}")
        return jsonify({"success": False, "message": str(e)})
    except Exception as e:
        logger.exception(f"多 IV 曲线绘图生成失败: {e}")
        return jsonify({"success": False, "message": f"多 IV 曲线绘图生成失败: {e}"})

# 执行拟合操作
@app.route('/process', methods=['POST'])
def process_files():
    username = request.form.get("username", DEFAULT_USER).strip()
    batchname = request.form.get("batchname", "dataset1").strip()
    render_mode = request.form.get("render_mode", "png").strip()
    
    logger.info(f"开始处理文件，用户: {username}, 数据集: {batchname}, 渲染模式: {render_mode}")
    
    user_input_folder = os.path.join(INPUTS_FOLDER, username)
    user_result_folder = os.path.join(RESULTS_FOLDER, username)
    batch_input_folder = os.path.join(user_input_folder, batchname)
    batch_result_folder = os.path.join(user_result_folder, batchname)
    
    # 创建结果文件夹
    os.makedirs(batch_result_folder, exist_ok=True)
    
    if not os.path.exists(batch_input_folder):
        error_msg = "数据集不存在或没有上传文件"
        logger.error(error_msg)
        return jsonify({"success": False, "message": error_msg})
    
    results = []
    processed_count = 0
    error_count = 0
    
    # 获取当前时间戳
    timestamp = int(time.time())
    
    try:
        previous_config = load_config(batch_input_folder)
        raw_settings = request.form.get("analysis_config")
        settings = (validate_settings(json.loads(raw_settings)) if raw_settings is not None
                    else previous_config["settings"])
        config = build_pipeline_config(settings)
        settings_pending = previous_config["settings_pending"] or settings != previous_config["settings"]
    except (ValueError, TypeError) as error:
        return jsonify(success=False, message=f"分析设置无效: {error}"), 400

    try:
        fit_config = save_config(batch_input_folder, settings, settings_pending=settings_pending)
        input_files = _input_files_for_iv_fit(batch_input_folder)
        # 使用新的批量IV拟合函数处理整个文件夹
        processing_results = process_iv_data(batch_input_folder, batch_result_folder, config)
        
        # 处理结果映射：{filename: [img1, img2, ...]}
        for filename in input_files:
            generated_files = processing_results.get(filename, [])
            if generated_files:
                # 为每个生成的文件构建URL
                img_urls = []
                json_urls = []
                for gen_filename in generated_files:
                    file_url = _result_file_url(username, batchname, gen_filename)
                    if gen_filename.endswith('.json'):
                        json_urls.append(file_url)
                    else:
                        img_urls.append(file_url)
                
                # 如果有多个图片/JSON，提取主文件
                main_img_url = img_urls[0] if img_urls else ""
                main_json_url = ""
                for j_url in json_urls:
                    if '_fit.json' in j_url:
                        main_json_url = j_url
                        break
                if not main_json_url and json_urls:
                    main_json_url = json_urls[0]

                res_info = {
                    "success": True,
                    "filename": filename,
                    "img_url": main_img_url,
                    "img_urls": img_urls,
                    "message": f"{filename} 拟合成功，生成 {len(generated_files)} 个文件"
                }

                if render_mode == 'echarts':
                    res_info["json_url"] = main_json_url
                    res_info["json_urls"] = json_urls

                results.append(res_info)
                processed_count += 1
                logger.info(f"文件处理成功: {filename}, 生成文件: {len(generated_files)}个")
            else:
                results.append({
                    "success": False,
                    "filename": filename,
                    "error": f"{filename} 处理失败，未生成图片"
                })
                error_count += 1
                logger.warning(f"文件处理失败: {filename}, 未生成图片")
        if processed_count > 0 and error_count == 0:
            fit_config = save_config(batch_input_folder, settings, "fitted")
    except Exception as e:
        error_msg = f"批量处理失败: {str(e)}"
        logger.error(error_msg)
        return jsonify({
            "success": False,
            "message": error_msg,
            "processed": 0,
            "errors": 1,
            "results": [],
            "fit_state": "unfitted",
            "settings_pending": settings_pending,
            "settings": settings
        })
    
    logger.info(f"处理完成，成功: {processed_count}, 失败: {error_count}")
    return jsonify({
        "success": True if processed_count > 0 else False,
        "processed": processed_count,
        "errors": error_count,
        "results": results,
        "fit_state": fit_config["fit_state"],
        "settings_pending": fit_config["settings_pending"],
        "settings": fit_config["settings"],
        "timestamp": timestamp
    })

# 检查inputs文件夹中的文件数量
@app.route('/check-inputs', methods=['GET'])
def check_inputs():
    username = request.args.get("username", DEFAULT_USER).strip()
    dataset = request.args.get("dataset", "").strip()
    
    logger.debug(f"检查输入文件数量，用户: {username}, 数据集: {dataset}")
    
    if not username or not dataset:
        logger.warning("检查输入文件失败: 用户名或数据集名为空")
        return jsonify({"file_count": 0})
    
    # 解码数据集名称
    decoded_dataset = urllib.parse.unquote(dataset)
    input_folder = os.path.join(INPUTS_FOLDER, username, decoded_dataset)
    
    if not os.path.exists(input_folder):
        logger.info(f"输入文件夹不存在: {input_folder}")
        return jsonify({"file_count": 0})
    
    try:
        # 统计文件夹中的文件数量（排除子文件夹）
        file_count = len(_input_files_for_iv_fit(input_folder))
        
        logger.info(f"文件夹 {input_folder} 中共有 {file_count} 个文件")
        return jsonify({"file_count": file_count})
    except Exception as e:
        error_msg = f"检查inputs文件夹失败: {e}"
        logger.error(error_msg)
        return jsonify({"file_count": 0})

# 检查文件是否已存在
@app.route('/check-file', methods=['GET'])
def check_file():
    username = request.args.get("username", DEFAULT_USER).strip()
    dataset = request.args.get("dataset", "").strip()
    filename = request.args.get("filename", "").strip()
    
    logger.debug(f"检查文件是否存在，用户: {username}, 数据集: {dataset}, 文件名: {filename}")
    
    if not username or not dataset or not filename:
        logger.warning("检查文件失败: 参数不完整")
        return jsonify({"exists": False})
    
    # 解码数据集名称和文件名
    decoded_dataset = urllib.parse.unquote(dataset)
    decoded_filename = urllib.parse.unquote(filename)
    
    input_folder = os.path.join(INPUTS_FOLDER, username, decoded_dataset)
    input_file_path = os.path.join(input_folder, decoded_filename)
    
    # 检查文件是否已存在
    exists = os.path.exists(input_file_path) and os.path.isfile(input_file_path)
    
    logger.info(f"文件 {decoded_filename} 是否存在: {exists}")
    return jsonify({"exists": exists})

# 返回用户下所有数据集及其信息
@app.route('/history', methods=['GET'])
def history():
    username = request.args.get("username", DEFAULT_USER).strip()
    logger.info(f"获取历史数据，用户: {username}")
    
    user_result_folder = os.path.join(RESULTS_FOLDER, username)
    history_data = {}
    
    if os.path.exists(user_result_folder):
        for batch in os.listdir(user_result_folder):
            # 跳过已删除的数据集（以_deleted_开头）
            if batch.startswith("_deleted_"):
                continue
                
            batch_folder = os.path.join(user_result_folder, batch)
            if not os.path.isdir(batch_folder):
                continue
            
            files = []
            summary_table = None
            json_files = {}
            
            for f in os.listdir(batch_folder):
                if f.lower().endswith(".png"):
                    file_url = _result_file_url(username, batch, f)
                    
                    if f.lower() == "summary_table.png":
                        summary_table = file_url
                    else:
                        files.append(file_url)

                    json_filename = _related_json_filename(f)
                    if json_filename:
                        json_path = os.path.join(batch_folder, json_filename)
                        if os.path.exists(json_path):
                            json_files[f] = _result_file_url(username, batch, json_filename)
            
            try:
                # 普通 IV 结果图在前，工具图在后；各组内部按修改时间排序。
                files.sort(key=lambda p: _result_file_sort_key(batch_folder, p))
            except Exception as e:
                logger.warning(f"排序文件时出错: {e}")
                files.sort(key=lambda p: p.split('/')[-1].split('?')[0])
            
            # 关键修改：使用原始dataset名称作为键，而不是编码后的名称
            # 这样前端可以用原始名称直接查找
            history_data[batch] = {  # 修改这里：使用原始batch名称作为键
                "files": files,
                "summary_table": summary_table,
                "json_files": json_files
            }
        
        logger.info(f"用户 {username} 共有 {len(history_data)} 个历史数据集")
    else:
        logger.info(f"用户 {username} 没有历史数据")
    
    return jsonify(history_data)

# Web 工具图删除：只删除 results 中的工具 PNG。
@app.route('/tools/delete-result-file', methods=['POST'])
def delete_tool_result_file():
    """只删除 results 中的 Web 工具图，不删除 inputs 原始文件。"""
    payload = request.get_json(silent=True) or request.form
    username = (payload.get("username") or "").strip()
    dataset = (payload.get("dataset") or payload.get("batchname") or "").strip()
    filename = (payload.get("filename") or "").strip()

    if not username or not dataset or not filename:
        return jsonify({"success": False, "message": "缺少必要参数"})

    filename = urllib.parse.unquote(filename.split("?")[0])
    if not _is_tool_result_filename(filename) or not filename.lower().endswith(".png"):
        return jsonify({"success": False, "message": "只能删除工具生成的 PNG 图片"})

    try:
        file_path = _tool_result_path(username, dataset, filename)
        if not os.path.isfile(file_path):
            return jsonify({"success": False, "message": f"文件 {filename} 不存在"})
        os.remove(file_path)
        return jsonify({
            "success": True,
            "message": f"工具图片 {_display_tool_filename(filename)} 已删除",
        })
    except ValueError as e:
        logger.warning(f"工具图删除参数非法: {e}")
        return jsonify({"success": False, "message": str(e)})
    except Exception as e:
        logger.exception(f"工具图删除失败: {e}")
        return jsonify({"success": False, "message": f"工具图删除失败: {e}"})

# 删除单个文件（同时删除 inputs 和 results 中的文件）
@app.route('/delete', methods=['POST'])
def delete_file():
    username = request.form.get("username", "").strip()
    batchname = request.form.get("batchname", "").strip()
    filename = request.form.get("filename", "").strip()
    
    logger.info(f"删除文件请求，用户: {username}, 数据集: {batchname}, 文件名: {filename}")
    
    if not username or not batchname or not filename:
        logger.warning("删除文件失败: 缺少必要参数")
        return jsonify({"success": False, "message": "缺少必要参数"})
    
    input_folder = os.path.join(INPUTS_FOLDER, username, batchname)
    if (filename.lower() == '.config' or '/' in filename or '\\' in filename
            or filename in ('.', '..')):
        return jsonify(success=False, message="输入文件名非法"), 400
    filename = _resolve_input_filename_for_delete(input_folder, filename)

    # 删除inputs中的原始文件
    input_file_path = os.path.join(input_folder, filename)
    input_deleted = False
    if os.path.exists(input_file_path) and os.path.isfile(input_file_path):
        try:
            # 删除前落盘；部分删除或中断也不能留下 fitted。
            mark_unfitted(input_folder)
            os.remove(input_file_path)
            input_deleted = True
            logger.info(f"已删除输入文件: {input_file_path}")
        except Exception as e:
            logger.error(f"删除输入文件失败: {e}")
    else:
        logger.warning(f"输入文件不存在: {input_file_path}")
    
    # 删除results中对应的图片文件
    # 查找所有可能的图片文件（可能有多个图片）
    result_files = []
    base_name = os.path.splitext(filename)[0]
    
    # 可能的图片文件名模式（根据iv_fit生成的图片）
    possible_patterns = [
        base_name + ".png",                    # 例如：3-4.png
        base_name + "_fit.png",                # 例如：3-4_fit.png
        base_name + "_Ic_spread.png",          # 例如：3-4_Ic_spread.png
        base_name + "_summary_table.png",      # 总结表
        base_name + "_fit.json",
        base_name + "_Ic_spread.json",
    ]
    
    result_folder = os.path.join(RESULTS_FOLDER, username, batchname)
    if os.path.exists(result_folder):
        for f in os.listdir(result_folder):
            # 提取基础文件名（不含查询参数）
            clean_f = f.split('?')[0]  # 去除查询参数
            
            # 检查是否匹配任何可能的模式
            if clean_f in possible_patterns:
                result_files.append(clean_f)
            # 额外检查：如果文件名以base_name开头，并且是图片文件
            elif clean_f.startswith(base_name) and clean_f.lower().endswith(('.png', '.jpg', '.jpeg')):
                result_files.append(clean_f)
    
    # 删除所有相关的图片文件
    result_deleted_count = 0
    for result_file in result_files:
        result_file_path = os.path.join(result_folder, result_file)
        if os.path.exists(result_file_path) and os.path.isfile(result_file_path):
            try:
                if not input_deleted and result_deleted_count == 0:
                    mark_unfitted(input_folder)
                os.remove(result_file_path)
                result_deleted_count += 1
                logger.info(f"已删除结果文件: {result_file_path}")
            except Exception as e:
                logger.error(f"删除结果文件失败 {result_file}: {e}")
    
    # 返回删除结果
    message = []
    if input_deleted:
        message.append(f"原始文件 {filename} 已删除")
    if result_deleted_count > 0:
        message.append(f"{result_deleted_count} 个结果文件已删除")
    
    if not input_deleted and result_deleted_count == 0:
        logger.warning(f"文件 {filename} 不存在")
        return jsonify({"success": False, "message": f"文件 {filename} 不存在"})
    
    logger.info(f"文件删除成功: {', '.join(message)}")
    return jsonify({"success": True, "message": "，".join(message)})

# 结果文件服务路由：PNG 图片和 ECharts JSON 都从这里返回
@app.route('/static/results/<path:username>/<path:dataset>/<path:filename>')
def serve_result_image(username, dataset, filename):
    """处理结果文件请求，支持编码的路径"""
    try:
        # 解码路径参数
        decoded_username = urllib.parse.unquote(username)
        decoded_dataset = urllib.parse.unquote(dataset)
        decoded_filename = urllib.parse.unquote(filename)
        
        # 安全性检查：防止目录遍历
        if '..' in decoded_username or '..' in decoded_dataset or '..' in decoded_filename:
             logger.warning(f"检测到非法路径请求: {username}/{dataset}/{filename}")
             return jsonify({"error": "Invalid path"}), 400

        logger.info(f"图片请求 - 用户: {decoded_username}, 数据集: {decoded_dataset}, 文件名: {decoded_filename}")
        
        # 构建并规范化文件路径
        base_results_dir = os.path.abspath(RESULTS_FOLDER)
        file_path = os.path.abspath(os.path.join(RESULTS_FOLDER, decoded_username, decoded_dataset, decoded_filename))
        
        # 确保文件路径在RESULTS_FOLDER内
        if not file_path.startswith(base_results_dir):
            logger.warning(f"访问权限拒绝: {file_path}")
            return jsonify({"error": "Access denied"}), 403

        if os.path.exists(file_path):
            # logger.info(f"返回文件: {file_path}") # 减少日志噪音
            # 结果 URL 已带 mtime 版本号，文件内容不变时可以复用缓存。
            response = send_file(file_path)
            response.headers['Cache-Control'] = f'public, max-age={RESULT_FILE_CACHE_MAX_AGE}'
            return response
        else:
            logger.warning(f"图形/JSON文件不存在: {file_path}")
            return jsonify({"error": "File not found"}), 404
    except Exception as e:
        logger.error(f"处理图片请求失败: {str(e)}", exc_info=True)
        return jsonify({"error": str(e)}), 500

@app.before_request
def log_request_info():
    """记录每个请求的信息"""
    logger.info(f"请求: {request.method} {request.path} - IP: {request.remote_addr}")

@app.after_request
def apply_caching_headers(response):
    """
    配置 CDN 以及客户端静态文件强缓存。
    本地 JS 在模板中通过 static_url() 带上文件修改时间版本号，
    因此内容更新后 URL 会变化，可以对每个版本使用 1 年强缓存。
    """
    if request.path.startswith('/static/js/') and request.path.endswith('.js'):
        response.headers['Cache-Control'] = f'public, max-age={STATIC_JS_CACHE_MAX_AGE}, immutable'
    return response

@app.errorhandler(404)
def not_found_error(error):
    logger.warning(f"404错误: {request.path}")
    return jsonify({"success": False, "message": "请求的资源不存在"}), 404

@app.errorhandler(500)
def internal_error(error):
    logger.error(f"500错误: {str(error)}")
    return jsonify({"success": False, "message": "服务器内部错误"}), 500

if __name__ == '__main__':
    logger.info("=" * 60)
    logger.info("Flask IV拟合应用启动")
    logger.info(f"INPUTS_FOLDER: {os.path.abspath(INPUTS_FOLDER)}")
    logger.info(f"RESULTS_FOLDER: {os.path.abspath(RESULTS_FOLDER)}")
    logger.info(f"LOGS_FOLDER: {os.path.abspath(LOGS_FOLDER)}")
    
    if IV_FIT_AVAILABLE:
        logger.info("IV拟合模块已加载")
    else:
        logger.warning("IV拟合模块未加载，执行拟合将返回明确错误")
    
    # 修改端口号为 5176
    port = 5176
    logger.info(f"应用将在端口 {port} 启动")
    logger.info("=" * 60)
    
    # 注意：在生产环境中应设置 debug=False
    app.run(host='0.0.0.0', port=port, debug=False)
