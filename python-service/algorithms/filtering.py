"""
信号滤波模块
提供多种数字滤波算法，处理应变片传感器的原始电压信号

内存优化说明：
- 所有滤波函数使用纯 numpy 实现，避免 scipy.signal 内部缓存
- 显式释放中间数组，减少内存碎片
- 输入输出均返回新数组，不修改原数组
"""

import gc
import numpy as np
from config import ALGORITHM_CONFIG


def _pure_numpy_medfilt(signal_data, kernel_size=3):
    """
    纯 numpy 实现的中值滤波
    避免 scipy.signal.medfilt 的内部缓存问题
    """
    n = len(signal_data)
    if n < kernel_size:
        return signal_data.copy()

    half = kernel_size // 2
    result = np.empty(n, dtype=np.float64)

    for i in range(n):
        start = max(0, i - half)
        end = min(n, i + half + 1)
        result[i] = np.median(signal_data[start:end])

    return result


def _pure_numpy_savgol(data, window_size=11, polyorder=3):
    """
    纯 numpy 实现的 Savitzky-Golay 滤波
    避免 scipy.signal.savgol_filter 的内部缓存
    """
    n = len(data)
    if n < window_size:
        return data.copy()
    if window_size % 2 == 0:
        window_size += 1
    if n < polyorder + 1:
        return data.copy()

    half = window_size // 2
    result = np.empty(n, dtype=np.float64)

    x = np.arange(window_size) - half
    A = np.vander(x, polyorder + 1, increasing=True)
    coeff_matrix = np.linalg.pinv(A)
    smooth_kernel = coeff_matrix[0, :]

    for i in range(n):
        start = max(0, i - half)
        end = min(n, i + half + 1)
        window_len = end - start
        if window_len < window_size:
            local_x = np.arange(window_len) - (i - start)
            local_A = np.vander(local_x, polyorder + 1, increasing=True)
            local_coeff = np.linalg.lstsq(local_A, data[start:end], rcond=None)[0]
            result[i] = local_coeff[0]
        else:
            result[i] = np.dot(smooth_kernel, data[start:end])

    del A, coeff_matrix, smooth_kernel
    return result


def moving_average_filter(data, window_size=None):
    """
    移动平均滤波 - 平滑高频噪声
    """
    if window_size is None:
        window_size = ALGORITHM_CONFIG["filter_window_size"]
    if window_size <= 1 or len(data) < window_size:
        return np.array(data, dtype=np.float64)

    data_arr = np.asarray(data, dtype=np.float64)
    kernel = np.ones(window_size, dtype=np.float64) / window_size
    result = np.convolve(data_arr, kernel, mode="same")

    del data_arr, kernel
    return result


def median_filter(data, kernel_size=3):
    """
    中值滤波 - 去除脉冲噪声
    使用纯 numpy 实现，避免 scipy 内部缓存
    """
    data_arr = np.asarray(data, dtype=np.float64)
    if len(data_arr) < kernel_size:
        return data_arr.copy()

    result = _pure_numpy_medfilt(data_arr, kernel_size)

    del data_arr
    return result


def savitzky_golay_filter(data, window_size=11, polyorder=3):
    """
    萨维茨基-戈莱滤波 - 保留峰谷的平滑滤波
    使用纯 numpy 实现
    """
    data_arr = np.asarray(data, dtype=np.float64)
    result = _pure_numpy_savgol(data_arr, window_size, polyorder)

    del data_arr
    gc.collect()
    return result


def kalman_filter_1d(data, process_noise=1e-3, measurement_noise=0.1):
    """
    一维卡尔曼滤波 - 处理传感器漂移
    迭代式实现，内存占用 O(n)
    """
    data_arr = np.asarray(data, dtype=np.float64)
    n = len(data_arr)
    if n == 0:
        return np.array([], dtype=np.float64)

    x_hat = np.empty(n, dtype=np.float64)
    p = np.empty(n, dtype=np.float64)
    x_hat[0] = data_arr[0]
    p[0] = 1.0

    for k in range(1, n):
        x_hat_minus = x_hat[k - 1]
        p_minus = p[k - 1] + process_noise
        k_gain = p_minus / (p_minus + measurement_noise)
        x_hat[k] = x_hat_minus + k_gain * (data_arr[k] - x_hat_minus)
        p[k] = (1 - k_gain) * p_minus

    del data_arr, p
    return x_hat


def multi_stage_filter(raw_data):
    """
    多级滤波流水线
    中值滤波 -> 卡尔曼滤波 -> 移动平均

    内存优化：每一步后都显式释放前一步的数组
    """
    data = np.array(raw_data, dtype=np.float64)
    if len(data) == 0:
        return data

    step1 = _pure_numpy_medfilt(data, kernel_size=3)
    del data

    step2 = kalman_filter_1d(step1, process_noise=1e-4, measurement_noise=0.05)
    del step1

    result = moving_average_filter(step2)
    del step2

    gc.collect()
    return result


def remove_baseline_drift(data, settling_samples=20):
    """
    去除基线漂移
    取前N个稳定样本的平均值作为基线
    """
    data_arr = np.asarray(data, dtype=np.float64)
    if len(data_arr) <= settling_samples:
        return data_arr.copy(), 0.0

    baseline = float(np.mean(data_arr[:settling_samples]))
    result = data_arr - baseline

    del data_arr
    return result, baseline


def detect_weight_change(weight_series, min_delta=None):
    """
    检测重量变化量
    返回重量变化的最终差值
    """
    if min_delta is None:
        min_delta = ALGORITHM_CONFIG["min_weight_delta_g"]

    if len(weight_series) < 2:
        return 0.0, False

    filtered = multi_stage_filter(weight_series)

    if len(filtered) >= 10:
        stable_start = float(np.mean(filtered[:10]))
        stable_end = float(np.mean(filtered[-10:]))
    else:
        stable_start = float(filtered[0])
        stable_end = float(filtered[-1])

    delta = stable_end - stable_start
    significant = abs(delta) >= min_delta

    del filtered
    gc.collect()

    return delta, significant


def find_stable_region(data, window_size=20, threshold=0.5):
    """
    寻找稳定区域
    返回稳定区的起始和结束索引
    """
    data_arr = np.asarray(data, dtype=np.float64)
    n = len(data_arr)
    if n < window_size:
        return 0, n

    stds = np.array([
        float(np.std(data_arr[i:i + window_size]))
        for i in range(n - window_size + 1)
    ])

    stable_mask = stds < threshold
    if not np.any(stable_mask):
        del data_arr, stds
        return 0, n

    best_start = int(np.argmax(stable_mask))

    del data_arr, stds, stable_mask
    return best_start, best_start + window_size
