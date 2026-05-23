from __future__ import annotations

from dataclasses import dataclass
from enum import Enum, auto


class ResultStatus(Enum):
    """表示一个分析步骤或结果对象的统一生命周期状态。"""

    NOT_RUN = auto()  # 还没有运行该步骤
    OK = auto()  # 该步骤已成功完成
    NOT_APPLICABLE = auto()  # 当前场景下不适用，例如曲线类型不匹配
    INSUFFICIENT_DATA = auto()  # 数据不足，无法可靠计算
    ERROR = auto()  # 运行过程中出现错误
    SKIPPED = auto()  # 该步骤被流程主动跳过


class IssueCode(Enum):
    """为非 OK 或者非 NOT_RUN 状态提供可供程序判断的问题原因编码。"""

    NONE = auto()  # 没有额外问题
    CURVE_TYPE_MISMATCH = auto()  # 曲线类型与当前分析不匹配
    EMPTY_SEGMENT = auto()  # 分段结果为空
    FIT_FAILED = auto()  # 拟合过程失败
    INTERPOLATION_FAILED = auto()  # 插值过程失败
    NO_HYSTERESIS_REGION = auto()  # 未找到有效回滞区间
    NO_VALID_POINTS = auto()  # 未找到可用数据点
    UNKNOWN = auto()  # 未归类的未知问题


@dataclass
class ResultIssue:
    """描述一次分析问题的结构化对象。

    `code` 便于程序分支判断，`message` 便于直接阅读，
    `detail` 用于补充调试信息或异常细节。
    """

    code: IssueCode
    message: str
    detail: str | None = None
