"""
商品组合求解模块
根据重量变化反推最可能的商品组合和数量

内存优化说明：
- 限制结果集最大数量，防止组合爆炸
- 使用迭代替代部分递归减少栈帧
- 显式释放中间对象
"""

import gc
import numpy as np
from config import ALGORITHM_CONFIG

MAX_RESULTS = 100


def calculate_weight_combinations(products, target_weight, tolerance=None, max_depth=None):
    """
    计算可能的商品组合
    使用深度优先搜索+剪枝策略，找到重量匹配的商品组合

    Args:
        products: 商品列表，每项包含 id, name, weight_g
        target_weight: 目标重量变化（负为取出，正为放入）
        tolerance: 重量容差（克）
        max_depth: 最大商品数量

    Returns:
        按置信度排序的组合列表（最多 MAX_RESULTS 个）
    """
    if tolerance is None:
        tolerance = ALGORITHM_CONFIG["weight_tolerance_g"]
    if max_depth is None:
        max_depth = ALGORITHM_CONFIG["combination_max_depth"]

    abs_target = abs(target_weight)
    if abs_target < tolerance:
        return []

    valid_products = [p for p in products if p["weight_g"] > 0]
    valid_products.sort(key=lambda x: x["weight_g"], reverse=True)

    results = []
    result_count = 0

    def dfs(index, current_weight, current_combo, remaining_depth):
        nonlocal result_count
        if result_count >= MAX_RESULTS:
            return

        if abs(current_weight - abs_target) <= tolerance:
            confidence = 1.0 - abs(current_weight - abs_target) / max(tolerance * 2, abs_target)
            combo_items = []
            for pid, pname, pw, qty in current_combo:
                if qty > 0:
                    combo_items.append({
                        "product_id": pid,
                        "product_name": pname,
                        "quantity": qty,
                        "weight_g": pw * qty,
                    })
            results.append({
                "total_weight": current_weight,
                "items": combo_items,
                "confidence": max(0.0, min(1.0, confidence)),
                "error_g": abs(current_weight - abs_target),
            })
            result_count += 1
            return

        if remaining_depth <= 0 or index >= len(valid_products):
            return

        if current_weight - abs_target > tolerance:
            return

        product = valid_products[index]
        p_weight = product["weight_g"]
        max_qty = min(
            remaining_depth,
            int((abs_target + tolerance - current_weight) / p_weight) + 1
        )

        for qty in range(max_qty, -1, -1):
            if result_count >= MAX_RESULTS:
                break
            new_weight = current_weight + qty * p_weight
            if new_weight > abs_target + tolerance:
                continue
            new_combo = current_combo + [(product["id"], product["name"], p_weight, qty)]
            dfs(index + 1, new_weight, new_combo, remaining_depth - qty)
            del new_combo

    dfs(0, 0.0, [], max_depth)

    results.sort(key=lambda x: (-x["confidence"], len(x["items"])))

    del valid_products
    gc.collect()

    return results


def solve_weight_change(products, weight_delta, tolerance=None, max_depth=None):
    """
    求解重量变化对应的商品变化
    支持取出（负变化）和放入（正变化）

    Returns:
        {
            "action": "take" | "put",
            "weight_delta": 原始重量变化,
            "best_combination": 最优组合,
            "alternatives": 备选组合列表,
            "total_combinations": 总组合数
        }
    """
    if tolerance is None:
        tolerance = ALGORITHM_CONFIG["weight_tolerance_g"]
    if max_depth is None:
        max_depth = ALGORITHM_CONFIG["combination_max_depth"]

    action = "take" if weight_delta < 0 else "put"

    combinations = calculate_weight_combinations(products, weight_delta, tolerance, max_depth)

    best = combinations[0] if combinations else None
    alternatives = combinations[1:5] if len(combinations) > 1 else []
    total = len(combinations)

    result = {
        "action": action,
        "weight_delta": weight_delta,
        "best_combination": best,
        "alternatives": alternatives,
        "total_combinations": total,
    }

    del combinations
    gc.collect()

    return result


def detect_multi_item_pickup(products, weight_series, time_series=None, tolerance=None):
    """
    多件商品同时拿取检测
    通过分析重量曲线的变化模式，判断是否多件商品被同时拿取

    Args:
        products: 商品列表
        weight_series: 重量时间序列
        time_series: 时间序列（可选）
        tolerance: 容差

    Returns:
        检测结果，包含可能的多件拿取情况
    """
    if tolerance is None:
        tolerance = ALGORITHM_CONFIG["weight_tolerance_g"]

    from .filtering import multi_stage_filter

    filtered = multi_stage_filter(weight_series)
    total_delta = float(filtered[-1] - filtered[0])

    if abs(total_delta) < tolerance:
        del filtered
        return {
            "is_multi_item": False,
            "item_count": 0,
            "total_delta": total_delta,
            "transitions": [],
        }

    diff = np.diff(filtered)
    threshold = float(np.std(diff) * 2 + tolerance / len(filtered) * 10)

    transitions = []
    in_transition = False
    transition_start = 0

    for i in range(len(diff)):
        if abs(diff[i]) > threshold and not in_transition:
            in_transition = True
            transition_start = i
        elif abs(diff[i]) < threshold and in_transition:
            in_transition = False
            transition_delta = float(filtered[i] - filtered[transition_start])
            transitions.append({
                "start_index": transition_start,
                "end_index": i,
                "delta_weight": transition_delta,
            })

    if len(transitions) == 0:
        transitions.append({
            "start_index": 0,
            "end_index": len(filtered) - 1,
            "delta_weight": total_delta,
        })

    item_count = len(transitions)
    is_multi = item_count > 1

    del filtered, diff
    gc.collect()

    return {
        "is_multi_item": is_multi,
        "item_count": item_count,
        "total_delta": total_delta,
        "transitions": transitions,
    }


def resolve_ambiguity(combinations, sensor_noise_std=1.0):
    """
    组合歧义消解
    当多个组合重量接近时，使用概率模型选择最可能的一个

    基于奥卡姆剃刀原则：商品种类越少、数量越少的组合越可能
    """
    if not combinations:
        return None

    best_score = -1.0
    best_combo = None

    for combo in combinations:
        weight_score = combo["confidence"]

        item_count = sum(item["quantity"] for item in combo["items"])
        sku_count = len(combo["items"])

        simplicity_penalty = 1.0 - 0.05 * sku_count - 0.02 * item_count
        simplicity_penalty = max(0.5, simplicity_penalty)

        final_score = weight_score * 0.7 + simplicity_penalty * 0.3

        if final_score > best_score:
            best_score = final_score
            best_combo = combo

    return best_combo
