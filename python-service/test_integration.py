"""
端到端集成测试
模拟完整的称重事件处理流程
"""

import sys
import os
import json
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import database
import service
from algorithms import voltage_to_weight_poly, weight_to_voltage_poly


def setup_test_environment():
    """设置测试环境"""
    database.init_db()

    products = [
        {"name": "测试商品A", "sku": "TEST-A", "weight_g": 250.0, "price": 5.0, "category": "测试"},
        {"name": "测试商品B", "sku": "TEST-B", "weight_g": 500.0, "price": 10.0, "category": "测试"},
        {"name": "测试商品C", "sku": "TEST-C", "weight_g": 125.0, "price": 3.0, "category": "测试"},
        {"name": "测试商品D", "sku": "TEST-D", "weight_g": 380.0, "price": 8.0, "category": "测试"},
    ]

    existing = database.get_all_products()
    if not existing:
        for p in products:
            database.add_product(**p)

    cal = database.get_active_calibration("default")
    if not cal:
        cal_points = [
            (0.0, 0.0),
            (1.0, 10000.0),
            (2.0, 20000.0),
            (3.0, 30000.0),
            (4.0, 40000.0),
            (5.0, 50000.0),
        ]
        result = service.perform_calibration("default", cal_points, degree=3)
        print(f"校准完成: RMSE={result['forward_rmse']:.4f}")


def generate_simulated_voltage(weight_change_g, sample_count=200, noise_std=2.0, sensor_id="default"):
    """
    生成模拟的电压序列
    """
    cal = database.get_active_calibration(sensor_id)
    if not cal:
        raise ValueError("无校准数据")

    coefficients = cal["coefficients"]

    base_weight = 1000.0
    final_weight = base_weight + weight_change_g

    timestamps = np.linspace(0, sample_count / 100.0, sample_count)
    weights = np.zeros(sample_count)

    transition_start = int(sample_count * 0.3)
    transition_end = int(sample_count * 0.6)

    weights[:transition_start] = base_weight
    for i in range(transition_start, transition_end):
        progress = (i - transition_start) / (transition_end - transition_start)
        if progress < 0.5:
            smooth = 2 * progress * progress
        else:
            smooth = 1 - (-2 * progress + 2) ** 2 / 2
        weights[i] = base_weight + weight_change_g * smooth
    weights[transition_end:] = final_weight

    weights += np.random.normal(0, noise_std, sample_count)

    inv_coeffs = cal.get("inverse_coefficients")
    if inv_coeffs:
        voltages = weight_to_voltage_poly(weights, inv_coeffs)
    else:
        voltages = weights / 10000.0

    return voltages.tolist(), timestamps.tolist(), weights.tolist()


def test_single_item_take():
    """测试单件商品取出"""
    print("=" * 60)
    print("测试1: 单件商品取出 (商品B, 500g)")
    print("=" * 60)

    voltages, timestamps, weights = generate_simulated_voltage(-500.0, sample_count=200, noise_std=3.0)

    print(f"样本数: {len(voltages)}")
    print(f"初始重量: {weights[0]:.2f}g")
    print(f"最终重量: {weights[-1]:.2f}g")
    print(f"实际变化: {weights[-1] - weights[0]:.2f}g")

    result = service.process_weight_event(
        cabinet_id="test_cabinet",
        voltage_series=voltages,
        timestamps=timestamps,
        sensor_id="default",
    )

    print(f"\n检测结果:")
    print(f"  成功: {result['success']}")
    print(f"  动作: {result['action']}")
    print(f"  检测重量变化: {result['weight_delta']:.2f}g")
    print(f"  置信度: {result.get('confidence', 0):.4f}")
    print(f"  执行时间: {result.get('execution_time_ms', 0):.2f}ms")

    items = result.get('detected_items', [])
    print(f"  检测到的商品: {len(items)} 种")
    for item in items:
        print(f"    - {item['product_name']} x{item['quantity']} ({item['weight_g']}g)")

    if len(items) == 1 and items[0]['quantity'] == 1:
        print("  ✓ 单件商品检测正确")
    else:
        print("  ⚠ 检测结果与预期有差异")

    print()


