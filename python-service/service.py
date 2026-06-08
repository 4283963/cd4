"""
称重校准服务核心业务逻辑层
协调算法模块和数据库模块，提供高层业务接口

内存优化说明：
- 复用滤波结果，避免重复计算
- 及时释放大对象
- 数据库操作后立即关闭连接
"""

import gc
import time
import json
import numpy as np
from algorithms import (
    multi_stage_filter,
    detect_weight_change,
    voltage_to_weight_poly,
    calibrate_sensor,
    solve_weight_change,
    detect_multi_item_pickup,
    resolve_ambiguity,
    calculate_correction_factor,
    apply_temperature_correction,
    calibrate_temperature_from_weights,
    estimate_temperature_effect,
)
import database
from config import ALGORITHM_CONFIG


def voltage_series_to_weights(voltage_series, coefficients):
    """
    将电压序列转换为重量序列
    """
    voltages = np.array(voltage_series, dtype=np.float64)
    weights = voltage_to_weight_poly(voltages, coefficients)
    result = weights.tolist()
    del voltages, weights
    return result


def process_weight_event(cabinet_id, voltage_series, timestamps=None, sensor_id="default", temperature_c=None):
    """
    处理一次完整的称重事件（开门到关门）

    Args:
        cabinet_id: 货柜ID
        voltage_series: 电压时间序列
        timestamps: 时间戳序列
        sensor_id: 传感器ID
        temperature_c: 环境温度（摄氏度），提供时自动应用温度补偿

    Returns:
        处理结果字典
    """
    start_time = time.time()

    calibration = database.get_active_calibration(sensor_id)
    if not calibration:
        gc.collect()
        return {
            "success": False,
            "error": "未找到有效的传感器校准数据",
        }

    coefficients = calibration["coefficients"]

    weight_series = voltage_series_to_weights(voltage_series, coefficients)

    temp_correction_applied = False
    temp_correction_factor = 1.0
    temp_calibration = None

    if temperature_c is not None:
        temp_calibration = database.get_active_temperature_calibration(sensor_id)
        if temp_calibration:
            temp_coefficients = temp_calibration["coefficients"]
            ref_temp = temp_calibration["reference_temp"]
            temp_correction_factor = calculate_correction_factor(
                temperature_c, temp_coefficients, ref_temp
            )
            weight_series = apply_temperature_correction(
                weight_series, temperature_c, temp_coefficients, ref_temp
            ).tolist()
            temp_correction_applied = True

    filtered_weights = multi_stage_filter(weight_series).tolist()

    if len(filtered_weights) >= 10:
        stable_start = float(np.mean(filtered_weights[:10]))
        stable_end = float(np.mean(filtered_weights[-10:]))
    else:
        stable_start = float(filtered_weights[0]) if filtered_weights else 0
        stable_end = float(filtered_weights[-1]) if filtered_weights else 0

    delta = stable_end - stable_start
    min_delta = ALGORITHM_CONFIG["min_weight_delta_g"]
    significant = abs(delta) >= min_delta

    products = database.get_all_products()

    multi_result = detect_multi_item_pickup(products, weight_series, timestamps)

    weight_before = filtered_weights[0] if filtered_weights else 0
    weight_after = filtered_weights[-1] if filtered_weights else 0

    if not significant:
        result = {
            "success": True,
            "weight_before": weight_before,
            "weight_after": weight_after,
            "weight_delta": 0,
            "action": "none",
            "detected_items": [],
            "confidence": 1.0,
            "is_multi_item": False,
            "filtered_weights": filtered_weights[:100],
            "temperature_c": temperature_c,
            "temperature_correction_applied": temp_correction_applied,
            "temperature_correction_factor": temp_correction_factor,
        }
    else:
        solver_result = solve_weight_change(
            products,
            delta,
            tolerance=ALGORITHM_CONFIG["weight_tolerance_g"],
            max_depth=ALGORITHM_CONFIG["combination_max_depth"],
        )

        best = solver_result["best_combination"]
        items = []
        total_price = 0
        confidence = 0.0

        if best:
            items = best["items"]
            confidence = best["confidence"]
            for item in items:
                product = database.get_product(item["product_id"])
                if product:
                    total_price += product["price"] * item["quantity"]

        result = {
            "success": True,
            "weight_before": weight_before,
            "weight_after": weight_after,
            "weight_delta": delta,
            "action": solver_result["action"],
            "detected_items": items,
            "total_price": total_price,
            "confidence": confidence,
            "alternatives": solver_result["alternatives"],
            "total_combinations": solver_result["total_combinations"],
            "is_multi_item": multi_result["is_multi_item"],
            "multi_item_details": multi_result,
            "filtered_weights": filtered_weights[:100],
            "temperature_c": temperature_c,
            "temperature_correction_applied": temp_correction_applied,
            "temperature_correction_factor": temp_correction_factor,
        }

        del solver_result, best, items

    exec_time = (time.time() - start_time) * 1000

    txn_id = database.create_transaction(cabinet_id)
    database.update_transaction(
        txn_id,
        weight_before=weight_before,
        weight_after=weight_after,
        weight_delta=delta,
        detected_items=json.dumps(result.get("detected_items", [])),
        total_price=result.get("total_price", 0),
        confidence=result.get("confidence", 0),
        status="completed" if result["success"] else "failed",
    )

    if voltage_series and len(voltage_series) > 0:
        sample_count = min(len(voltage_series), len(weight_series))
        records = []
        step = max(1, sample_count // 100)
        for i in range(0, sample_count, step):
            records.append({
                "timestamp": timestamps[i] if timestamps and i < len(timestamps) else i,
                "voltage": voltage_series[i],
                "weight": weight_series[i],
            })
        database.save_weight_records(txn_id, records)
        del records

    database.save_algorithm_log(
        txn_id,
        "weight_event",
        {
            "cabinet_id": cabinet_id,
            "sensor_id": sensor_id,
            "sample_count": len(voltage_series),
        },
        result,
        exec_time,
    )

    result["transaction_id"] = txn_id
    result["execution_time_ms"] = exec_time

    del calibration, coefficients, weight_series, filtered_weights, products
    del multi_result, weight_before, weight_after
    del temp_correction_applied, temp_correction_factor, temp_calibration
    gc.collect()

    return result


def perform_calibration(sensor_id, calibration_points, degree=None):
    """
    执行传感器校准

    Args:
        sensor_id: 传感器ID
        calibration_points: 校准点列表 [(voltage, weight), ...]
        degree: 多项式阶数

    Returns:
        校准结果
    """
    if degree is None:
        degree = ALGORITHM_CONFIG["polyfit_degree"]

    result = calibrate_sensor(calibration_points, degree)

    database.save_calibration(
        sensor_id=sensor_id,
        degree=degree,
        coefficients=result["forward"]["coefficients"].tolist(),
        inv_coefficients=result["inverse"]["coefficients"].tolist(),
        rmse=result["forward"]["rmse"],
        r_squared=result["forward"]["r_squared"],
        points=len(calibration_points),
    )

    response = {
        "sensor_id": sensor_id,
        "degree": degree,
        "forward_rmse": result["forward"]["rmse"],
        "forward_r_squared": result["forward"]["r_squared"],
        "inverse_rmse": result["inverse"]["rmse"],
        "calibration_points": len(calibration_points),
    }

    del result
    gc.collect()

    return response


def get_system_status():
    """
    获取系统状态
    """
    products = database.get_all_products()
    transactions = database.get_recent_transactions(10)
    calibration = database.get_active_calibration("default")
    temp_cal = database.get_active_temperature_calibration("default")

    status = {
        "product_count": len(products),
        "transaction_count_10": len(transactions),
        "calibration_active": calibration is not None,
        "calibration_degree": calibration["degree"] if calibration else None,
        "calibration_rmse": calibration["rmse"] if calibration else None,
        "temperature_calibration_active": temp_cal is not None,
        "temperature_calibration_degree": temp_cal["degree"] if temp_cal else None,
        "temperature_calibration_reference_temp": temp_cal["reference_temp"] if temp_cal else None,
        "recent_transactions": transactions,
    }

    del products, transactions, calibration, temp_cal
    gc.collect()

    return status


def perform_temperature_calibration(sensor_id, reference_weight, measurements, degree=None, reference_temp=None):
    """
    执行温度校准

    Args:
        sensor_id: 传感器ID
        reference_weight: 参考重量（真实值）
        measurements: 测量点列表 [{temperature_c, measured_weight_g}, ...]
        degree: 多项式阶数
        reference_temp: 参考温度

    Returns:
        校准结果
    """
    if degree is None:
        degree = 2
    if reference_temp is None:
        reference_temp = 25.0

    result = calibrate_temperature_from_weights(
        reference_weight, measurements, degree, reference_temp
    )

    cal_id = database.save_temperature_calibration(
        sensor_id=sensor_id,
        reference_temp=reference_temp,
        degree=degree,
        coefficients=result["coefficients"],
        rmse=result["rmse"],
        points=len(measurements),
        cal_points=result["calibration_points"],
    )

    response = {
        "sensor_id": sensor_id,
        "calibration_id": cal_id,
        "degree": degree,
        "reference_temp": reference_temp,
        "reference_weight": reference_weight,
        "rmse": result["rmse"],
        "calibration_points_count": len(measurements),
        "coefficients": result["coefficients"],
    }

    del result
    gc.collect()

    return response


def get_temperature_correction(sensor_id, temperature_c):
    """
    获取指定温度下的修正系数

    Args:
        sensor_id: 传感器ID
        temperature_c: 温度（摄氏度）

    Returns:
        修正系数和相关信息
    """
    temp_cal = database.get_active_temperature_calibration(sensor_id)
    if not temp_cal:
        return {
            "sensor_id": sensor_id,
            "temperature_c": temperature_c,
            "correction_factor": 1.0,
            "calibration_active": False,
        }

    factor = calculate_correction_factor(
        temperature_c,
        temp_cal["coefficients"],
        temp_cal["reference_temp"],
    )

    cal_points = database.get_temperature_calibration_points(temp_cal["id"])
    from algorithms.temperature_compensation import validate_temperature_range
    in_range, min_temp, max_temp = validate_temperature_range(temperature_c, cal_points)

    response = {
        "sensor_id": sensor_id,
        "temperature_c": temperature_c,
        "correction_factor": factor,
        "calibration_active": True,
        "reference_temp": temp_cal["reference_temp"],
        "in_calibration_range": in_range,
        "calibration_min_temp": min_temp,
        "calibration_max_temp": max_temp,
    }

    del temp_cal, cal_points
    gc.collect()

    return response
