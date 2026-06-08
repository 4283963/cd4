"""
Flask API 服务
提供REST API供Node.js后台调用

内存优化说明：
- 每个请求后强制垃圾回收
- 限制请求体大小防止大内存分配
- 异常时确保资源释放
"""

import gc
import sys
import traceback
from flask import Flask, request, jsonify, g
from flask_cors import CORS

import database
import service
from config import API_CONFIG

app = Flask(__name__)
app.config['MAX_CONTENT_LENGTH'] = 10 * 1024 * 1024
CORS(app)

_request_counter = 0
GC_EVERY_N_REQUESTS = 10


@app.before_request
def before_request_handler():
    """请求前处理：记录请求开始时间和计数"""
    global _request_counter
    _request_counter += 1
    g.request_id = _request_counter


@app.teardown_request
def teardown_request_handler(exception=None):
    """
    请求后清理：每N个请求强制一次完整垃圾回收
    确保大数组、数据库连接等被及时释放
    """
    global _request_counter
    try:
        if _request_counter % GC_EVERY_N_REQUESTS == 0:
            gc.collect()
            gc.collect()
    except Exception:
        pass
    return None


@app.errorhandler(500)
def internal_error(error):
    """500错误处理：确保异常情况下也释放内存"""
    gc.collect()
    return jsonify({"error": "服务器内部错误", "detail": str(error)}), 500


@app.errorhandler(413)
def request_too_large(error):
    """请求体过大错误"""
    return jsonify({"error": "请求体过大，最大支持10MB"}), 413


@app.route("/api/health", methods=["GET"])
def health_check():
    """健康检查"""
    import gc
    gc.collect()
    obj_count = len(gc.get_objects())
    return jsonify({
        "status": "ok",
        "service": "weight-calibration",
        "gc_objects": obj_count,
    })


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
    try:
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
    except Exception as e:
        gc.collect()
        return jsonify({"error": str(e)}), 500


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
    try:
        data = request.get_json()
        if not data:
            return jsonify({"error": "请求体不能为空"}), 400

        success = database.update_product(product_id, **data)
        if not success:
            return jsonify({"error": "商品不存在或更新失败"}), 404

        product = database.get_product(product_id)
        return jsonify(product)
    except Exception as e:
        gc.collect()
        return jsonify({"error": str(e)}), 500


@app.route("/api/products/<int:product_id>", methods=["DELETE"])
def delete_product(product_id):
    """删除商品"""
    success = database.delete_product(product_id)
    if not success:
        return jsonify({"error": "商品不存在"}), 404
    gc.collect()
    return jsonify({"message": "删除成功"})


@app.route("/api/calibrate", methods=["POST"])
def calibrate_sensor():
    """传感器校准"""
    try:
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
    except Exception as e:
        gc.collect()
        return jsonify({"error": str(e)}), 500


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
    try:
        data = request.get_json()
        if not data:
            return jsonify({"error": "请求体不能为空"}), 400

        cabinet_id = data.get("cabinet_id", "cabinet_001")
        sensor_id = data.get("sensor_id", "default")

        voltage_series = data.get("voltage_series", [])
        timestamps = data.get("timestamps")
        temperature_c = data.get("temperature_c")
        if temperature_c is not None:
            temperature_c = float(temperature_c)

        if not voltage_series:
            return jsonify({"error": "必须提供电压序列"}), 400

        result = service.process_weight_event(
            cabinet_id=cabinet_id,
            voltage_series=voltage_series,
            timestamps=timestamps,
            sensor_id=sensor_id,
            temperature_c=temperature_c,
        )

        if not result.get("success"):
            return jsonify(result), 400

        return jsonify(result)
    except MemoryError:
        gc.collect()
        gc.collect()
        return jsonify({"error": "内存不足，请减少数据量后重试"}), 507
    except Exception as e:
        gc.collect()
        return jsonify({"error": str(e)}), 500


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
    try:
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
    except Exception as e:
        gc.collect()
        return jsonify({"error": str(e)}), 500


@app.route("/api/temperature/calibrate", methods=["POST"])
def calibrate_temperature():
    """温度校准"""
    try:
        data = request.get_json()
        if not data:
            return jsonify({"error": "请求体不能为空"}), 400

        sensor_id = data.get("sensor_id", "default")
        reference_weight = float(data.get("reference_weight", 0))
        measurements = data.get("measurements", [])
        degree = data.get("degree")
        reference_temp = data.get("reference_temp")

        if reference_weight <= 0:
            return jsonify({"error": "参考重量必须大于0"}), 400

        if not measurements or len(measurements) < 4:
            return jsonify({"error": "至少需要4个温度测量点"}), 400

        result = service.perform_temperature_calibration(
            sensor_id=sensor_id,
            reference_weight=reference_weight,
            measurements=measurements,
            degree=degree,
            reference_temp=reference_temp,
        )
        return jsonify(result)
    except Exception as e:
        gc.collect()
        return jsonify({"error": str(e)}), 500


@app.route("/api/temperature/calibration/<sensor_id>", methods=["GET"])
def get_temperature_calibration(sensor_id):
    """获取当前温度校准数据"""
    cal = database.get_active_temperature_calibration(sensor_id)
    if not cal:
        return jsonify({"error": "未找到温度校准数据"}), 404

    points = database.get_temperature_calibration_points(cal["id"])
    cal["calibration_points"] = points
    return jsonify(cal)


@app.route("/api/temperature/correction", methods=["GET"])
def get_temperature_correction():
    """获取指定温度下的修正系数"""
    sensor_id = request.args.get("sensor_id", "default")
    temperature_c = float(request.args.get("temperature_c", 25.0))

    result = service.get_temperature_correction(sensor_id, temperature_c)
    return jsonify(result)


@app.route("/api/gc-stats", methods=["GET"])
def gc_stats():
    """获取GC统计信息（用于调试内存）"""
    gc.collect()
    return jsonify({
        "gc_counts": gc.get_count(),
        "gc_thresholds": gc.get_threshold(),
        "total_objects": len(gc.get_objects()),
    })


if __name__ == "__main__":
    database.init_db()
    gc.set_debug(gc.DEBUG_LEAK if False else 0)
    app.run(
        host=API_CONFIG["host"],
        port=API_CONFIG["port"],
        debug=API_CONFIG["debug"],
        threaded=True,
    )
