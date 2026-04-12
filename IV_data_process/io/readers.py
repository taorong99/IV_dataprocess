import os
import pandas as pd
import numpy as np
from typing import Tuple

def IV_unit_convert(I_raw: np.ndarray, V_raw: np.ndarray, I_unit: str, V_unit: str) -> Tuple[np.ndarray, np.ndarray]:
    """将原始采集的电压和电流数据转换为国际标准基准单位(安培 A 和 伏特 V).

    通过匹配解析输入单位字符串中的 SI 前缀(如 'm', 'u', 'n', 'p', 'f' 等), 
    将其转换为 1e-3, 1e-6 等对应的乘数, 并与原始数据数组相乘实现统一换算.

    Args:
        I_raw (np.ndarray): 原始读入的电流数据数组.
        V_raw (np.ndarray): 原始读入的电压数据数组.
        I_unit (str): 原始电流数据的单位字符串(例如 'uA', 'mA').
        V_unit (str): 原始电压数据的单位字符串(例如 'mV', 'V').

    Returns:
        Tuple[np.ndarray, np.ndarray]: 包含转换后的电流和电压数据数组的元组: 
            - I_data (np.ndarray): 单位转换为 A 的电流数据.
            - V_data (np.ndarray): 单位转换为 V 的电压数据.
    """
    I_data, V_data = I_raw.copy(), V_raw.copy()
    multipliers = [1e-15, 1e-12, 1e-9, 1e-6, 1e-3, 1e3, 1e6, 1e9, 1e12]
    suffixes = ['f', 'p', 'n', 'u', 'm', 'k', 'M', 'G', 'T']
    
    for multiplier, suffix in zip(multipliers, suffixes):
        if suffix in I_unit[0]:
            I_data = I_raw * multiplier
            break
            
    for multiplier, suffix in zip(multipliers, suffixes):
        if suffix in V_unit[0]:
            V_data = V_raw * multiplier
            break
            
    return I_data, V_data

def get_separator(file_path: str) -> str:
    """自动推断数据文件的列分隔符.

    抓取并读取文本文件的最中间行, 从字符串左右两部分分别向中间扫描非合法数字字符, 
    剔除小数点、符合格式的科学计数法标志和正负号后, 提取两个数值块中间的分隔单元.

    Args:
        file_path (str): 需要解析有效分隔符的源文件路径.

    Returns:
        str: 识别出的字符串分隔符(比如逗号 ',', 分号 ';', 双空格等).
            如果无法提取识别该列分隔则兜底返回制表符 '\\t'.
    """
    with open(file_path, "r") as f:
        lines = f.readlines()
        
    middle_line = lines[len(lines) // 2].replace("\n", "").lstrip()
    
    #从左到右尝试, 记录第一个不是数字的索引left_index
    left_index = -1
    for i in range(len(middle_line)):
        if not middle_line[i].isdigit() and middle_line[i] not in [".", "e", "E", "-", "+"]:
            left_index = i
            break
            
    #从右到左尝试, 记录第一个不是数字的索引right_index
    right_index = -1
    for i in range(len(middle_line) - 1, -1, -1):
        if not middle_line[i].isdigit() and middle_line[i] not in [".", "e", "E", "-", "+"]:
            right_index = i
            break
            
    try:
        if left_index != -1 and right_index != -1:
            sep = middle_line[left_index:right_index+1]
        else:
            return '\t'
    except Exception as e:
        print(e)
        print('Get separator error. filename:', os.path.basename(file_path))
        return '\t'
        
    sep = '  ' if list(filter(None, sep.split(' '))) == [] else sep
    return sep

def read_iv_file(file_path: str, data_type: str, I_unit: str, V_unit: str, data_sep: str = None) -> Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, str]:
    """从指定路径读取 IV/VI 曲线数据, 并执行清洗转换为标准的单位形式.

    核心执行 IO 逻辑流程: 
    1. 根据显式指定的 sep (或通过 get_separator 隐匿解析获取)载入对应的数据流.
    2. 基于 data_type ('IV'|'VI') 对列进行取舍判定.
    3. 利用 float() 验证有效数值首行以截断顶端 Metadata 无关信息部分. 进而
    4. 对数据调用 IV_unit_convert() 实现基准物理单位的转换并保存.

    Args:
        file_path (str): 数据文件绝对或相对路径.
        data_type (str): 数据列排列格式, 可选值为 'IV'(首列为电流行)或 'VI'(首列为电压层).
        I_unit (str): 文件的源输入电流单位.
        V_unit (str): 文件的源输入电压单位.
        data_sep (str, optional): 数据解析用的显式分隔符, 未提供则通过`get_separator()`获取. Defaults to None.

    Raises:
        ValueError: 输入了未受支持格式外的 data_type.

    Returns:
        Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, str]: 包含五个返回值组成的记录: 
            - I_data (np.ndarray): 转换单位后的电流数组.
            - V_data (np.ndarray): 转换单位后的电压数组.
            - I_raw (np.ndarray): 源文件中原始未转换数值的电流数组.
            - V_raw (np.ndarray): 源文件中原始未转换数值的电压数组.
            - data_sep (str): 成功使用的对应实际利用的数据列分隔符.
    """
    if data_sep is None:
        data_sep = get_separator(file_path)
        
    dataset = pd.read_csv(file_path, sep=data_sep, header=None, engine='python')
    
    if data_type == 'IV':
        V = dataset.iloc[:, 1].values
        I = dataset.iloc[:, 0].values
    elif data_type == 'VI':
        I = dataset.iloc[:, 1].values
        V = dataset.iloc[:, 0].values
    else:
        raise ValueError(f"Unknown data_type: {data_type}. Allowed: 'IV', 'VI'")

    # 将前面几行不是数字的数据去掉
    start_row = 0
    for i in range(len(I)):
        try:
            float(I[i])
            float(V[i])
            start_row = i
            break
        except:
            continue
    
    # 将string类型的数据转换为float类型
    I_raw = np.array([float(i) for i in I[start_row:]])
    V_raw = np.array([float(v) for v in V[start_row:]])
    
    I_data, V_data = IV_unit_convert(I_raw, V_raw, I_unit, V_unit)
    
    return I_data, V_data, I_raw, V_raw, data_sep
