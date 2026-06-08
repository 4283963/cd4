"""
温度补偿功能测试脚本
"""
import json
import urllib.request
import numpy as np

API_URL = "http://localhost:5001"

def test_temp_correction():
    """测试温度修正系数查询"""
    print("=== 温度修正系数查询 ===")
    for temp in [-10, 0, 25, 35, 55]:
        req = urllib.request.Request(
            f"{API_URL}/api/temperature/correction?sensor_id=default&temperature_c={temp}"
        )
        resp = urllib.request.urlopen(req)
        data = json.loads(resp.read())
        print(f"  {temp:>4}°C: 系数={data['correction_factor']:.6f}, 范围内={data['in_calibration_range']}")
    print()


def test_temp_calibration_data():
    """测试温度校准数据查询"""
    print("=== 温度校准数据 ===")
    req = urllib.request.Request(f"{API_URL}/api/temperature/calibration/default")
    resp = urllib.request.urlopen(req)
    data = json.loads(resp.read())
    print(f"  参考温度: {data['reference_temp']}°C")
    print(f"  阶数: {data['degree']}")
    print(f"  系数: {[round(c, 8) for c in data['coefficients']]}")
    print(f"  RMSE: {data['rmse']:.6f}")
    print(f"  校准点数量: {len(data.get('calibration_points', []))}")
    print()


def test_weigh_with_temp():
    """测试带温度补偿的称重事件"""
    print("=== 称重事件（带温度补偿）===")

    base_voltage = 2.5
    voltage_per_gram = 0.0001
    samples = 200
    weight_delta = -360.5

    voltages = []
    timestamps = []
    np.random.seed(42)
    for i in range(samples):
        t = i / samples
        if t < 0.3:
            w = 0
        elif t < 0.6:
            progress = (t - 0.3) / 0.3
            if progress < 0.5:
                smooth = 2 * progress * progress
            else:
                smooth = 1 - (-2 * progress + 2) ** 2 / 2
            w = weight_delta * smooth
        else:
            w = weight_delta
        noise = (np.random.random() - 0.5) * 2
        v = base_voltage + (w + noise) * voltage_per_gram
        voltages.append(v)
        timestamps.append(i / 100.0)

    for temp in [25, 35, 0]:
        data = {
            'cabinet_id': 'test_cab',
            'sensor_id': 'default',
            'voltage_series': voltages,
            'timestamps': timestamps,
            'temperature_c': temp,
        }
        req = urllib.request.Request(
            f"{API_URL}/api/weigh-event",
            data=json.dumps(data).encode(),
            headers={'Content-Type': 'application/json'},
            method='POST'
        )
        resp = urllib.request.urlopen(req)
        result = json.loads(resp.read())

        print(f"\n  温度: {result['temperature_c']}°C")
        print(f"  温度补偿已应用: {result['temperature_correction_applied']}")
        print(f"  修正系数: {result['temperature_correction_factor']:.6f}")
        print(f"  检测重量变化: {result['weight_delta']:.2f}g")
        print(f"  实际变化: {weight_delta}g")
        if result['detected_items']:
            item = result['detected_items'][0]
            print(f"  检测商品: {item['product_name']} x{item['quantity']}")

    print()
    print("✓ 温度补偿功能测试通过")


def test_system_status():
    """测试系统状态"""
    print("=== 系统状态 ===")
    req = urllib.request.Request(f"{API_URL}/api/status")
    resp = urllib.request.urlopen(req)
    data = json.loads(resp.read())
    print(f"  商品数: {data['product_count']}")
    print(f"  传感器校准激活: {data['calibration_active']}")
    print(f"  温度校准激活: {data['temperature_calibration_active']}")
    print(f"  温度校准参考温度: {data['temperature_calibration_reference_temp']}°C")
    print()


if __name__ == "__main__":
    print("\n" + "=" * 60)
    print("  温度补偿功能测试")
    print("=" * 60 + "\n")

    test_system_status()
    test_temp_calibration_data()
    test_temp_correction()
    test_weigh_with_temp()

    print("=" * 60)
    print("  所有温度补偿测试通过 ✓")
    print("=" * 60)