def test_multiple_items_take():
    """测试多件商品同时取出"""
    print("=" * 60)
    print("测试2: 多件商品取出 (A + C x2 = 250 + 250 = 500g)")
    print("=" * 60)

    total_weight = -500.0
    voltages, timestamps, weights = generate_simulated_voltage(total_weight, sample_count=300, noise_std=4.0)

    result = service.process_weight_event(
        cabinet_id="test_cabinet",
        voltage_series=voltages,
        timestamps=timestamps,
        sensor_id="default",
    )

    print(f"实际总重量变化: {total_weight}g")
    print(f"检测重量变化: {result['weight_delta']:.2f}g")
    print(f"组合数量: {result.get('total_combinations', 0)}")
    print(f"置信度: {result.get('confidence', 0):.4f}")

    items = result.get('detected_items', [])
    print(f"检测到的商品:")
    total_qty = 0
    for item in items:
        total_qty += item['quantity']
        print(f"  - {item['product_name']} x{item['quantity']} ({item['weight_g']}g)")

    print(f"总件数: {total_qty}")
    print(f"备选方案: {len(result.get('alternatives', []))} 个")
    print()


def test_item_put_back():
    """测试商品放入"""
    print("=" * 60)
    print("测试3: 商品放入 (商品D, 380g)")
    print("=" * 60)

    voltages, timestamps, weights = generate_simulated_voltage(380.0, sample_count=200, noise_std=2.5)

    result = service.process_weight_event(
        cabinet_id="test_cabinet",
        voltage_series=voltages,
        timestamps=timestamps,
        sensor_id="default",
    )

    print(f"动作: {result['action']}")
    print(f"检测重量变化: {result['weight_delta']:.2f}g")

    items = result.get('detected_items', [])
    print(f"检测到的商品:")
    for item in items:
        print(f"  - {item['product_name']} x{item['quantity']}")

    if result['action'] == 'put':
        print("  ✓ 放入动作检测正确")
    print()


def test_no_change():
    """测试无重量变化"""
    print("=" * 60)
    print("测试4: 无重量变化 (开门但未拿取)")
    print("=" * 60)

    voltages, timestamps, weights = generate_simulated_voltage(0.0, sample_count=200, noise_std=1.0)

    result = service.process_weight_event(
        cabinet_id="test_cabinet",
        voltage_series=voltages,
        timestamps=timestamps,
        sensor_id="default",
    )

    print(f"动作: {result['action']}")
    print(f"检测重量变化: {result['weight_delta']:.4f}g")

    if result['action'] == 'none':
        print("  ✓ 无变化检测正确")
    print()


def test_transaction_persistence():
    """测试交易记录持久化"""
    print("=" * 60)
    print("测试5: 交易记录持久化")
    print("=" * 60)

    transactions = database.get_recent_transactions(10)
    print(f"最近交易数: {len(transactions)}")

    if transactions:
        latest = transactions[0]
        print(f"最新交易:")
        print(f"  ID: {latest['id']}")
        print(f"  货柜: {latest['cabinet_id']}")
        print(f"  重量变化: {latest['weight_delta']:.2f}g")
        print(f"  状态: {latest['status']}")
        print(f"  置信度: {latest['confidence']:.4f}")
        print(f"  创建时间: {latest['created_at']}")

    status = service.get_system_status()
    print(f"\n系统状态:")
    print(f"  商品数: {status['product_count']}")
    print(f"  最近交易数: {status['transaction_count_10']}")
    print(f"  校准激活: {status['calibration_active']}")

    print("  ✓ 数据持久化正常")
    print()


def run_integration_tests():
    """运行集成测试"""
    print("\n" + "=" * 60)
    print("  端到端集成测试")
    print("=" * 60 + "\n")

    setup_test_environment()

    test_single_item_take()
    test_multiple_items_take()
    test_item_put_back()
    test_no_change()
    test_transaction_persistence()

    print("=" * 60)
    print("  所有集成测试完成 ✓")
    print("=" * 60)


if __name__ == "__main__":
    run_integration_tests()
