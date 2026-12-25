import numpy as np

def risk(x, y):
    x, y = np.asarray(x, float), np.asarray(y, float)
    alpha = beta = vol = sharpe = sortino = ir = None
    if x.size >= 2 and y.size >= 2 and x.size == y.size:
        n = x.size
        mx, my = x.mean(), y.mean()
        vx = x.var(ddof=1)
        vy = y.var(ddof=1)
        cov = np.cov(x, y, ddof=1)[0, 1]
        if vy >= 1e-12:
            beta = cov / vy
            alpha = (mx - beta * my) * 252
        if np.sqrt(vx) >= 1e-12:
            vol = np.std(x, ddof=1) * np.sqrt(252)
            sharpe = mx / np.std(x, ddof=1) * np.sqrt(252)
        down = np.minimum(x, 0.0)
        dd = np.sqrt(np.mean(down ** 2))
        if dd >= 1e-12:
            sortino = mx / dd * np.sqrt(252)
        d = x - y
        sd = np.std(d, ddof=1)
        if sd >= 1e-12:
            ir = d.mean() / sd * np.sqrt(252)
    return dict(alpha=alpha, beta=beta, vol=vol, sharpe=sharpe, sortino=sortino, ir=ir)
