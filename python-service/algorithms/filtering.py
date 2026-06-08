"""
信号滤波模块
提供多种数字滤波算法，处理应变片传感器的原始电压信号
"""

import numpy as np
from scipy import signal
from config import ALGORITHM_CONFIG


def moving_average_filter(data, window_size=None):
    """
    移动平均滤波 - 平滑高频噪声
    """
    if window_size is None:
        window_size = ALGORITHM_CONFIG["filter_window_size"]
    if window_size <= 1 or len(data) < window_size:
        return np.array(data, dtype=np.float64)
    kernel = np.ones(window_size) / window_size
    return np.convolve(data, kernel, mode="same")


def median_filter(data, kernel_size=3):
    """
    中值滤波 - 去除脉冲噪声
    """
    if len(data) < kernel_size:
        return np.array(data, dtype=np.float64)
    return signal.medfilt(data, kernel_size=kernel_size)


def savitzky_golay_filter(data, window_size=11, polyorder=3):
    """
    萨维茨基-戈莱滤波 - 保留峰谷的平滑滤波
    """
    if len(data) < window_size:
        return np.array(data, dtype=np.float64)
    if window_size % 2 == 0:
        window_size += 1
    if len(data) < polyorder + 1:
        return np.array(data, dtype=np.float64)
    return signal.savgol_filter(data, window_length=window_size, polyorder=polyorder)


def kalman_filter_1d(data, process_noise=1e-3, measurement_noise=0.1):
    """
    一维卡尔曼滤波 - 处理传感器漂移
    """
    n = len(data)
    if n == 0:
        return np.array([], dtype=np.float64)

    x_hat = np.zeros(n)
    p = np.zeros(n)
    x_hat[0] = data[0]
    p[0] = 1.0

    for k in range(1, n):
        x_hat_minus = x_hat[k - 1]
        p_minus = p[k - 1] + process_noise
        k_gain = p_minus / (p_minus + measurement_noise)
        x_hat[k] = x_hat_minus + k_gain * (data[k] - x_hat_minus)
        p[k] = (1 - k_gain) * p_minus

    return x_hat


def multi_stage_filter(raw_data):
    """
    多级滤波流水线
    中值滤波 -> 卡尔曼滤波 -> 移动平均
    """
    data = np.array(raw_data, dtype=np.float64)
    if len(data) == 0:
        return data

    data = median_filter(data, kernel_size=3)
    data = kalman_filter_1d(data, process_noise=1e-4, measurement_noise=0.05)
    data = moving_average_filter(data)

    return data


def remove_baseline_drift(data, settling_samples=20):
    """
    去除基线漂移
    取前N个稳定样本的平均值作为基线
    """
    if len(data) <= settling_samples:
        return data, 0.0

    baseline = np.mean(data[:settling_samples])
    return data - baseline, baseline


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
    stable_start = np.mean(filtered[:10]) if len(filtered) >= 10 else filtered[0]
    stable_end = np.mean(filtered[-10:]) if len(filtered) >= 10 else filtered[-1]

    delta = stable_end - stable_start
    significant = abs(delta) >= min_delta

    return delta, significant


def find_stable_region(data, window_size=20, threshold=0.5):
    """
    寻找稳定区域
    返回稳定区的起始和结束索引
    """
    n = len(data)
    if n < window_size:
        return 0, n

    stds = np.array([
        np.std(data[i:i + window_size])
        for i in range(n - window_size + 1)
    ])

    stable_mask = stds < threshold
    if not np.any(stable_mask):
        return 0, n

    best_start = np.argmax(stable_mask)
    return best_start, best_start + window_size
