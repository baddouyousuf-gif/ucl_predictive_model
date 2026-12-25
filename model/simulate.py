"""
Step 5. Monte Carlo of the league phase with UEFA's ten tiebreakers (Article 18), fully vectorised.

A League holds the played games; `run` plays the remaining fixtures n times and returns every
team's final position in every simulated season.
"""
import numpy as np, pandas as pd
import metrics as mt


class League:
    def __init__(self, teams, played, fixtures, coef=None, discipline=None):
        """played: DataFrame home, away, hg, ag. fixtures: home, away. discipline: points so far (lower is better)."""
        self.teams = list(teams); self.ix = {t: i for i, t in enumerate(self.teams)}
        self.p = (played.home.map(self.ix).to_numpy(), played.away.map(self.ix).to_numpy(),
                  played.hg.to_numpy(int), played.ag.to_numpy(int))
        self.f = (fixtures.home.map(self.ix).to_numpy(int), fixtures.away.map(self.ix).to_numpy(int))
        T = len(self.teams)
        self.coef = np.zeros(T) if coef is None else np.asarray(coef, float)
        self.disc = np.zeros(T) if discipline is None else np.asarray(discipline, float)
        self.opp = np.zeros((T, T))
        for h, a in list(zip(*self.p[:2])) + list(zip(*self.f)):
            self.opp[h, a] += 1; self.opp[a, h] += 1

    def _tally(self, h, a, hg, ag, n):
        """hg, ag: (n, games). Returns dict of (n, teams) totals."""
        T = len(self.teams); H = np.zeros((len(h), T)); H[np.arange(len(h)), h] = 1
        A = np.zeros((len(a), T)); A[np.arange(len(a)), a] = 1
        hg, ag = hg.astype(float), ag.astype(float)
        hw, dr, aw = (hg > ag) * 1.0, (hg == ag) * 1.0, (hg < ag) * 1.0
        return dict(pts=(3 * hw + dr) @ H + (3 * aw + dr) @ A, gd=(hg - ag) @ H + (ag - hg) @ A, gf=hg @ H + ag @ A,
                    agf=ag @ A, w=hw @ H + aw @ A, aw=aw @ A)

    def table(self, hg=None, ag=None, rng=None, final=True):
        """Combine played games with simulated scores of the remaining fixtures and rank."""
        n = 1 if hg is None else len(hg)
        t = self._tally(self.p[0], self.p[1], self.p[2][None], self.p[3][None], 1)
        if hg is not None:
            s = self._tally(*self.f, hg, ag, n)
            t = {k: t[k] + s[k] for k in t}
        keys = [t["pts"], t["gd"], t["gf"], t["agf"], t["w"], t["aw"]]
        if final:
            keys += [t["pts"] @ self.opp, t["gd"] @ self.opp, t["gf"] @ self.opp]
            d = np.broadcast_to(self.disc, t["pts"].shape)
            if hg is not None and rng is not None:       # cards still to come: about 2.1 disciplinary points a game
                d = d + rng.poisson(2.1 * np.bincount(np.concatenate(self.f), minlength=len(self.teams)), t["pts"].shape)
            keys += [-d, np.broadcast_to(self.coef, t["pts"].shape)]
        else:                                            # still level during the league phase: alphabetical
            a = np.empty(len(self.teams)); a[np.argsort(self.teams)] = np.arange(len(self.teams)); keys += [np.broadcast_to(-a, t["pts"].shape)]
        order = np.lexsort([-k for k in keys[::-1]], axis=1)
        pos = np.empty_like(order); np.put_along_axis(pos, order, np.arange(1, len(self.teams) + 1)[None], 1)
        return pos, t


def sample_scores(lh, la, rho, rng):
    """One score per (simulation, game) from Poisson margins with the Dixon-Coles low-score correction."""
    n, g = lh.shape
    x, y = rng.poisson(lh), rng.poisson(la)
    if rho:
        # rejection step: accept with probability proportional to tau
        cap = 1 + abs(rho) * max(lh.max(), la.max(), (lh * la).max(), 1)
        todo = np.ones((n, g), bool)
        while todo.any():
            i = np.nonzero(todo); l, m, a, b = lh[i], la[i], x[i], y[i]
            tau = np.ones(len(l))
            tau = np.where((a == 0) & (b == 0), 1 - l * m * rho, tau); tau = np.where((a == 0) & (b == 1), 1 + l * rho, tau)
            tau = np.where((a == 1) & (b == 0), 1 + m * rho, tau); tau = np.where((a == 1) & (b == 1), 1 - rho, tau)
            ok = rng.random(len(l)) * cap < tau
            bad = tuple(k[~ok] for k in i)
            todo[:] = False; todo[bad] = True
            x[bad] = rng.poisson(lh[bad]); y[bad] = rng.poisson(la[bad])
    return x, y


def run(league, lh, la, rho=0.0, seed=1):
    """lh, la: (sims, fixtures) goal rates, one row per posterior draw."""
    rng = np.random.default_rng(seed)
    hg, ag = sample_scores(np.asarray(lh), np.asarray(la), rho, rng)
    pos, t = league.table(hg, ag, rng)
    return pos, t, hg, ag


def summary(league, pos, t):
    T = len(league.teams)
    d = pd.DataFrame(dict(team=league.teams, top8=(pos <= 8).mean(0), top24=(pos <= 24).mean(0), playoff=((pos > 8) & (pos <= 24)).mean(0),
                          exp_pos=pos.mean(0), median_pos=np.median(pos, 0), lo=np.quantile(pos, .1, 0), hi=np.quantile(pos, .9, 0),
                          exp_pts=t["pts"].mean(0)))
    P = np.stack([(pos == k).mean(0) for k in range(1, T + 1)], 1)
    d["mode_pos"] = P.argmax(1) + 1; d["mode_p"] = P.max(1)
    return d.sort_values(["exp_pos"]).reset_index(drop=True), pd.DataFrame(P, index=league.teams, columns=range(1, T + 1))
