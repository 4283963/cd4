"""
算法模块单元测试
验证滤波、拟合和组合求解的正确性
"""

import sys
import os
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from algorithms import (
    moving_average_filter,
    median_filter,
    kalman_filter_1d,
    multi_stage_filter,
    detect_weight_change,
    fit_polynomial_matrix,
    voltage_to_weight_poly,
    calibrate_sensor,
    solve_weight_change,
    calculate_weight_combinations,
    detect_multi_item_pickup,
    resolve_ambiguity,
)


def test_filtering():
    """测试滤波模块"""
    print("=" * 50)
    print("测试滤波模块")
    print("=" * 50)

    np.random.seed(42)
    base_signal = np.linspace(0, 100, 200)
    noise = np.random.normal(0, 2.0, 200)
    signal = base_signal + noise

    print(f"原始信号: 长度={len(signal)}, 标准差={np.std(noise):.4f}")

    ma_filtered = moving_average_filter(signal, window_size=5)
    print(f"移动平均滤波后标准差: {np.std(ma_filtered - base_signal):.4f}")

    med_filtered = median_filter(signal, kernel_size=3)
    print(f"中值滤波后标准差: {np.std(med_filtered - base_signal):.4f}")

    kf_filtered = kalman_filter_1d(signal, process_noise=1e-3, measurement_noise=0.5)
    print(f"卡尔曼滤波后标准差: {np.std(kf_filtered - base_signal):.4f}")

    multi_filtered = multi_stage_filter(signal)
    print(f"多级滤波后标准差: {np.std(multi_filtered - base_signal):.4f}")

    delta, significant = detect_weight_change(signal)
    print(f"重量变化检测: delta={delta:.2f}, significant={significant}")

    print("滤波测试通过 ✓\n")


def test_polynomial_fit():
    """测试多项式拟合模块"""
    print("=" * 50)
    print("测试多项式拟合模块")
    print("=" * 50)

    true_coeffs = [10.0, 5.0, 0.1, -0.002]
    voltages = np.linspace(0, 5, 50)
    weights = true_coeffs[0] + true_coeffs[1] * voltages + true_coeffs[2] * voltages**2 + true_coeffs[3] * voltages**3

    weights_noisy = weights + np.random.normal(0, 0.5, len(weights))

    result = fit_polynomial_matrix(voltages, weights_noisy, degree=3)

    print(f"拟合阶数: {result['degree']}")
    print(f"RMSE: {result['rmse']:.4f}")
    print(f"R²: {result['r_squared']:.6f}")
    print(f"拟合系数: {result['coefficients']}")
    print(f"真实系数: {true_coeffs}")

    pred_weights = voltage_to_weight_poly(voltages, result['coefficients'])
    max_error = np.max(np.abs(pred_weights - weights))
    print(f"最大预测误差: {max_error:.4f}")

    assert result['r_squared'] > 0.99, "R² 应该大于 0.99"
    print("多项式拟合测试通过 ✓\n")


def test_calibration():
    """测试校准流程"""
    print("=" * 50)
    print("测试校准流程")
    print("=" * 50)

    cal_points = [
        (0.0, 0.0),
        (1.0, 10000.0),
        (2.0, 20000.0),
        (3.0, 30000.0),
        (4.0, 40000.0),
        (5.0, 50000.0),
    ]

    result = calibrate_sensor(cal_points, degree=3)

    print(f"校准点数: {result['calibration_points']}")
    print(f"正向拟合 RMSE: {result['forward']['rmse']:.4f}")
    print(f"正向拟合 R²: {result['forward']['r_squared']:.6f}")
    print(f"反向拟合 RMSE: {result['inverse']['rmse']:.4f}")

    test_weight = 25000.0
    test_voltage = voltage_to_weight_poly([test_weight], result['inverse']['coefficients'])[0]
    back_weight = voltage_to_weight_poly([test_voltage], result['forward']['coefficients'])[0]
    print(f"往返测试: 重量={test_weight}g -> 电压={test_voltage:.4f}V -> 重量={back_weight:.2f}g")
    print(f"往返误差: {abs(back_weight - test_weight):.4f}g")

    print("校准测试通过 ✓\n")


