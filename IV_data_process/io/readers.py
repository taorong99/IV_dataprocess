import os
import pandas as pd
import numpy as np
from typing import Tuple

def IV_unit_convert(I_raw: np.ndarray, V_raw: np.ndarray, I_unit: str, V_unit: str) -> Tuple[np.ndarray, np.ndarray]:
    """
    将原始数据转换为指定量级单位（如 uA -> A）。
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
    """
    从文件中读取中间一行数据, 并根据这行数据自动判断分隔符.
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
    """
    读取文件并返回单位转换后的 (I_data, V_data, I_raw, V_raw, data_sep)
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
