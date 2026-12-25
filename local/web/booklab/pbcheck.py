import math


def summarize(rows):
    seen = set()
    total_mc = []
    valid_mc = []
    pb_terms = []
    for row in rows:
        code, mc, pb = row
        if code in seen:
            raise ValueError("duplicate code")
        seen.add(code)
        if not isinstance(mc, (int, float)) or isinstance(mc, bool) or not math.isfinite(mc) or mc <= 0:
            raise ValueError("invalid mc")
        total_mc.append(mc)
        if isinstance(pb, (int, float)) and not isinstance(pb, bool) and math.isfinite(pb) and pb != 0:
            valid_mc.append(mc)
            pb_terms.append(mc / pb)
    total = math.fsum(total_mc)
    valid = math.fsum(valid_mc)
    coverage = valid / total if total else 0.0
    denom = math.fsum(pb_terms)
    overall = None
    if coverage >= 0.99 and denom > 0:
        overall = valid / denom
    return (coverage, overall)


# 边界测试
assert summarize(iter([])) == (0.0, None)                      # 空输入
assert summarize([("A", 100, -2)]) == (1.0, None)              # 负pb计入
assert summarize([("A", 100, 0), ("B", 1, 2)])[0] == 1/101       # pb=0排除但计总市值
c, p = summarize([("A", 100, float("inf")), ("B", 1, 1)])
assert c < 0.99 and p is None                                   # pb非有限
c, p = summarize([("A", 100, 2), ("B", 100, 0)])                # 覆盖恰好50%
assert c == 0.5 and p is None
for bad in ([("A", 0, 1)], [("A", float("nan"), 1)], [("A", 1, 1), ("A", 2, 1)]):
    try:
        summarize(bad)
        raise AssertionError("expected ValueError")
    except ValueError:
        pass
