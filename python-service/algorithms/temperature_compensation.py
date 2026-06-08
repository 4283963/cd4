"""
温度补偿模块
根据环境温度自动修正称重结果，消除温度对称重传感器的影响

原理：
  应变片传感器受温度影响主要来自两方面：
  1. 弹性模量温度系数 - 温度变化导致弹簧片刚度变化
  2. 零点温度漂移 - 温度变化导致输出零点偏移

补偿模型（多项式）：
  correction_factor = c0 + c1*(T - T0) + c2*(T - T0)^2 + ... + cn*(T - T0)^n

  修正后重量 = 测量重量 / correction_factor

其中：
  T0: 参考温度（通常为25°C）
  T: 当前环境温度
  c0...cn: 温度补偿系数（c0通常为1.0）
"""

import gc
import numpy as np
from config import ALGORITHM_CONFIG

DEFAULT_REFERENCE_TEMP = 25.0
DEFAULT_TEMP_DEGREE = 2


def calculate_correction_factor(temperature_c, coefficients, reference_temp=None):
    """
    根据温度计算修正系数

    Args:
        temperature_c: 当前温度（摄氏度）
        coefficients: 多项式系数列表 [c0, c1, c2, ...]
        reference_temp: 参考温度（摄氏度）

    Returns:
        温度修正系数 (weight_corrected = weight_measured / factor)
    """
    if reference_temp is None:
        reference_temp = DEFAULT_REFERENCE_TEMP

    delta_t = temperature_c - reference_temp
    coeffs = np.asarray(coefficients, dtype=np.float64)

    factor = 0.0
    for i, c in enumerate(coeffs):
        factor += c * (delta_t ** i)

    return float(factor)


def apply_temperature_correction(weight_series, temperature_c, coefficients, reference_temp=None):
    """
    对重量序列应用温度补偿

    Args:
        weight_series: 重量序列（列表或numpy数组）
        temperature_c: 当前环境温度
        coefficients: 温度补偿系数
        reference_temp: 参考温度

    Returns:
        温度补偿后的重量序列
    """
    factor = calculate_correction_factor(temperature_c, coefficients, reference_temp)

    if abs(factor) < 1e-10:
        return np.array(weight_series, dtype=np.float64).copy()

    weights = np.asarray(weight_series, dtype=np.float64)
    corrected = weights / factor

    del weights
    gc.collect()

    return corrected


def fit_temperature_coefficients(temperatures, correction_factors, degree=None, reference_temp=None):
    """
    拟合温度补偿系数

    Args:
        temperatures: 温度点列表 [T1, T2, ...]
        correction_factors: 对应温度下的修正因子 [f1, f2, ...]
        degree: 多项式阶数
        reference_temp: 参考温度

    Returns:
        拟合结果字典
    """
    if degree is None:
        degree = DEFAULT_TEMP_DEGREE
    if reference_temp is None:
        reference_temp = DEFAULT_REFERENCE_TEMP

    temps = np.asarray(temperatures, dtype=np.float64)
    factors = np.asarray(correction_factors, dtype=np.float64)

    if len(temps) != len(factors) or len(temps) <= degree:
        raise ValueError("校准点数量必须大于多项式阶数")

    delta_ts = temps - reference_temp

    A = np.vander(delta_ts, degree + 1, increasing=True)
    coefficients, residuals, rank, s = np.linalg.lstsq(A, factors, rcond=None)

    fitted = A @ coefficients
    residuals_arr = factors - fitted
    rmse = float(np.sqrt(np.mean(residuals_arr ** 2)))

    del A, fitted, residuals_arr, temps, factors, delta_ts
    gc.collect()

    return {
        "coefficients": coefficients.tolist(),
        "degree": degree,
        "reference_temp": reference_temp,
        "rmse": rmse,
    }


def compute_correction_factors_from_weights(reference_weight, measured_weights, temperatures):
    """
    根据已知参考重量和不同温度下的测量重量，计算各温度点的修正系数

    correction_factor = measured_weight / reference_weight
    （温度变化导致测量值变化，修正系数用于还原真实重量）

    Args:
        reference_weight: 参考重量（25°C下的真实重量）
        measured_weights: 各温度下的测量重量列表
        temperatures: 对应温度列表

    Returns:
        修正系数列表
    """
    if reference_weight == 0:
        raise ValueError("参考重量不能为0")

    factors = []
    for mw in measured_weights:
        factor = mw / reference_weight
        factors.append(factor)

    return factors


def calibrate_temperature_from_weights(reference_weight, measurements, degree=None, reference_temp=None):
    """
    从重量测量数据进行温度校准

    Args:
        reference_weight: 参考重量（真实值）
        measurements: 测量点列表 [{temperature_c, measured_weight_g}, ...]
        degree: 多项式阶数
        reference_temp: 参考温度

    Returns:
        校准结果
    """
    if degree is None:
        degree = DEFAULT_TEMP_DEGREE
    if reference_temp is None:
        reference_temp = DEFAULT_REFERENCE_TEMP

    temperatures = [m["temperature_c"] for m in measurements]
    measured_weights = [m["measured_weight_g"] for m in measurements]

    factors = compute_correction_factors_from_weights(reference_weight, measured_weights, temperatures)

    fit_result = fit_temperature_coefficients(temperatures, factors, degree, reference_temp)

    cal_points = []
    for i, m in enumerate(measurements):
        cal_points.append({
            "temperature_c": m["temperature_c"],
            "correction_factor": factors[i],
            "measured_weight_g": m["measured_weight_g"],
            "reference_weight_g": reference_weight,
        })

    return {
        "coefficients": fit_result["coefficients"],
        "degree": degree,
        "reference_temp": reference_temp,
        "rmse": fit_result["rmse"],
        "calibration_points": cal_points,
    }


def estimate_temperature_effect(temperature_c, reference_weight, coefficients, reference_temp=None):
    """
    估算在特定温度下的重量误差

    Args:
        temperature_c: 目标温度
        reference_weight: 参考重量
        coefficients: 温度补偿系数
        reference_temp: 参考温度

    Returns:
        { estimated_weight, error_g, error_percent }
    """
    factor = calculate_correction_factor(temperature_c, coefficients, reference_temp)
    estimated_weight = reference_weight * factor
    error_g = estimated_weight - reference_weight
    error_percent = (error_g / reference_weight * 100) if reference_weight != 0 else 0

    return {
        "estimated_weight": estimated_weight,
        "error_g": error_g,
        "error_percent": error_percent,
    }


def validate_temperature_range(temperature_c, calibration_points, margin=5.0):
    """
    验证温度是否在校准范围内

    Args:
        temperature_c: 待验证温度
        calibration_points: 校准点列表（含temperature_c字段）
        margin: 允许超出的范围（摄氏度）

    Returns:
        (is_valid, min_temp, max_temp)
    """
    if not calibration_points:
        return True, None, None

    temps = [p["temperature_c"] for p in calibration_points]
    min_temp = min(temps) - margin
    max_temp = max(temps) + margin

    is_valid = min_temp <= temperature_c <= max_temp
    return is_valid, min_temp, max_temp
