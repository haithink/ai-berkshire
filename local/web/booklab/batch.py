import time
import pandas as pd


def run_grid(names, run_one, save, progress, stress=True):
    names = list(names)
    total = len(names) * (2 if stress else 1)
    done = 0
    out = {}
    for name in names:
        out[name] = {}
        for kind, mult in [("base", 1)] + ([("stress", 2)] if stress else []):
            start = time.perf_counter()
            try:
                result = run_one(name, mult)
            except Exception as e:
                raise RuntimeError(f"run_one failed: name={name!r}, mult={mult}") from e
            try:
                save(name, mult, result)
            except Exception as e:
                raise RuntimeError(f"save failed: name={name!r}, mult={mult}") from e
            elapsed = time.perf_counter() - start
            done += 1
            progress(done, total, name, elapsed)
            out[name][kind] = result
    return out


def rolling(nav, windows=(252, 756, 1260)):
    nav = pd.Series(nav).astype(float)
    data = {}
    for w in windows:
        data[w] = (nav / nav.shift(w) - 1.0).rename(f"rolling_{w}")
    return pd.DataFrame(data, index=nav.index)
