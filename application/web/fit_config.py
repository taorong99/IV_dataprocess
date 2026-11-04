"""数据集分析设置：统一默认值、校验和原子持久化。"""
import json
import math
import os
import tempfile
import hashlib
from pathlib import Path


DEFAULT_SETTINGS = {"v_sg": 0.002, "rsg_method": "static"}


def validate_settings(settings):
    if not isinstance(settings, dict):
        raise ValueError("settings 必须是参数对象")
    unknown = set(settings) - DEFAULT_SETTINGS.keys()
    if unknown:
        raise ValueError(f"不支持的分析参数: {', '.join(sorted(unknown))}")
    result = {**DEFAULT_SETTINGS, **settings}
    voltage = result["v_sg"]
    if isinstance(voltage, bool) or not isinstance(voltage, (int, float)):
        raise ValueError("Vsg 必须是有限正数（单位 V）")
    try:
        voltage = float(voltage)
    except (ValueError, OverflowError):
        raise ValueError("Vsg 必须是有限正数（单位 V）") from None
    if not math.isfinite(voltage) or voltage <= 0:
        raise ValueError("Vsg 必须是有限正数（单位 V）")
    if result["rsg_method"] not in ("static", "differential"):
        raise ValueError("Rsg 计算方式必须为 static 或 differential")
    result["v_sg"] = voltage
    return result


def dataset_path(root, username, dataset):
    for value in (username, dataset):
        if (not isinstance(value, str) or not value.strip() or value in (".", "..")
                or value.endswith((".", " "))
                or any(c in '<>:"/\\|?*' or not c.isprintable() for c in value)):
            raise ValueError("用户名或数据集名称非法")
    root = Path(root).resolve()
    path = (root / username / dataset).resolve()
    if not path.is_relative_to(root):
        raise ValueError("数据集目录路径非法")
    return path


def _config_path(folder):
    folder = Path(folder).resolve()
    path = folder / ".config" / "fit_config.json"
    if not path.resolve().is_relative_to(folder):
        raise ValueError("配置文件路径非法")
    return path


def load_config(folder):
    path = _config_path(folder)
    if not path.exists():
        return {"schema_version": 1, "fit_state": "unfitted", "settings_pending": False,
                "settings": dict(DEFAULT_SETTINGS)}
    with path.open(encoding="utf-8") as stream:
        config = json.load(stream)
    if not isinstance(config, dict) or config.get("schema_version", 1) != 1:
        raise ValueError("不支持的分析设置文件版本")
    state = config.get("fit_state", "unfitted")
    if state not in ("unfitted", "fitted"):
        raise ValueError("分析设置文件中的拟合状态非法")
    # 旧配置无法区分数据变化与设置变化，缺失时不推断“设置已修改”。
    pending = config.get("settings_pending", False)
    if not isinstance(pending, bool):
        raise ValueError("分析设置文件中的 settings_pending 必须为布尔值")
    return {"schema_version": 1, "fit_state": state,
            "settings_pending": pending if state == "unfitted" else False,
            "settings": validate_settings(config.get("settings", {}))}


def config_exists(folder):
    """仅供接口区分旧数据集的默认设置，不写入持久配置。"""
    return _config_path(folder).is_file()


def save_config(folder, settings, fit_state="unfitted", settings_pending=None):
    if fit_state not in ("unfitted", "fitted"):
        raise ValueError("拟合状态非法")
    settings = validate_settings(settings)
    if settings_pending is None:
        previous = load_config(folder)
        settings_pending = previous["settings_pending"] or settings != previous["settings"]
    if not isinstance(settings_pending, bool):
        raise ValueError("settings_pending 必须为布尔值")
    config = {"schema_version": 1, "fit_state": fit_state,
              "settings_pending": settings_pending if fit_state == "unfitted" else False,
              "settings": settings}
    path = _config_path(folder)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp_path = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent,
                                         suffix=".tmp", delete=False) as stream:
            temp_path = stream.name
            json.dump(config, stream, ensure_ascii=False, indent=2, allow_nan=False)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp_path, path)
    finally:
        if temp_path and os.path.exists(temp_path):
            os.unlink(temp_path)
    return config


def mark_unfitted(folder):
    """输入/结果发生变化，只标记本轮不完整，保留设置本身的待拟合标记。"""
    previous = load_config(folder)
    return save_config(folder, previous["settings"], settings_pending=previous["settings_pending"])


def build_pipeline_config(settings):
    from IV_data_process.core import PipelineConfig
    # Web 文件的列顺序和单位与核心默认值不同，必须明确保留。
    return PipelineConfig(data_type="VI", i_unit="mA", v_unit="V",
                          **validate_settings(settings))


def acquire_dataset_lock(folder):
    """跨线程/进程非阻塞锁；放在临时目录，数据集可在持锁时删除或改名。"""
    key = hashlib.sha256(os.path.normcase(str(Path(folder).resolve())).encode()).hexdigest()
    lock_dir = Path(tempfile.gettempdir()) / "iv-web-fit-locks"
    lock_dir.mkdir(exist_ok=True)
    stream = (lock_dir / key).open("a+b")
    try:
        if os.name == "nt":
            import msvcrt
            if stream.tell() == 0:
                stream.write(b"\0")
                stream.flush()
            stream.seek(0)
            msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        stream.close()
        return None
    return stream
