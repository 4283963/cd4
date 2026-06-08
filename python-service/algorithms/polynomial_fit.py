"""
多项式拟合模块
使用多阶矩阵拟合建立电压-重量映射关系

内存优化说明：
- 使用 numpy.linalg.lstsq 替代 scipy.linalg.lstsq 避免 SciPy 内部缓存
- 显式 del 中间大数组，配合 gc.collect 及时释放
- 复用范德蒙德矩阵避免重复构建
"""

import gc
import numpy as np
from config import ALGORITHM_CONFIG


def voltage_to_weight_poly(voltage, coefficients):
    """
    根据多项式系数将电压转换为重量
    weight = c0 + c1*V + c2*V^2 + ... + cn*V^n
    """
    v = np.asarray(voltage, dtype=np.float64)
    result = np.polyval(coefficients[::-1], v)
    return result


def weight_to_voltage_poly(weight, inv_coefficients):
    """
    根据逆多项式系数将重量转换为电压
    """
    w = np.asarray(weight, dtype=np.float64)
    result = np.polyval(inv_coefficients[::-1], w)
    return result


def _safe_lstsq(A, b):
    """
    安全的最小二乘求解
    使用纯 numpy 实现，避免 scipy 内部缓存导致的内存泄漏
    """
    try:
        coefficients, residuals, rank, s = np.linalg.lstsq(A, b, rcond=None)
    except Exception:
        AtA = A.T @ A
        Atb = A.T @ b
        coefficients = np.linalg.solve(AtA, Atb)
        residuals = None
        rank = A.shape[1]
        s = None
    return coefficients, residuals, rank, s


def fit_polynomial_matrix(voltages, weights, degree=None):
    """
    多阶矩阵拟合 - 建立电压到重量的映射
    使用最小二乘法求解多项式系数

    内存优化：显式释放中间大数组
    """
    if degree is None:
        degree = ALGORITHM_CONFIG["polyfit_degree"]

    v = np.asarray(voltages, dtype=np.float64)
    w = np.asarray(weights, dtype=np.float64)

    if len(v) != len(w) or len(v) <= degree:
        raise ValueError("样本数量必须大于多项式阶数")

    A = np.vander(v, degree + 1, increasing=True)

    coefficients, residuals_lstsq, rank, s = _safe_lstsq(A, w)

    fitted = A @ coefficients
    residuals_arr = w - fitted
    rmse = float(np.sqrt(np.mean(residuals_arr ** 2)))

    w_mean = float(np.mean(w))
    ss_tot = float(np.sum((w - w_mean) ** 2))
    ss_res = float(np.sum(residuals_arr ** 2))
    r_squared = 1.0 - (ss_res / ss_tot) if ss_tot > 0 else 1.0

    del A, fitted, residuals_arr, v, w
    gc.collect()

    return {
        "coefficients": coefficients,
        "degree": degree,
        "rmse": rmse,
        "r_squared": r_squared,
    }


def fit_inverse_polynomial(weights, voltages, degree=None):
    """
    逆拟合 - 建立重量到电压的映射
    用于预测已知组合的预期电压
    """
    return fit_polynomial_matrix(weights, voltages, degree)


def build_vandermonde_matrix(values, degree):
    """
    构建范德蒙德矩阵
    """
    result = np.vander(values, degree + 1, increasing=True)
    return result


def calibrate_sensor(calibration_data, degree=None):
    """
    传感器校准
    calibration_data: 列表，元素为 (voltage, weight) 元组
    返回校准结果和拟合参数
    """
    if degree is None:
        degree = ALGORITHM_CONFIG["polyfit_degree"]

    voltages = np.array([d[0] for d in calibration_data], dtype=np.float64)
    weights = np.array([d[1] for d in calibration_data], dtype=np.float64)

    forward = fit_polynomial_matrix(voltages, weights, degree)
    inverse = fit_polynomial_matrix(weights, voltages, degree)

    del voltages, weights
    gc.collect()

    return {
        "forward": forward,
        "inverse": inverse,
        "calibration_points": len(calibration_data),
        "degree": degree,
    }


def evaluate_fit(voltages, weights, coefficients):
    """
    评估拟合优度
    """
    v = np.asarray(voltages, dtype=np.float64)
    w = np.asarray(weights, dtype=np.float64)

    A = np.vander(v, len(coefficients), increasing=True)
    predicted = A @ coefficients

    residuals = w - predicted
    rmse = float(np.sqrt(np.mean(residuals ** 2)))
    mae = float(np.mean(np.abs(residuals)))
    max_error = float(np.max(np.abs(residuals)))

    del A, predicted, residuals, v, w
    gc.collect()

    return {
        "rmse": rmse,
        "mae": mae,
        "max_error": max_error,
    }
