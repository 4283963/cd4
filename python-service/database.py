"""
数据库模块
SQLite数据库操作，存储商品配置、传感器校准数据和交易记录

内存优化说明：
- 所有数据库操作使用上下文管理器确保连接及时关闭
- 避免长连接和未释放的游标
- 大结果集使用生成器模式逐行读取（如需要）
"""

import sqlite3
import json
import os
import gc
from contextlib import contextmanager
from datetime import datetime
from config import DB_PATH


@contextmanager
def get_db_connection(timeout=30.0):
    """
    上下文管理器获取数据库连接
    确保连接在使用后被正确关闭，避免连接泄漏

    使用 WAL 模式提高并发读性能，增加超时避免锁错误
    """
    conn = sqlite3.connect(DB_PATH, check_same_thread=False, timeout=timeout)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA busy_timeout=30000")
    try:
        yield conn
    finally:
        conn.close()
        del conn
        gc.collect()


def init_db():
    """初始化数据库表"""
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)

    with get_db_connection() as conn:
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

        cursor.execute('''
        CREATE TABLE IF NOT EXISTS temperature_calibration (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            sensor_id TEXT NOT NULL,
            reference_temp REAL NOT NULL DEFAULT 25.0,
            degree INTEGER NOT NULL DEFAULT 2,
            coefficients TEXT NOT NULL,
            rmse REAL,
            calibration_points INTEGER,
            calibrated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            is_active BOOLEAN DEFAULT 1
        )
        ''')

        cursor.execute('''
        CREATE TABLE IF NOT EXISTS temperature_calibration_points (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            calibration_id INTEGER,
            temperature_c REAL NOT NULL,
            correction_factor REAL NOT NULL,
            measured_weight_g REAL,
            reference_weight_g REAL,
            FOREIGN KEY (calibration_id) REFERENCES temperature_calibration(id)
        )
        ''')

        conn.commit()
        cursor.close()
        del cursor


def get_all_products():
    """获取所有商品"""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM products ORDER BY id")
        rows = cursor.fetchall()
        result = [dict(row) for row in rows]
        cursor.close()
        del rows, cursor
    return result


def get_product(product_id):
    """根据ID获取商品"""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM products WHERE id = ?", (product_id,))
        row = cursor.fetchone()
        result = dict(row) if row else None
        cursor.close()
        del row, cursor
    return result


def add_product(name, sku, weight_g, price=0, category=None, description=None):
    """添加商品"""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(
            "INSERT INTO products (name, sku, weight_g, price, category, description) VALUES (?, ?, ?, ?, ?, ?)",
            (name, sku, weight_g, price, category, description)
        )
        conn.commit()
        product_id = cursor.lastrowid
        cursor.close()
        del cursor
    return product_id


def update_product(product_id, **kwargs):
    """更新商品信息"""
    if not kwargs:
        return False
    fields = ", ".join([f"{k} = ?" for k in kwargs.keys()])
    values = list(kwargs.values()) + [product_id]
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(f"UPDATE products SET {fields}, updated_at = CURRENT_TIMESTAMP WHERE id = ?", values)
        conn.commit()
        affected = cursor.rowcount
        cursor.close()
        del cursor, values
    return affected > 0


def delete_product(product_id):
    """删除商品"""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("DELETE FROM products WHERE id = ?", (product_id,))
        conn.commit()
        affected = cursor.rowcount
        cursor.close()
        del cursor
    return affected > 0


def save_calibration(sensor_id, degree, coefficients, inv_coefficients=None, rmse=None, r_squared=None, points=0):
    """保存校准数据"""
    with get_db_connection() as conn:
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
        cursor.close()
        del cursor
    return cal_id


def get_active_calibration(sensor_id):
    """获取当前激活的校准数据"""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(
            "SELECT * FROM sensor_calibration WHERE sensor_id = ? AND is_active = 1 ORDER BY id DESC LIMIT 1",
            (sensor_id,)
        )
        row = cursor.fetchone()
        if not row:
            cursor.close()
            del row, cursor
            return None
        data = dict(row)
        data["coefficients"] = json.loads(data["coefficients"])
        if data.get("inverse_coefficients"):
            data["inverse_coefficients"] = json.loads(data["inverse_coefficients"])
        cursor.close()
        del row, cursor
    return data


