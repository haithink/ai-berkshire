# -*- coding: utf-8 -*-
"""教学用组合调仓函数。"""


def rotation(held, exits, candidates, n, eq, gate=True):
    """
    日频轮动调仓。

    参数
    ----
    held : set/list
        当前持仓代码集合。
    exits : set/list
        待退出（需卖出）的代码集合。
    candidates : list
        已按优先级排好的新候选列表（去重后按序使用）。
    n : int
        最大持股数（正数）。
    eq : float
        权益金额，新开仓目标为 eq / n。
    gate : bool
        总开关，仅控制是否允许新开仓；关闭时仍执行退出。

    返回
    ----
    dict
        代码 -> 目标金额（退出为 0，新开为 eq / n）。
        先卖后买：退出释放的名额方可分配给新候选。
    """
    if n is None or n <= 0:
        raise ValueError("n must be a positive integer")
    if eq is None or eq < 0:
        raise ValueError("eq must be non-negative")

    held = set(held)
    exits = set(exits)
    # 只对实际持有的退出代码生效
    to_exit = held & exits
    remaining = held - to_exit

    target = {code: 0 for code in sorted(to_exit)}
    if not gate:
        return target

    slots = n - len(remaining)
    if slots <= 0:
        return target

    per = eq / n
    added = 0
    # 按优先级从候选池中开仓，同信号不重复开仓
    used = set(remaining) | to_exit
    for code in candidates:
        if added >= slots:
            break
        if code in used:
            continue
        used.add(code)
        target[code] = per
        added += 1

    return target


def rebalance(held, picks, eq, n, gate=True):
    """
    季度再平衡。

    参数
    ----
    held : dict
        代码 -> 当前市值。
    picks : list
        季度目标持仓列表（已按优先级排序）。
    eq : float
        权益金额，入选目标为 eq / n。
    n : int
        最大持股数（正数）。
    gate : bool
        总开关；关闭时只减不增（仅清仓落选者）。

    返回
    ----
    dict
        代码 -> 目标金额（落选清仓为 0，入选为 eq / n）。
    """
    if n is None or n <= 0:
        raise ValueError("n must be a positive integer")
    if eq is None or eq < 0:
        raise ValueError("eq must be non-negative")
    if not isinstance(held, dict):
        raise TypeError("held must be a dict of code -> market value")

    # 去重且保持优先级，最多取 n 个
    selected = []
    seen = set()
    for code in picks:
        if code in seen:
            continue
        seen.add(code)
        selected.append(code)
        if len(selected) >= n:
            break

    selected_set = set(selected)
    target = {}

    # 落选清仓（包括当前持有但未入选的）
    for code in held:
        if code not in selected_set:
            target[code] = 0

    if not gate:
        # 关闭开关只减不增：不给出增持目标
        return target

    per = eq / n
    for code in selected:
        target[code] = per
    return target


def _test_rotation():
    held = {"A", "B"}
    exits = {"B"}
    candidates = ["C", "A", "D"]
    out = rotation(held, exits, candidates, n=2, eq=100.0, gate=True)
    assert out == {"B": 0, "C": 50.0}, out

    # gate 关闭：只卖不买
    out2 = rotation(held, exits, candidates, n=2, eq=100.0, gate=False)
    assert out2 == {"B": 0}, out2

    # 名额已满：无新开
    out3 = rotation({"A", "B"}, set(), ["C"], n=2, eq=100.0)
    assert out3 == {}, out3

    # 同信号不重复开仓：A 已持有不会被重复加入
    out4 = rotation({"A"}, set(), ["A", "B", "B", "C"], n=3, eq=90.0)
    assert out4 == {"B": 30.0, "C": 30.0}, out4
    print("rotation tests passed")


def _test_rebalance():
    held = {"A": 60.0, "B": 40.0}
    picks = ["A", "C", "D"]
    out = rebalance(held, picks, eq=100.0, n=2, gate=True)
    # 最多取 2 个：A、C；B 落选清仓
    assert out == {"B": 0, "A": 50.0, "C": 50.0}, out

    out2 = rebalance(held, picks, eq=100.0, n=2, gate=False)
    assert out2 == {"B": 0}, out2
    print("rebalance tests passed")


if __name__ == "__main__":
    _test_rotation()
    _test_rebalance()
    print("all tests passed")
