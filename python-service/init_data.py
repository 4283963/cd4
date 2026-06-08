"""
初始化数据脚本
创建示例商品和传感器校准数据
"""

import sys
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import database
from algorithms import calibrate_sensor


SAMPLE_PRODUCTS = [
    {"name": "可口可乐 330ml", "sku": "COKE-330", "weight_g": 360.5, "price": 3.50, "category": "饮料"},
    {"name": "百事可乐 330ml", "sku": "PEPSI-330", "weight_g": 358.0, "price": 3.50, "category": "饮料"},
    {"name": "农夫山泉 550ml", "sku": "NFSQ-550", "weight_g": 570.0, "price": 2.00, "category": "饮料"},
    {"name": "康师傅红烧牛肉面", "sku": "KSF-BEEF", "weight_g": 108.0, "price": 5.50, "category": "方便食品"},
    {"name": "奥利奥原味饼干", "sku": "OLW-ORIG", "weight_g": 116.0, "price": 8.90, "category": "零食"},
    {"name": "乐事薯片原味 75g", "sku": "LAYS-75", "weight_g": 85.0, "price": 7.50, "category": "零食"},
    {"name": "士力架花生夹心", "sku": "SNICKERS", "weight_g": 55.0, "price": 5.00, "category": "零食"},
    {"name": "益达口香糖 56g", "sku": "YIDA-56", "weight_g": 64.0, "price": 9.90, "category": "零食"},
    {"name": "雀巢咖啡 1+2 15g", "sku": "NESCAFE-15", "weight_g": 18.0, "price": 2.00, "category": "冲饮"},
    {"name": "德芙巧克力 43g", "sku": "DOVE-43", "weight_g": 50.0, "price": 12.90, "category": "零食"},
    {"name": "统一冰红茶 500ml", "sku": "TY-ICE-TEA", "weight_g": 520.0, "price": 4.00, "category": "饮料"},
    {"name": "旺仔牛奶 125ml", "sku": "WANGZAI-125", "weight_g": 142.0, "price": 3.00, "category": "饮料"},
]


SAMPLE_CALIBRATION_POINTS = [
    (0.0, 0.0),
    (0.5, 5000.0),
    (1.0, 10000.0),
    (1.5, 15000.0),
    (2.0, 20000.0),
    (2.5, 25000.0),
    (3.0, 30000.0),
    (3.5, 35000.0),
    (4.0, 40000.0),
    (4.5, 45000.0),
    (5.0, 50000.0),
]


def init_sample_data():
    """初始化示例数据"""
    database.init_db()

    existing = database.get_all_products()
    if existing:
        print(f"已存在 {len(existing)} 个商品，跳过商品初始化")
    else:
        print("正在添加示例商品...")
        for p in SAMPLE_PRODUCTS:
            pid = database.add_product(
                name=p["name"],
                sku=p["sku"],
                weight_g=p["weight_g"],
                price=p["price"],
                category=p["category"],
            )
            print(f"  - {p['name']} ({p['weight_g']}g)")
        print(f"共添加 {len(SAMPLE_PRODUCTS)} 个商品")

    cal = database.get_active_calibration("default")
    if cal:
        print(f"已存在校准数据 (阶数: {cal['degree']})，跳过校准初始化")
    else:
        print("\n正在初始化传感器校准...")
        result = calibrate_sensor(SAMPLE_CALIBRATION_POINTS, degree=3)
        database.save_calibration(
            sensor_id="default",
            degree=3,
            coefficients=result["forward"]["coefficients"].tolist(),
            inv_coefficients=result["inverse"]["coefficients"].tolist(),
            rmse=result["forward"]["rmse"],
            r_squared=result["forward"]["r_squared"],
            points=len(SAMPLE_CALIBRATION_POINTS),
        )
        print(f"  校准完成: RMSE={result['forward']['rmse']:.4f}g, R²={result['forward']['r_squared']:.6f}")

    temp_cal = database.get_active_temperature_calibration("default")
    if temp_cal:
        print(f"已存在温度校准数据 (阶数: {temp_cal['degree']})，跳过温度校准初始化")
    else:
        print("\n正在初始化温度补偿校准...")
        from algorithms import calibrate_temperature_from_weights

        reference_weight = 1000.0
        temp_measurements = [
            {"temperature_c": -10.0, "measured_weight_g": 1003.2},
            {"temperature_c": 0.0, "measured_weight_g": 1001.5},
            {"temperature_c": 10.0, "measured_weight_g": 1000.5},
            {"temperature_c": 25.0, "measured_weight_g": 1000.0},
            {"temperature_c": 35.0, "measured_weight_g": 999.2},
            {"temperature_c": 45.0, "measured_weight_g": 998.5},
            {"temperature_c": 55.0, "measured_weight_g": 997.8},
        ]

        temp_result = calibrate_temperature_from_weights(
            reference_weight, temp_measurements, degree=2, reference_temp=25.0
        )

        database.save_temperature_calibration(
            sensor_id="default",
            reference_temp=25.0,
            degree=2,
            coefficients=temp_result["coefficients"],
            rmse=temp_result["rmse"],
            points=len(temp_measurements),
            cal_points=temp_result["calibration_points"],
        )
        print(f"  温度校准完成: RMSE={temp_result['rmse']:.6f}")
        print(f"  系数: {[round(c, 8) for c in temp_result['coefficients']]}")

    print("\n初始化完成！")
    print(f"数据库路径: {database.DB_PATH}")


if __name__ == "__main__":
    init_sample_data()
