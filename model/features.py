"""
Match features for the tree models and for the Elo comparison, computed in date order so each row only knows the past.
Two rows per match: one for each side as the attacking team, target = goals scored.
"""
from collections import defaultdict, deque
from pathlib import Path
import numpy as np, pandas as pd
import workbook
ROOT = Path(__file__).resolve().parent.parent

SIDE = ["elo", "att", "dfn", "gf5", "ga5", "gf15", "ga15", "ppg5", "ppg15", "res5", "rest", "load21", "sotf", "sota", "n365"]
FEATS = [f"{s}_{x}" for s in ("t", "o") for x in SIDE] + ["elo_diff", "att_v_dfn", "is_home", "neutral", "euro", "level_t", "level_o", "level_diff", "month"]


def build(hist, shots=None, fixtures=None, views=()):
    """shots: optional dict (date, home, away) -> (home shots on target, away shots on target)."""
    # fixtures: games to predict. They come last and never update anything, so their features are frozen at the end of hist.
    # views: [(day, fixtures)], the same thing for several earlier days in one pass.
    d = hist.sort_values("date", kind="stable"); n_hist = len(d); quiet = set()
    for day, f in views:
        cut = (d.date < pd.Timestamp(day)).to_numpy() & (d.get("_view", pd.Series(0, d.index)).fillna(0).to_numpy() == 0)
        n = np.flatnonzero(cut)[-1] + 1; d = pd.concat([d.iloc[:n], f.assign(_view=1), d.iloc[n:]])
    if "_view" in d: quiet = set(np.flatnonzero(d.pop("_view").fillna(0).to_numpy())); n_hist = len(d)
    if fixtures is not None: d = pd.concat([d, fixtures])
    elo, att, dfn = {}, {}, {}
    level = defaultdict(lambda: 0.0)                         # country strength, learned from European games
    recent = defaultdict(lambda: deque(maxlen=15)); dates = defaultdict(lambda: deque(maxlen=70))
    sotf, sota = {}, {}
    K, LR, HOME_E, HG = 18.0, 0.045, 55.0, 0.12
    out = np.full((2 * len(d), len(FEATS)), np.nan, np.float32); y = np.empty(2 * len(d), np.int16)
    def side(t, c, day, ord_):
        r = recent[t]; q = dates[t]
        if r:
            a = np.array(r)
            l5 = a[-5:]
            f = [l5[:, 0].mean(), l5[:, 1].mean(), a[:, 0].mean(), a[:, 1].mean(), l5[:, 2].mean(), a[:, 2].mean(), l5[:, 3].mean()]
        else: f = [np.nan] * 7
        rest = ord_ - q[-1] if q else np.nan
        return [elo.get(t, 1500.0 + level[c]), att.get(t, 0.0) + level[c] / 800, dfn.get(t, 0.0) + level[c] / 800, *f, min(rest, 30) if q else np.nan,
                sum(ord_ - x <= 21 for x in q), sotf.get(t, np.nan), sota.get(t, np.nan), sum(ord_ - x <= 365 for x in q)]
    for i, r in enumerate(d.itertuples(index=False)):
        o = r.date.toordinal(); h, a = r.home, r.away
        sh, sa = side(h, r.hc, r.date, o), side(a, r.ac, r.date, o)
        nu = float(r.neutral); eu = float(r.euro); lv = (level[r.hc], level[r.ac])
        out[2 * i] = sh + sa + [sh[0] - sa[0], sh[1] - sa[2], 1.0 - nu, nu, eu, lv[0], lv[1], lv[0] - lv[1], r.date.month]
        out[2 * i + 1] = sa + sh + [sa[0] - sh[0], sa[1] - sh[2], 0.0, nu, eu, lv[1], lv[0], lv[1] - lv[0], r.date.month]
        y[2 * i], y[2 * i + 1] = r.hg, r.ag
        # ---- updates
        if i >= n_hist or i in quiet: continue
        eh, ea = sh[0], sa[0]
        exp = 1 / (1 + 10 ** (-(eh - ea + HOME_E * (1 - nu)) / 400)); res = 1.0 if r.hg > r.ag else 0.5 if r.hg == r.ag else 0.0
        delta = K * np.sqrt(max(abs(r.hg - r.ag), 1)) * (res - exp)
        elo[h], elo[a] = eh + delta, ea - delta
        if eu and r.hc != r.ac:                              # European result also moves the whole country a little
            level[r.hc] += 0.05 * delta; level[r.ac] -= 0.05 * delta
        lh = np.exp(np.clip(0.27 + HG * (1 - nu) + sh[1] - sa[2], -2, 1.8)); la = np.exp(np.clip(0.27 - HG * (1 - nu) + sa[1] - sh[2], -2, 1.8))
        eh_, ea_ = np.clip(r.hg - lh, -3, 3), np.clip(r.ag - la, -3, 3)
        att[h] = att.get(h, 0.0) + LR * eh_; dfn[a] = dfn.get(a, 0.0) - LR * eh_
        att[a] = att.get(a, 0.0) + LR * ea_; dfn[h] = dfn.get(h, 0.0) - LR * ea_
        ph = 3 if res == 1 else 1 if res == .5 else 0; pa = 3 if res == 0 else 1 if res == .5 else 0
        recent[h].append((r.hg, r.ag, ph, eh_ - ea_)); recent[a].append((r.ag, r.hg, pa, ea_ - eh_))
        dates[h].append(o); dates[a].append(o)
        s = shots.get((r.date, h, a)) if shots else None
        if s is not None:
            for t, f_, g_ in ((h, s[0], s[1]), (a, s[1], s[0])):
                sotf[t] = f_ if t not in sotf else .9 * sotf[t] + .1 * f_
                sota[t] = g_ if t not in sota else .9 * sota[t] + .1 * g_
    X = pd.DataFrame(out, columns=FEATS); X.insert(0, "row", np.repeat(d.index.to_numpy(), 2)); X["y"] = y
    X["date"] = np.repeat(d.date.to_numpy(), 2)
    return X


def main():
    X = build(workbook.matches(), workbook.shots()); (ROOT / "cache").mkdir(exist_ok=True)
    X.to_parquet(ROOT / "cache/features.parquet"); print(X.shape)


if __name__ == "__main__":
    main()
