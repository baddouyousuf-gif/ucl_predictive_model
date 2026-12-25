"""Shared forecasting engine: goal rates for any set of European fixtures, as known on a given day."""
import sys
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).parent))
from ratings import Ratings, Hyper
import chances as C, style_history, workbook
ROOT = Path(__file__).resolve().parent.parent
_s = workbook.settings()
HP = Hyper(half_life=_s["half_life_days"], sd_team=_s["sd_team"], sd_league=_s["sd_league"], euro_w=_s["euro_weight"])


def history(): return workbook.matches()
def ids(): return workbook.ids()


def as_fixtures(df, hist, start=10_000_000):
    """df: date, home, away (club identifiers). Adds the columns the feature builder needs."""
    c = dict(zip(hist.home, hist.hc)); c.update(zip(hist.away, hist.ac))
    f = pd.DataFrame(dict(date=pd.to_datetime(df.date), comp="UCL", hc=df.home.map(c), ac=df.away.map(c), home=df.home,
                          away=df.away, hg=0, ag=0, stage="", euro=True, neutral=False))
    f.index = np.arange(start, start + len(f)); return f


def predict(hist, chances, asof, fx, p):
    """Log goal rates for fixtures fx from what was known before day asof. p: weights from chances.py. chances: style_history.games()."""
    R = Ratings(hist, asof, HP); r = R.predict(fx.home, fx.away, fx.neutral); lg = chances[chances.europe == 0].groupby("team").comp.last(); n = len(fx)
    side = lambda me, you, eta, v: pd.DataFrame(dict(match_id=range(n), team=fx[me].to_numpy(), opp=fx[you].to_numpy(), eta=eta.to_numpy(), venue=np.where(fx.neutral, 0, v), europe=1.0, comp="UCL"))
    x = pd.concat([side("home", "away", r.lh, .5), side("away", "home", r.la, -.5)], ignore_index=True)
    for c, k in (("league", "team"), ("opp_league", "opp")): x[c] = x[k].map(lg).fillna("other league")
    x = style_history.outlook(chances, asof, x); e = C.inputs(x, p) @ np.array(p["b"]); lh, la = C.widen(e[:n], e[n:], p["stretch"]); return lh, la, R, x


def draws(R, teams, fx, n, seed=0):
    """Uncertainty in team strength: correlated log-rate errors for each fixture, mean zero on the goal scale."""
    m, C = R.posterior(teams); k = len(teams); ix = {t: i for i, t in enumerate(teams)}
    L = np.linalg.cholesky(C + 1e-10 * np.eye(len(C))); z = np.random.default_rng(seed).standard_normal((n, len(C))) @ L.T
    h, a = fx.home.map(ix).to_numpy(), fx.away.map(ix).to_numpy()
    dh = z[:, h] - z[:, k + a]; da = z[:, a] - z[:, k + h]
    return dh - dh.var(0) / 2, da - da.var(0) / 2
