"""
高并发压力测试脚本
模拟多用户连续开门取物场景，验证内存泄漏修复效果

使用方法：
    python3 stress_test.py [并发数] [请求数]

示例：
    python3 stress_test.py 10 100
"""

import sys
import time
import gc
import json
import threading
import numpy as np
import urllib.request
import urllib.error

API_URL = "http://localhost:5001"


def generate_voltage_series(weight_delta_g, sample_count=300, noise_std=3.0):
    """生成模拟电压序列"""
    base_voltage = 2.5
    voltage_per_gram = 0.0001

    base_weight = 2000.0
    final_weight = base_weight + weight_delta_g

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
        weights[i] = base_weight + weight_delta_g * smooth
    weights[transition_end:] = final_weight

    weights += np.random.normal(0, noise_std, sample_count)

    voltages = base_voltage + weights * voltage_per_gram
    timestamps = np.linspace(0, sample_count / 100.0, sample_count)

    return voltages.tolist(), timestamps.tolist()


def make_request(url, data):
    """发送HTTP POST请求"""
    req = urllib.request.Request(
        url,
        data=json.dumps(data).encode('utf-8'),
        headers={'Content-Type': 'application/json'},
        method='POST'
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.loads(resp.read().decode('utf-8'))
    except Exception as e:
        return {"error": str(e)}


def get_gc_stats():
    """获取GC统计"""
    req = urllib.request.Request(f"{API_URL}/api/gc-stats")
    with urllib.request.urlopen(req) as resp:
        return json.loads(resp.read().decode('utf-8'))


def worker_thread(thread_id, num_requests, results, lock):
    """工作线程"""
    weight_deltas = [-360.5, -570.0, -108.0, -85.0, -50.0, -520.0, -360.5, -116.0, -55.0, -142.0]

    for i in range(num_requests):
        delta = weight_deltas[(thread_id * 3 + i) % len(weight_deltas)]
        voltages, timestamps = generate_voltage_series(delta, sample_count=250, noise_std=2.5)

        data = {
            "cabinet_id": f"cabinet_{thread_id % 3}",
            "sensor_id": "default",
            "voltage_series": voltages,
            "timestamps": timestamps,
        }

        start = time.time()
        result = make_request(f"{API_URL}/api/weigh-event", data)
        elapsed = time.time() - start

        with lock:
            results.append({
                "thread": thread_id,
                "request": i,
                "elapsed_ms": elapsed * 1000,
                "success": result.get("success", False),
                "error": result.get("error"),
            })

        del voltages, timestamps, data, result


def run_stress_test(num_threads=10, requests_per_thread=50):
    """运行压力测试"""
    print("=" * 70)
    print("  高并发压力测试 - 内存泄漏验证")
    print("=" * 70)
    print(f"并发线程数: {num_threads}")
    print(f"每线程请求数: {requests_per_thread}")
    print(f"总请求数: {num_threads * requests_per_thread}")
    print()

    print("测试前GC状态...")
    try:
        before_stats = get_gc_stats()
        print(f"  GC对象总数: {before_stats.get('total_objects', 'N/A')}")
        print(f"  GC计数: {before_stats.get('gc_counts', 'N/A')}")
    except Exception as e:
        print(f"  获取GC状态失败: {e}")
        before_stats = None
    print()

    print("开始压力测试...")
    start_time = time.time()

    results = []
    lock = threading.Lock()
    threads = []

    for i in range(num_threads):
        t = threading.Thread(target=worker_thread, args=(i, requests_per_thread, results, lock))
        threads.append(t)
        t.start()

    for t in threads:
        t.join()

    total_time = time.time() - start_time

    print()
    print("测试完成！")
    print()

    success_count = sum(1 for r in results if r["success"])
    error_count = sum(1 for r in results if r.get("error"))
    avg_time = sum(r["elapsed_ms"] for r in results) / len(results) if results else 0
    max_time = max(r["elapsed_ms"] for r in results) if results else 0
    min_time = min(r["elapsed_ms"] for r in results) if results else 0

    print("=" * 70)
    print("  测试结果")
    print("=" * 70)
    print(f"总请求数:     {len(results)}")
    print(f"成功数:       {success_count}")
    print(f"错误数:       {error_count}")
    print(f"总耗时:        {total_time:.2f}秒")
    print(f"QPS:           {len(results) / total_time:.2f} 请求/秒")
    print(f"平均响应时间:  {avg_time:.2f} ms")
    print(f"最大响应时间:  {max_time:.2f} ms")
    print(f"最小响应时间:  {min_time:.2f} ms")
    print()

    print("测试后GC状态...")
    try:
        after_stats = get_gc_stats()
        print(f"  GC对象总数: {after_stats.get('total_objects', 'N/A')}")
        print(f"  GC计数: {after_stats.get('gc_counts', 'N/A')}")

        if before_stats:
            obj_before = before_stats.get('total_objects', 0)
            obj_after = after_stats.get('total_objects', 0)
            diff = obj_after - obj_before
            print(f"  对象数变化: {diff:+d} ({diff / max(obj_before, 1) * 100:+.2f}%)")

            if abs(diff) < obj_before * 0.1:
                print("  ✓ 内存稳定，无明显内存泄漏")
            else:
                print("  ⚠ 对象数增长较多，可能存在内存泄漏")
    except Exception as e:
        print(f"  获取GC状态失败: {e}")

    print()
    print("=" * 70)

    if error_count == 0:
        print("  所有请求成功 ✓")
    else:
        print(f"  有 {error_count} 个请求失败")

    return results


if __name__ == "__main__":
    num_threads = int(sys.argv[1]) if len(sys.argv) > 1 else 10
    requests_per = int(sys.argv[2]) if len(sys.argv) > 2 else 50

    gc.collect()
    run_stress_test(num_threads, requests_per)
