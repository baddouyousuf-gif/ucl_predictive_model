"""Scoring rules shared by the backtests."""
import numpy as np
from scipy.stats import poisson
G = np.arange(13)

def dc_tau(M, lh, la, rho):
    """Dixon-Coles low-score correction (0-0, 1-0, 0-1, 1-1)."""
    if rho:
        M = M.copy()
        M[:, 0, 0] *= 1 - lh * la * rho; M[:, 0, 1] *= 1 + lh * rho
        M[:, 1, 0] *= 1 + la * rho; M[:, 1, 1] *= 1 - rho
    return M

def grid(lh, la, rho=0.0):
    M = poisson.pmf(G[None, :], np.asarray(lh)[:, None])[:, :, None] * poisson.pmf(G[None, :], np.asarray(la)[:, None])[:, None, :]
    M = dc_tau(M, np.asarray(lh), np.asarray(la), rho)
    return M / M.sum((1, 2), keepdims=True)

def wdl(lh, la, rho=0.0):
    M = grid(lh, la, rho)
    i, j = np.tril_indices(13, -1)
    return np.c_[M[:, i, j].sum(1), M[:, G, G].sum(1), M[:, j, i].sum(1)]

def outcome(hg, ag):
    hg, ag = np.asarray(hg), np.asarray(ag)
    return np.where(hg > ag, 0, np.where(hg == ag, 1, 2))

def scores(P, hg, ag):
    y = outcome(hg, ag); Y = np.eye(3)[y]
    return dict(logloss=-np.log(P[np.arange(len(y)), y]).mean(), brier=((P - Y) ** 2).sum(1).mean(),
                rps=((P.cumsum(1) - Y.cumsum(1))[:, :2] ** 2).sum(1).mean() / 2, acc=(P.argmax(1) == y).mean())

def goal_ll(lh, la, hg, ag):
    return -(poisson.logpmf(hg, lh) + poisson.logpmf(ag, la)).mean()