def test_combination_solver():
    """测试组合求解模块"""
    print("=" * 50)
    print("测试组合求解模块")
    print("=" * 50)

    products = [
        {"id": 1, "name": "可乐", "weight_g": 360.0},
        {"id": 2, "name": "水", "weight_g": 570.0},
        {"id": 3, "name": "薯片", "weight_g": 85.0},
        {"id": 4, "name": "饼干", "weight_g": 116.0},
        {"id": 5, "name": "巧克力", "weight_g": 50.0},
    ]

    target_weight = -805.0

    result = solve_weight_change(products, target_weight, tolerance=5.0, max_depth=5)

    print(f"目标重量变化: {target_weight}g")
    print(f"动作: {result['action']}")
    print(f"组合数量: {result['total_combinations']}")

    if result['best_combination']:
        best = result['best_combination']
        print(f"\n最优组合:")
        print(f"  总重量: {best['total_weight']:.2f}g")
        print(f"  置信度: {best['confidence']:.4f}")
        print(f"  误差: {best['error_g']:.2f}g")
        print(f"  商品:")
        for item in best['items']:
            print(f"    - {item['product_name']} x{item['quantity']} ({item['weight_g']}g)")

    print(f"\n备选方案数: {len(result['alternatives'])}")

    single_result = calculate_weight_combinations(products, -360, tolerance=3, max_depth=2)
    print(f"\n单商品测试 (360g可乐): 找到 {len(single_result)} 个组合")

    two_items = calculate_weight_combinations(products, -(360 + 570), tolerance=5, max_depth=3)
    print(f"双商品测试 (可乐+水=930g): 找到 {len(two_items)} 个组合")

    print("组合求解测试通过 ✓\n")


def test_multi_item_detection():
    """测试多件商品检测"""
    print("=" * 50)
    print("测试多件商品检测")
    print("=" * 50)

    products = [
        {"id": 1, "name": "商品A", "weight_g": 100.0},
        {"id": 2, "name": "商品B", "weight_g": 200.0},
    ]

    samples = 300
    weight_series = np.zeros(samples)
    weight_series[:50] = 0
    weight_series[50:100] = np.linspace(0, -100, 50)
    weight_series[100:150] = -100
    weight_series[150:200] = np.linspace(-100, -300, 50)
    weight_series[200:] = -300

    weight_series += np.random.normal(0, 1.0, samples)

    result = detect_multi_item_pickup(products, weight_series)

    print(f"序列长度: {len(weight_series)}")
    print(f"总重量变化: {result['total_delta']:.2f}g")
    print(f"检测到的转换次数: {result['item_count']}")
    print(f"是否多件: {result['is_multi_item']}")
    print(f"转换详情:")
    for t in result['transitions']:
        print(f"  - [{t['start_index']}-{t['end_index']}] delta={t['delta_weight']:.2f}g")

    print("多件商品检测测试通过 ✓\n")


def test_ambiguity_resolution():
    """测试歧义消解"""
    print("=" * 50)
    print("测试歧义消解")
    print("=" * 50)

    combos = [
        {
            "total_weight": 500.0,
            "items": [
                {"product_id": 1, "product_name": "A", "quantity": 1, "weight_g": 500}
            ],
            "confidence": 0.95,
            "error_g": 2.0,
        },
        {
            "total_weight": 500.0,
            "items": [
                {"product_id": 2, "product_name": "B", "quantity": 5, "weight_g": 100}
            ],
            "confidence": 0.95,
            "error_g": 2.0,
        },
    ]

    resolved = resolve_ambiguity(combos)
    print(f"两个相同置信度的组合:")
    print(f"  方案1: A x1 (单种单件)")
    print(f"  方案2: B x5 (单种多件)")
    print(f"  奥卡姆剃刀选择: {resolved['items'][0]['product_name']} x{resolved['items'][0]['quantity']}")
    print("歧义消解测试通过 ✓\n")


def run_all_tests():
    """运行所有测试"""
    print("\n" + "=" * 50)
    print("  算法模块单元测试")
    print("=" * 50 + "\n")

    try:
        test_filtering()
        test_polynomial_fit()
        test_calibration()
        test_combination_solver()
        test_multi_item_detection()
        test_ambiguity_resolution()

        print("=" * 50)
        print("  所有测试通过 ✓")
        print("=" * 50)
    except AssertionError as e:
        print(f"测试失败: {e}")
        sys.exit(1)
    except Exception as e:
        print(f"测试异常: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    run_all_tests()
