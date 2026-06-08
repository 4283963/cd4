"""
Flask API 服务
提供REST API供Node.js后台调用
"""

from flask import Flask, request, jsonify
from flask_cors import CORS

import database
import service
from config import API_CONFIG

app = Flask(__name__)
CORS(app)


@app.route("/api/health", methods=["GET"])
def health_check():
    """健康检查"""
    return jsonify({"status": "ok", "service": "weight-calibration"})


@app.route("/api/status", methods=["GET"])
def get_status():
    """获取系统状态"""
    status = service.get_system_status()
    return jsonify(status)


@app.route("/api/products", methods=["GET"])
def list_products():
    """获取所有商品"""
    products = database.get_all_products()
    return jsonify({"products": products, "count": len(products)})


@app.route("/api/products", methods=["POST"])
def create_product():
    """创建商品"""
    data = request.get_json()
    if not data:
        return jsonify({"error": "请求体不能为空"}), 400

    required = ["name", "weight_g"]
    for field in required:
        if field not in data:
            return jsonify({"error": f"缺少必填字段: {field}"}), 400

    product_id = database.add_product(
        name=data["name"],
        sku=data.get("sku"),
        weight_g=float(data["weight_g"]),
        price=float(data.get("price", 0)),
        category=data.get("category"),
        description=data.get("description"),
    )
    product = database.get_product(product_id)
    return jsonify(product), 201


@app.route("/api/products/<int:product_id>", methods=["GET"])
def get_product(product_id):
    """获取单个商品"""
    product = database.get_product(product_id)
    if not product:
        return jsonify({"error": "商品不存在"}), 404
    return jsonify(product)


@app.route("/api/products/<int:product_id>", methods=["PUT"])
def update_product(product_id):
    """更新商品"""
    data = request.get_json()
    if not data:
        return jsonify({"error": "请求体不能为空"}), 400

    success = database.update_product(product_id, **data)
    if not success:
        return jsonify({"error": "商品不存在或更新失败"}), 404

    product = database.get_product(product_id)
    return jsonify(product)


@app.route("/api/products/<int:product_id>", methods=["DELETE"])
def delete_product(product_id):
    """删除商品"""
    success = database.delete_product(product_id)
    if not success:
        return jsonify({"error": "商品不存在"}), 404
    return jsonify({"message": "删除成功"})


@app.route("/api/calibrate", methods=["POST"])
def calibrate_sensor():
    """传感器校准"""
    data = request.get_json()
    if not data:
        return jsonify({"error": "请求体不能为空"}), 400

    sensor_id = data.get("sensor_id", "default")
    points = data.get("calibration_points", [])
    degree = data.get("degree")

    if not points or len(points) < 4:
        return jsonify({"error": "至少需要4个校准点"}), 400

    calibration_points = [(float(p["voltage"]), float(p["weight"])) for p in points]

    result = service.perform_calibration(sensor_id, calibration_points, degree)
    return jsonify(result)


@app.route("/api/calibration/<sensor_id>", methods=["GET"])
def get_calibration(sensor_id):
    """获取当前校准数据"""
    cal = database.get_active_calibration(sensor_id)
    if not cal:
        return jsonify({"error": "未找到校准数据"}), 404
    return jsonify(cal)


@app.route("/api/weigh-event", methods=["POST"])
def handle_weigh_event():
    """
    处理称重事件
    接收电压/重量序列，计算商品组合
    """
    data = request.get_json()
    if not data:
        return jsonify({"error": "请求体不能为空"}), 400

    cabinet_id = data.get("cabinet_id", "cabinet_001")
    sensor_id = data.get("sensor_id", "default")

    voltage_series = data.get("voltage_series", [])
    weight_series = data.get("weight_series", [])
    timestamps = data.get("timestamps")

    if not voltage_series and not weight_series:
        return jsonify({"error": "必须提供电压序列或重量序列"}), 400

    if voltage_series:
        result = service.process_weight_event(
            cabinet_id=cabinet_id,
            voltage_series=voltage_series,
            timestamps=timestamps,
            sensor_id=sensor_id,
        )
    else:
        cal = database.get_active_calibration(sensor_id)
        if not cal:
            return jsonify({"error": "未找到校准数据，无法处理"}), 400
        from algorithms import voltage_to_weight_poly
        import numpy as np
        dummy_voltages = []
        result = service.process_weight_event(
            cabinet_id=cabinet_id,
            voltage_series=voltage_series or dummy_voltages,
            timestamps=timestamps,
            sensor_id=sensor_id,
        )

    if not result.get("success"):
        return jsonify(result), 400

    return jsonify(result)


@app.route("/api/transactions", methods=["GET"])
def list_transactions():
    """获取交易记录列表"""
    limit = int(request.args.get("limit", 20))
    transactions = database.get_recent_transactions(limit)
    return jsonify({"transactions": transactions, "count": len(transactions)})


@app.route("/api/transactions/<int:txn_id>", methods=["GET"])
def get_transaction(txn_id):
    """获取单笔交易详情"""
    txn = database.get_transaction(txn_id)
    if not txn:
        return jsonify({"error": "交易不存在"}), 404
    return jsonify(txn)


@app.route("/api/solve-combination", methods=["POST"])
def solve_combination():
    """
    直接求解重量对应的商品组合
    无需完整时间序列
    """
    data = request.get_json()
    if not data:
        return jsonify({"error": "请求体不能为空"}), 400

    weight_delta = float(data.get("weight_delta", 0))
    tolerance = float(data.get("tolerance", 5.0))
    max_depth = int(data.get("max_depth", 5))

    products = database.get_all_products()

    from algorithms import solve_weight_change
    result = solve_weight_change(products, weight_delta, tolerance, max_depth)

    return jsonify(result)


if __name__ == "__main__":
    database.init_db()
    app.run(
        host=API_CONFIG["host"],
        port=API_CONFIG["port"],
        debug=API_CONFIG["debug"],
    )
