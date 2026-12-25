"""
Step 2. Bayesian attack / defence ratings for every club in Europe, on one common scale.

    goals_home ~ Poisson( exp( mu[c] + home + ATT[h] - DEF[a] ) )
    ATT[i] = league_att[country(i)] + a_i ,  a_i ~ Normal(0, sd_team)
    DEF[i] = league_def[country(i)] + d_i ,  d_i ~ Normal(0, sd_team)
    league effects ~ Normal(0, sd_league)

* Everyone's rating is estimated jointly, so a 7-2 against a weak side is worth what it should be:
  the opponent's weak defence explains most of it. European games tie the leagues together.
* Matches fade with age (half_life days). European games can carry extra weight (euro_w).
* `nb` > 0 swaps the Poisson for a negative binomial, so blowouts move ratings less than their goal count.
* Posterior: mode by Newton's method, uncertainty from the curvature (Laplace approximation).
"""
from dataclasses import dataclass
import numpy as np, pandas as pd
from scipy import sparse
from scipy.linalg import cho_factor, cho_solve


@dataclass(frozen=True)
class Hyper:
    half_life: float = 365.0
    window: int = 1100            # days of history used
    sd_team: float = 0.30
    sd_league: float = 0.50
    euro_w: float = 1.5
    nb: float = 0.0               # 0 = Poisson, else negative-binomial size parameter


class Ratings:
    def __init__(self, hist, asof, hp=Hyper(), extra=None):
        """hist: matches table; only games strictly before `asof` are used."""
        asof = pd.Timestamp(asof)
        d = hist[(hist.date < asof) & (hist.date >= asof - pd.Timedelta(days=hp.window))]
        if extra is not None:
            d = pd.concat([d, extra[extra.date < asof]], ignore_index=True)
        self.hp, self.asof = hp, asof
        team_c = dict(zip(d.home, d.hc)); team_c.update(zip(d.away, d.ac))
        self.teams = sorted(team_c); self.countries = sorted(set(team_c.values()))
        nt, nc = len(self.teams), len(self.countries)
        self.ti = {t: i for i, t in enumerate(self.teams)}; ci = {c: i for i, c in enumerate(self.countries)}
        self.nt, self.nc = nt, nc
        tc = np.array([ci[team_c[t]] for t in self.teams]); self.tc = tc
        h, a = d.home.map(self.ti).to_numpy(), d.away.map(self.ti).to_numpy()
        euro = d.euro.to_numpy(bool); hc = tc[h]
        home = np.where(d.neutral.to_numpy(bool), 0.0, 1.0)
        n = len(d)
        # parameter layout: a_i | d_i | league_att | league_def | mu_country | mu_euro | home_dom | home_euro
        self.o = dict(a=0, d=nt, la=2 * nt, ld=2 * nt + nc, mu=2 * nt + 2 * nc)
        P = 2 * nt + 3 * nc + 3; self.P = P
        self.i_mue, self.i_hd, self.i_he = P - 3, P - 2, P - 1
        mu_col = np.where(euro, self.i_mue, self.o["mu"] + hc)
        h_col = np.where(euro, self.i_he, self.i_hd)
        r = np.arange(n)
        def design(att, dfn, hv):
            rows = np.concatenate([r] * 6)
            cols = np.concatenate([att, nt + dfn, self.o["la"] + tc[att], self.o["ld"] + tc[dfn], mu_col, h_col])
            vals = np.concatenate([np.ones(n), -np.ones(n), np.ones(n), -np.ones(n), np.ones(n), hv])
            return sparse.csr_matrix((vals, (rows, cols)), shape=(n, P))
        # home edge is shared symmetrically: +h/2 for the host, -h/2 for the visitor
        X = sparse.vstack([design(h, a, home / 2), design(a, h, -home / 2)]).tocsr()
        y = np.concatenate([d.hg.to_numpy(float), d.ag.to_numpy(float)])
        age = (asof - d.date).dt.days.to_numpy(float)
        w = 0.5 ** (age / hp.half_life) * np.where(euro, hp.euro_w, 1.0)
        if "w" in d:
            w = w * d.w.fillna(1.0).to_numpy(float)
        w = np.concatenate([w, w])
        prec = np.empty(P); prec[:2 * nt] = hp.sd_team ** -2; prec[2 * nt:2 * nt + 2 * nc] = hp.sd_league ** -2
        prec[self.o["mu"]:] = 1.0 / 0.5 ** 2
        prior = np.zeros(P); prior[self.o["mu"]:self.i_hd] = 0.25; prior[self.i_hd:] = 0.25
        self._fit(X, y, w, prec, prior)
        self.n_eff = np.bincount(np.concatenate([h, a]), w, minlength=nt)

    def _fit(self, X, y, w, prec, prior):
        """Newton's method; the curvature is refactored only while steps are large, which is most of the cost."""
        k = self.hp.nb; b = prior.copy(); XT = X.T.tocsr(); step_max = np.inf
        for it in range(40):
            lam = np.exp(np.clip(X @ b, -5, 3))
            s = 1 / (1 + lam / k) if k else 1.0
            g = XT @ (w * (y - lam) * s) - prec * (b - prior)
            if it == 0 or step_max > 0.15:
                H = (XT @ sparse.diags(w * lam * s) @ X).toarray()
                H[np.diag_indices_from(H)] += prec
                cf = cho_factor(H, lower=True, overwrite_a=True, check_finite=False)
            step = cho_solve(cf, g, check_finite=False); b = b + step; step_max = np.abs(step).max()
            if step_max < 5e-4: break
        self.b, self.cf, self.iters = b, cf, it + 1

    # ---- read-outs
    def team_vec(self, t, kind):
        v = np.zeros(self.P); i = self.ti[t]
        v[self.o[kind] + i] = 1; v[self.o["la" if kind == "a" else "ld"] + self.tc[i]] = 1
        return v

    def table(self):
        b, nt = self.b, self.nt
        return pd.DataFrame(dict(team=self.teams, country=[self.countries[c] for c in self.tc],
                                 att=b[:nt] + b[self.o["la"] + self.tc], dfn=b[nt:2 * nt] + b[self.o["ld"] + self.tc],
                                 n_eff=self.n_eff)).set_index("team")

    def posterior(self, teams):
        """Mean and covariance of [ATT(teams), DEF(teams), mu_euro, home_euro]."""
        V = np.array([self.team_vec(t, "a") for t in teams] + [self.team_vec(t, "d") for t in teams]
                     + [np.eye(1, self.P, self.i_mue)[0], np.eye(1, self.P, self.i_he)[0]])
        return V @ self.b, V @ cho_solve(self.cf, V.T, check_finite=False)

    def predict(self, home, away, neutral=None):
        """Log goal rates for European matches; also returns components for later calibration."""
        T = self.table(); neutral = np.zeros(len(home)) if neutral is None else np.asarray(neutral, float)
        ah, dh = T.att.reindex(home).to_numpy(), T.dfn.reindex(home).to_numpy()
        aa, da = T.att.reindex(away).to_numpy(), T.dfn.reindex(away).to_numpy()
        mu, he = self.b[self.i_mue], self.b[self.i_he] * (1 - neutral)
        return pd.DataFrame(dict(lh=mu + he / 2 + ah - da, la=mu - he / 2 + aa - dh, ah=ah, dh=dh, aa=aa, da=da,
                                 mu=mu, he=he, neh=T.n_eff.reindex(home).to_numpy(), nea=T.n_eff.reindex(away).to_numpy()))
