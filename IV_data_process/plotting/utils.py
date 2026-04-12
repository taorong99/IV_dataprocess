# -*- coding: utf-8 -*-
import numpy as np

def number_suffix(num: float) -> tuple[str, float]:
    '''
    计算一个数的量级. 
    返回一个数值的单位后缀和乘数. 例如: 1.23e-6 -> ('u', 1e-6)
    '''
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
