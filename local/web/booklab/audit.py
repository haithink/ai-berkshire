import numpy as np


def audit(nav, cash, positions, flows, tol=0.02):
    """校验模拟账户：nav 为每日权益，cash/positions 为逐日可用现金/持仓市值，
    flows 为从第 2 天起的额外净现金变动（长度 n-1）。失败抛出含首个错误下标的 ValueError。"""
    nav = np.asarray(nav, dtype=float)
    cash = np.asarray(cash, dtype=float)
    positions = np.asarray(positions, dtype=float)
    flows = np.asarray(flows, dtype=float)

    for name, arr in (("nav", nav), ("cash", cash), ("positions", positions), ("flows", flows)):
        if arr.ndim != 1 or not np.isfinite(arr).all():
            raise ValueError(f"{name} 必须是一维数组")
    n = nav.size
    if cash.size != n or positions.size != n or flows.size != n - 1:
        raise ValueError("数组长度不一致：cash/positions 应与 nav 等长，flows 长度应为 n-1")

    for i in range(n):
        for name, arr in (("nav", nav), ("cash", cash), ("positions", positions)):
            v = arr[i]
            if not np.isfinite(v) or v < -tol:
                raise ValueError(f"第 {i} 天 {name} 非有限或为负：{v}")
        if abs(nav[i] - (cash[i] + positions[i])) > tol:
            raise ValueError(
                f"第 {i} 天权益恒等式不成立：nav={nav[i]}, cash+positions={cash[i] + positions[i]}"
            )

    for i in range(n - 1):
        expected = cash[i] + flows[i]
        if abs(cash[i + 1] - expected) > tol:
            raise ValueError(
                f"第 {i + 1} 天现金衔接不成立：cash={cash[i + 1]}, 期望={expected}"
            )
    return True


# 测试 1：合法账户
nav = [100.0, 102.0]
cash = [40.0, 42.0]
positions = [60.0, 60.0]
flows = [2.0]
assert audit(nav, cash, positions, flows) is True

# 测试 2：第 1 天权益恒等式被破坏（下标 1）
nav = [100.0, 105.0]
cash = [40.0, 42.0]
positions = [60.0, 60.0]
flows = [2.0]
try:
    audit(nav, cash, positions, flows)
    raise AssertionError("应抛出 ValueError")
except ValueError as e:
    assert "第 1 天" in str(e)
