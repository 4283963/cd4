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


def process_weight_event(cabinet_id, voltage_series, timestamps=None, sensor_id="default"):
    """
    处理一次完整的称重事件（开门到关门）

    Args:
        cabinet_id: 货柜ID
        voltage_series: 电压时间序列
        timestamps: 时间戳序列
        sensor_id: 传感器ID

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

    status = {
        "product_count": len(products),
        "transaction_count_10": len(transactions),
        "calibration_active": calibration is not None,
        "calibration_degree": calibration["degree"] if calibration else None,
        "calibration_rmse": calibration["rmse"] if calibration else None,
        "recent_transactions": transactions,
    }

    del products, transactions, calibration
    gc.collect()

    return status
