"""
多项式拟合模块
使用多阶矩阵拟合建立电压-重量映射关系
"""

import numpy as np
from scipy import linalg
from config import ALGORITHM_CONFIG


def voltage_to_weight_poly(voltage, coefficients):
    """
    根据多项式系数将电压转换为重量
    weight = c0 + c1*V + c2*V^2 + ... + cn*V^n
    """
    v = np.asarray(voltage, dtype=np.float64)
    return np.polyval(coefficients[::-1], v)


def weight_to_voltage_poly(weight, inv_coefficients):
    """
    根据逆多项式系数将重量转换为电压
    """
    w = np.asarray(weight, dtype=np.float64)
    return np.polyval(inv_coefficients[::-1], w)


def fit_polynomial_matrix(voltages, weights, degree=None):
    """
    多阶矩阵拟合 - 建立电压到重量的映射
    使用最小二乘法求解多项式系数
    """
    if degree is None:
        degree = ALGORITHM_CONFIG["polyfit_degree"]

    v = np.asarray(voltages, dtype=np.float64)
    w = np.asarray(weights, dtype=np.float64)

    if len(v) != len(w) or len(v) <= degree:
        raise ValueError("样本数量必须大于多项式阶数")

    A = np.vander(v, degree + 1, increasing=True)
    coefficients, residuals, rank, s = linalg.lstsq(A, w)

    fitted = np.dot(A, coefficients)
    residuals = w - fitted
    rmse = np.sqrt(np.mean(residuals ** 2))
    r_squared = 1 - (np.sum(residuals ** 2) / np.sum((w - np.mean(w)) ** 2))

    return {
        "coefficients": coefficients,
        "degree": degree,
        "rmse": rmse,
        "r_squared": r_squared,
        "residuals": residuals,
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
    return np.vander(values, degree + 1, increasing=True)


def calibrate_sensor(calibration_data, degree=None):
    """
    传感器校准
    calibration_data: 列表，元素为 (voltage, weight) 元组
    返回校准结果和拟合参数
    """
    if degree is None:
        degree = ALGORITHM_CONFIG["polyfit_degree"]

    voltages = [d[0] for d in calibration_data]
    weights = [d[1] for d in calibration_data]

    forward = fit_polynomial_matrix(voltages, weights, degree)
    inverse = fit_inverse_polynomial(weights, voltages, degree)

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
    predicted = np.dot(A, coefficients)

    residuals = w - predicted
    rmse = np.sqrt(np.mean(residuals ** 2))
    mae = np.mean(np.abs(residuals))
    max_error = np.max(np.abs(residuals))

    return {
        "rmse": rmse,
        "mae": mae,
        "max_error": max_error,
        "residuals": residuals,
    }