def create_transaction(cabinet_id, door_open_time=None):
    """创建交易记录"""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(
            "INSERT INTO transactions (cabinet_id, door_open_time) VALUES (?, ?)",
            (cabinet_id, door_open_time)
        )
        conn.commit()
        txn_id = cursor.lastrowid
        cursor.close()
        del cursor
    return txn_id


def update_transaction(transaction_id, **kwargs):
    """更新交易记录"""
    if not kwargs:
        return False
    fields = ", ".join([f"{k} = ?" for k in kwargs.keys()])
    values = list(kwargs.values()) + [transaction_id]
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(f"UPDATE transactions SET {fields} WHERE id = ?", values)
        conn.commit()
        affected = cursor.rowcount
        cursor.close()
        del cursor, values
    return affected > 0


def get_transaction(transaction_id):
    """获取交易详情"""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM transactions WHERE id = ?", (transaction_id,))
        row = cursor.fetchone()
        if not row:
            cursor.close()
            del row, cursor
            return None
        data = dict(row)
        if data.get("detected_items"):
            data["detected_items"] = json.loads(data["detected_items"])
        cursor.close()
        del row, cursor
    return data


def get_recent_transactions(limit=20):
    """获取最近的交易记录"""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM transactions ORDER BY id DESC LIMIT ?", (limit,))
        rows = cursor.fetchall()
        results = []
        for row in rows:
            data = dict(row)
            if data.get("detected_items"):
                data["detected_items"] = json.loads(data["detected_items"])
            results.append(data)
        cursor.close()
        del rows, cursor
    return results


def save_weight_records(transaction_id, records):
    """批量保存重量记录"""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.executemany(
            "INSERT INTO weight_records (transaction_id, timestamp, voltage, weight) VALUES (?, ?, ?, ?)",
            [(transaction_id, r.get("timestamp"), r.get("voltage"), r.get("weight")) for r in records]
        )
        conn.commit()
        count = cursor.rowcount
        cursor.close()
        del cursor, records
    return count


def save_algorithm_log(transaction_id, algo_type, input_data, output_data, exec_time_ms):
    """保存算法执行日志"""
    with get_db_connection() as conn:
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
        cursor.close()
        del cursor
    return log_id


def save_temperature_calibration(sensor_id, reference_temp, degree, coefficients, rmse=None, points=0, cal_points=None):
    """保存温度校准数据"""
    with get_db_connection() as conn:
        cursor = conn.cursor()

        cursor.execute(
            "UPDATE temperature_calibration SET is_active = 0 WHERE sensor_id = ?",
            (sensor_id,)
        )

        cursor.execute(
            """INSERT INTO temperature_calibration
               (sensor_id, reference_temp, degree, coefficients, rmse, calibration_points, is_active)
               VALUES (?, ?, ?, ?, ?, ?, 1)""",
            (sensor_id, reference_temp, degree, json.dumps(coefficients), rmse, points)
        )
        cal_id = cursor.lastrowid

        if cal_points:
            cursor.executemany(
                """INSERT INTO temperature_calibration_points
                   (calibration_id, temperature_c, correction_factor, measured_weight_g, reference_weight_g)
                   VALUES (?, ?, ?, ?, ?)""",
                [(cal_id, p["temperature_c"], p["correction_factor"],
                  p.get("measured_weight_g"), p.get("reference_weight_g"))
                 for p in cal_points]
            )

        conn.commit()
        cursor.close()
        del cursor
    return cal_id


def get_active_temperature_calibration(sensor_id):
    """获取当前激活的温度校准数据"""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(
            "SELECT * FROM temperature_calibration WHERE sensor_id = ? AND is_active = 1 ORDER BY id DESC LIMIT 1",
            (sensor_id,)
        )
        row = cursor.fetchone()
        if not row:
            cursor.close()
            del row, cursor
            return None
        data = dict(row)
        data["coefficients"] = json.loads(data["coefficients"])
        cursor.close()
        del row, cursor
    return data


def get_temperature_calibration_points(calibration_id):
    """获取温度校准点"""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(
            "SELECT * FROM temperature_calibration_points WHERE calibration_id = ? ORDER BY temperature_c",
            (calibration_id,)
        )
        rows = cursor.fetchall()
        result = [dict(row) for row in rows]
        cursor.close()
        del rows, cursor
    return result
