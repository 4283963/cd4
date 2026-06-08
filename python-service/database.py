"""
数据库模块
SQLite数据库操作，存储商品配置、传感器校准数据和交易记录
"""

import sqlite3
import json
import os
from datetime import datetime
from config import DB_PATH


def get_db_connection():
    """获取数据库连接"""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    """初始化数据库表"""
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)

    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute('''
    CREATE TABLE IF NOT EXISTS products (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        sku TEXT UNIQUE,
        weight_g REAL NOT NULL,
        price REAL NOT NULL DEFAULT 0,
        category TEXT,
        description TEXT,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    ''')

    cursor.execute('''
    CREATE TABLE IF NOT EXISTS sensor_calibration (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        sensor_id TEXT NOT NULL,
        degree INTEGER NOT NULL DEFAULT 3,
        coefficients TEXT NOT NULL,
        inverse_coefficients TEXT,
        rmse REAL,
        r_squared REAL,
        calibration_points INTEGER,
        calibrated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        is_active BOOLEAN DEFAULT 1
    )
    ''')

    cursor.execute('''
    CREATE TABLE IF NOT EXISTS transactions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        cabinet_id TEXT NOT NULL,
        door_open_time TIMESTAMP,
        door_close_time TIMESTAMP,
        weight_before REAL,
        weight_after REAL,
        weight_delta REAL,
        detected_items TEXT,
        total_price REAL DEFAULT 0,
        confidence REAL,
        status TEXT DEFAULT 'pending',
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    ''')

    cursor.execute('''
    CREATE TABLE IF NOT EXISTS weight_records (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        transaction_id INTEGER,
        timestamp REAL,
        voltage REAL,
        weight REAL,
        FOREIGN KEY (transaction_id) REFERENCES transactions(id)
    )
    ''')

    cursor.execute('''
    CREATE TABLE IF NOT EXISTS algorithm_logs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        transaction_id INTEGER,
        algorithm_type TEXT,
        input_data TEXT,
        output_data TEXT,
        execution_time_ms REAL,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (transaction_id) REFERENCES transactions(id)
    )
    ''')

    conn.commit()
    conn.close()


def get_all_products():
    """获取所有商品"""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM products ORDER BY id")
    rows = cursor.fetchall()
    conn.close()
    return [dict(row) for row in rows]


def get_product(product_id):
    """根据ID获取商品"""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM products WHERE id = ?", (product_id,))
    row = cursor.fetchone()
    conn.close()
    return dict(row) if row else None


def add_product(name, sku, weight_g, price=0, category=None, description=None):
    """添加商品"""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(
        "INSERT INTO products (name, sku, weight_g, price, category, description) VALUES (?, ?, ?, ?, ?, ?)",
        (name, sku, weight_g, price, category, description)
    )
    conn.commit()
    product_id = cursor.lastrowid
    conn.close()
    return product_id


def update_product(product_id, **kwargs):
    """更新商品信息"""
    if not kwargs:
        return False
    fields = ", ".join([f"{k} = ?" for k in kwargs.keys()])
    values = list(kwargs.values()) + [product_id]
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(f"UPDATE products SET {fields}, updated_at = CURRENT_TIMESTAMP WHERE id = ?", values)
    conn.commit()
    affected = cursor.rowcount
    conn.close()
    return affected > 0


def delete_product(product_id):
    """删除商品"""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM products WHERE id = ?", (product_id,))
    conn.commit()
    affected = cursor.rowcount
    conn.close()
    return affected > 0


def save_calibration(sensor_id, degree, coefficients, inv_coefficients=None, rmse=None, r_squared=None, points=0):
    """保存校准数据"""
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("UPDATE sensor_calibration SET is_active = 0 WHERE sensor_id = ?", (sensor_id,))

    cursor.execute(
        """INSERT INTO sensor_calibration
           (sensor_id, degree, coefficients, inverse_coefficients, rmse, r_squared, calibration_points, is_active)
           VALUES (?, ?, ?, ?, ?, ?, ?, 1)""",
        (sensor_id, degree, json.dumps(coefficients),
         json.dumps(inv_coefficients) if inv_coefficients else None,
         rmse, r_squared, points)
    )
    conn.commit()
    cal_id = cursor.lastrowid
    conn.close()
    return cal_id


def get_active_calibration(sensor_id):
    """获取当前激活的校准数据"""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(
        "SELECT * FROM sensor_calibration WHERE sensor_id = ? AND is_active = 1 ORDER BY id DESC LIMIT 1",
        (sensor_id,)
    )
    row = cursor.fetchone()
    conn.close()
    if not row:
        return None
    data = dict(row)
    data["coefficients"] = json.loads(data["coefficients"])
    if data.get("inverse_coefficients"):
        data["inverse_coefficients"] = json.loads(data["inverse_coefficients"])
    return data


def create_transaction(cabinet_id, door_open_time=None):
    """创建交易记录"""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(
        "INSERT INTO transactions (cabinet_id, door_open_time) VALUES (?, ?)",
        (cabinet_id, door_open_time)
    )
    conn.commit()
    txn_id = cursor.lastrowid
    conn.close()
    return txn_id


def update_transaction(transaction_id, **kwargs):
    """更新交易记录"""
    if not kwargs:
        return False
    fields = ", ".join([f"{k} = ?" for k in kwargs.keys()])
    values = list(kwargs.values()) + [transaction_id]
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(f"UPDATE transactions SET {fields} WHERE id = ?", values)
    conn.commit()
    affected = cursor.rowcount
    conn.close()
    return affected > 0


def get_transaction(transaction_id):
    """获取交易详情"""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM transactions WHERE id = ?", (transaction_id,))
    row = cursor.fetchone()
    conn.close()
    if not row:
        return None
    data = dict(row)
    if data.get("detected_items"):
        data["detected_items"] = json.loads(data["detected_items"])
    return data


def get_recent_transactions(limit=20):
    """获取最近的交易记录"""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM transactions ORDER BY id DESC LIMIT ?", (limit,))
    rows = cursor.fetchall()
    conn.close()
    results = []
    for row in rows:
        data = dict(row)
        if data.get("detected_items"):
            data["detected_items"] = json.loads(data["detected_items"])
        results.append(data)
    return results


def save_weight_records(transaction_id, records):
    """批量保存重量记录"""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.executemany(
        "INSERT INTO weight_records (transaction_id, timestamp, voltage, weight) VALUES (?, ?, ?, ?)",
        [(transaction_id, r.get("timestamp"), r.get("voltage"), r.get("weight")) for r in records]
    )
    conn.commit()
    count = cursor.rowcount
    conn.close()
    return count


def save_algorithm_log(transaction_id, algo_type, input_data, output_data, exec_time_ms):
    """保存算法执行日志"""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(
        "INSERT INTO algorithm_logs (transaction_id, algorithm_type, input_data, output_data, execution_time_ms) VALUES (?, ?, ?, ?, ?)",
        (transaction_id, algo_type,
         json.dumps(input_data) if input_data else None,
         json.dumps(output_data) if output_data else None,
         exec_time_ms)
    )
    conn.commit()
    log_id = cursor.lastrowid
    conn.close()
    return log_id
