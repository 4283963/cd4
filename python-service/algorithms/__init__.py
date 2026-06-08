"""
算法模块包
"""
from .filtering import (
    multi_stage_filter,
    moving_average_filter,
    median_filter,
    kalman_filter_1d,
    savitzky_golay_filter,
    remove_baseline_drift,
    detect_weight_change,
    find_stable_region,
)
from .polynomial_fit import (
    calibrate_sensor,
    fit_polynomial_matrix,
    voltage_to_weight_poly,
    weight_to_voltage_poly,
    evaluate_fit,
    build_vandermonde_matrix,
)
from .combination_solver import (
    solve_weight_change,
    calculate_weight_combinations,
    detect_multi_item_pickup,
    resolve_ambiguity,
)
from .temperature_compensation import (
    calculate_correction_factor,
    apply_temperature_correction,
    fit_temperature_coefficients,
    calibrate_temperature_from_weights,
    compute_correction_factors_from_weights,
    estimate_temperature_effect,
    validate_temperature_range,
)

__all__ = [
    "multi_stage_filter",
    "moving_average_filter",
    "median_filter",
    "kalman_filter_1d",
    "savitzky_golay_filter",
    "remove_baseline_drift",
    "detect_weight_change",
    "find_stable_region",
    "calibrate_sensor",
    "fit_polynomial_matrix",
    "voltage_to_weight_poly",
    "weight_to_voltage_poly",
    "evaluate_fit",
    "build_vandermonde_matrix",
    "solve_weight_change",
    "calculate_weight_combinations",
    "detect_multi_item_pickup",
    "resolve_ambiguity",
    "calculate_correction_factor",
    "apply_temperature_correction",
    "fit_temperature_coefficients",
    "calibrate_temperature_from_weights",
    "compute_correction_factors_from_weights",
    "estimate_temperature_effect",
    "validate_temperature_range",
]
