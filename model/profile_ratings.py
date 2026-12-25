"""Fair team numbers: what a club does itself, with the opponent, the league, the venue and red cards taken out.

A raw average flatters clubs from weak leagues. Here every game splits into parts:

    number = average + Europe + venue + red cards + competition + (league + club) doing it + (league + club) allowing it

European games link the leagues to each other. Clubs with few games are pulled towards their league, and leagues with few
European games towards the average. How hard they are pulled is learned from the data. Every number comes with an error.
"""
import numpy as np, pandas as pd
from scipy.linalg import lapack
from scipy.sparse import csr_matrix


def invert(A):
    """Inverse of a symmetric positive matrix, by Cholesky (twice as fast as a general inverse)."""
    L, bad = lapack.dpotrf(A, lower=1)
    if bad: raise ValueError("matrix is not positive definite")
    C, _ = lapack.dpotri(L, lower=1); C = np.tril(C); return C + np.tril(C, -1).T


class Fit:
    """One metric. d has one row per club per game: team, opp, league, opp_league, comp, europe, venue (+.5 home, -.5 away,
    0 neutral), red (own minus opponent's), y, and optionally w (how much the row counts, 1 = an average game played today).
    start: the var and ve of an earlier fit of the same metric. With it, 8 rounds are enough."""

    def __init__(self, d, zero_sum=False, rounds=60, start=None):
        d = d.dropna(subset=["y"]).reset_index(drop=True); self.zero_sum = zero_sum
        if zero_sum: d = d[d.team < d.opp].reset_index(drop=True)            # both rows of a game say the same thing
        lg = pd.concat([d.set_index("team").league, d.set_index("opp").opp_league]); self.league = lg[~lg.index.duplicated()]
        self.teams = sorted(self.league.index); self.leagues = sorted(set(self.league)); self.comps = sorted(set(d.comp))
        self.centre = 50.0 if zero_sum else float(np.average(d.y, weights=d.get("w")))
        fixed = ["venue", "red"] if zero_sum else ["one", "europe", "venue", "red"]
        blocks = [("fixed", fixed), ("lg_for", self.leagues), ("for", self.teams)]
        if not zero_sum: blocks += [("comp", self.comps), ("lg_ag", self.leagues), ("ag", self.teams)]
        self.at, k = {}, 0
        for b, names in blocks: self.at[b] = {n: k + i for i, n in enumerate(names)}; k += len(names)
        self.k = k; n = len(d); r = np.arange(n); parts = []
        put = lambda b, col, v=1.0: parts.append((r, d[col].map(self.at[b]).to_numpy(), np.full(n, v)))
        for c in fixed: parts.append((r, np.full(n, self.at["fixed"][c]), np.ones(n) if c == "one" else d[c].to_numpy(float)))
        put("lg_for", "league"); put("for", "team")
        if zero_sum: put("lg_for", "opp_league", -1.0); put("for", "opp", -1.0)
        else: put("comp", "comp"); put("lg_ag", "opp_league"); put("ag", "opp")
        i, j, v = (np.concatenate(z) for z in zip(*parts)); X = csr_matrix((v, (i, j)), shape=(n, k))
        y = d.y.to_numpy(float) - self.centre; w = d.w.to_numpy(float) if "w" in d else np.ones(n); s = np.sqrt(np.average(y * y, weights=w)) or 1.0; y = y / s
        XtX, Xty, total = (X.T @ X.multiply(w[:, None]).tocsr()).toarray(), X.T @ (w * y), w.sum()
        var, ve = ({b: .1 for b, _ in blocks if b != "fixed"}, .5) if start is None else (dict(start[0]), start[1]); which = {b: list(self.at[b].values()) for b in var}
        for _ in range(rounds):
            pen = np.full(k, 1e-3)
            for b, i in which.items(): pen[i] = 1 / var[b]
            A = XtX / ve; A[np.arange(k), np.arange(k)] += pen; C = invert(A); b_ = C @ Xty / ve
            for b, i in which.items(): var[b] = max((b_[i] @ b_[i] + C[i, i].sum()) / len(i), 1e-5)
            ve = max(((w * (y - X @ b_) ** 2).sum() + (XtX * C).sum()) / total, 1e-4)
        self.b, self.C, self.s, self.ve, self.var, self.n = b_, C, s, ve, var, n

    def row(self, team, opp, europe=1.0, venue=0.0, comp=None):
        """Design row for one game. opp may be a list: the average over those opponents."""
        x = np.zeros(self.k); opps = [opp] if isinstance(opp, str) else list(opp)
        if not self.zero_sum: x[self.at["fixed"]["one"]] = 1; x[self.at["fixed"]["europe"]] = europe
        x[self.at["fixed"]["venue"]] = venue
        if comp in self.at.get("comp", {}): x[self.at["comp"][comp]] = 1
        for b, t, v in [("for", team, 1.0)] + [("for" if self.zero_sum else "ag", o, (-1.0 if self.zero_sum else 1.0) / len(opps)) for o in opps]:
            if t in self.at[b]: x[self.at[b][t]] += v; x[self.at["lg_" + b][self.league[t]]] += v
        return x

    def value(self, X):
        """Expected numbers and their standard errors for a stack of design rows."""
        X = np.atleast_2d(X); return self.centre + self.s * (X @ self.b), self.s * np.sqrt(np.einsum("ij,jk,ik->i", X, self.C, X))

    def noise(self): return self.s * np.sqrt(self.ve)                        # game to game spread


def profile(f, clubs):
    """Every club against the average of the other clubs, neutral ground: what it does (for) and what it allows (against)."""
    clubs = [c for c in clubs if c in f.league.index]; others = {c: [o for o in clubs if o != c] for c in clubs}
    v, e = f.value(np.array([f.row(c, others[c], comp=UCL) for c in clubs])); out = pd.DataFrame({"team": clubs, "for": v, "for_se": e})
    X = np.array([np.mean([f.row(o, c, comp=UCL) for o in others[c]], axis=0) for c in clubs]); out["against"], out["against_se"] = f.value(X)
    return out


UCL = "UCL"
