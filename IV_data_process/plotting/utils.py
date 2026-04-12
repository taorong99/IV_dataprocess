# -*- coding: utf-8 -*-

def number_suffix(num: float) -> tuple[str, float]:
    """计算一个数值的量级单位后缀和缩放乘数.

    根据输入的浮点数绝对值, 匹配相应的量纲后缀（如 'm', 'u', 'n', 'k', 'M' 等）和用于归一化的缩放乘数.
    此方法主要用于图表坐标轴标签的自适应数值缩放显示.

    Args:
        num (float): 需要判断量级的数值.

    Returns:
        tuple[str, float]: 包含两个元素的元组:
            - suffix (str): 对应的单位前缀, 例如 'u' 代表微.
            - multiplier (float): 用于将原数值转为该量级域值的缩放乘数. 例如 1e-6.
    """
    num_abs = abs(num)
    if num_abs > 1 or num_abs==0:
        for (multiplier,suffix) in zip([1, 1e3, 1e6, 1e9, 1e12], ['', 'k', 'M', 'G', 'T']):
            if num_abs < 1000:
                return (suffix, multiplier)
            num_abs /= 1000
    else:
        for (multiplier,suffix) in zip([1, 1e-3, 1e-6, 1e-9, 1e-12, 1e-15], ['', 'm', 'u', 'n', 'p', 'f']):
            if num_abs >= 1:
                return (suffix, multiplier)
            num_abs *= 1000
    return ('', 1.0)
