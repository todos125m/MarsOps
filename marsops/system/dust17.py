"""M17. Forecast daytime sol median optical depth at 880 nm, not electric power."""
from math import cos, isfinite, radians
from statistics import median

BINS = 24


def m16_background(ls_deg):
    """Same seasonal term as Environment._sample with no prescribed storm."""
    return .45 + .15*cos(radians(ls_deg - 251.))


def fit(training):
    """Estimate a robust seasonal curve from equally weighted observed sols."""
    bins = [[] for _ in range(BINS)]
    for _,ls,tau in training:
        if not isfinite(tau) or tau<0 or not isfinite(ls):
            raise ValueError('invalid observation')
        bins[int(ls%360/15)].append(tau)
    if not all(bins):
        raise ValueError('training missing seasonal coverage')
    return {'medians':list(map(median,bins))}


def seasonal(ls_deg, model):
    if not isfinite(ls_deg) or len(model['medians'])!=BINS:
        raise ValueError('invalid season')
    x = ((ls_deg-7.5)%360)/15
    i = int(x)
    v = model['medians']
    return v[i]+(x-i)*(v[(i+1)%BINS]-v[i])


def forecast(ls_deg, previous_tau, age_sols, model):
    """Use only target season and a strictly earlier observed sol, if present."""
    climatology = seasonal(ls_deg,model)
    if previous_tau is None and age_sols is None:
        return climatology
    if (type(age_sols) is not int or age_sols<1
            or type(previous_tau) not in (float,int) or not isfinite(previous_tau)
            or previous_tau<0 or not 0<model['half_life']<float('inf')):
        raise ValueError('invalid lag or model')
    w = 2.**(-age_sols/model['half_life'])
    return w*previous_tau + (1-w)*climatology

