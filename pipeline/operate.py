"""Step 2b: trip-level data for the operational views (data/derived/ops.json).
Each trip carries the five booking rules it breaks, its avoidable tCO2e and the employee who booked it.
Also the fixed-scope facts the narrative views quote: departure cities, transport modes and the root-cause test.
Every tCO2e figure is read from the source tables; nothing is modelled."""
import pandas as pd, numpy as np, json, os
from common import *
t = pd.read_pickle(os.path.join(TMP, 'tripx.pkl')).set_index('TripID').sort_index()
c = pd.read_pickle(os.path.join(TMP, 'cases.pkl')).set_index('TripID').sort_index()
l = pd.read_pickle(os.path.join(TMP, 'legs.pkl'))
assert (t.index == c.index).all() and t.index[0] == 1 and t.index[-1] == len(t)
D0 = pd.Timestamp('2023-11-01')

# ---- rule 5: long-haul budget per business unit. Budget = Jan-Jun 2024 monthly average of long-haul trips, minus 10%.
# A long-haul trip is over budget when it is booked after its unit has used that month's budget (booking order from ACTIVITIES).
CUT = 0.10
BASE_MO = list(range(1, 7))                                   # month index 1..6 = Jan..Jun 2024 (index 0 is Dec 2023)
lh = t[t.lh == 1].copy(); lh['book'] = lh.book.fillna(pd.Timestamp('2100-01-01'))
base = lh[lh.mo.isin(BASE_MO)].groupby('bi').size() / len(BASE_MO)
budget = (base * (1 - CUT)).round().astype(int)
lh = lh.sort_values('book'); lh['rank'] = lh.groupby(['bi', 'mo']).cumcount() + 1
over = lh[lh['rank'] > lh.bi.map(budget)].index
t['lhover'] = t.index.isin(over).astype(int)
# months that are only partly in the extract (Dec 2023, Dec 2024, 2025) never fill a budget, so the rule rarely fires there

# ---- the five rules
t['r1'] = t.oop                                               # lead time: flights 14 days, cars 7, trains 3
t['r2'] = (t.prem > 0).astype(int)                            # economy by default
t['r3'] = t.intflown                                          # internal meetings by video
t['r4'] = (t.corrlegs > 0).astype(int)                        # rail on corridors under 1,200 km
t['r5'] = t.lhover                                            # unit's long-haul budget
R5 = ['r1', 'r2', 'r3', 'r4', 'r5']
t['nrules'] = t[R5].sum(axis=1)
# avoidable tCO2e if the booking is changed to follow every rule it breaks: an internal trip held by video avoids the whole trip;
# otherwise economy on premium legs, then rail on corridor legs (same order as the Policy Impact engine)
t['avoid'] = np.where(t.r3 == 1, t.tot, t.cs + t.rs)
t['tier'] = np.select([t.nrules >= 3, t.nrules == 2, t.nrules == 1], [3, 2, 1], 0)

# ---- compact columns
# EmployeeNumber is 'M1xxx-M5xxx'; packed as (xxx, xxx) -> one int, unpacked in the app
ab = c.EmployeeNumber.str.extract(r'M(\d{4})-M(\d{4})').astype(int)
assert ab[0].between(1000, 1999).all() and ab[1].between(5000, 5999).all()
ei = (ab[0] - 1000) * 1000 + (ab[1] - 5000)
ROUTES = sorted(c.Route.unique()); PM = sorted(c.PrimaryMode.unique())
bits = [t[k] for k in R5] + [t.appr, t.lh, t.internal, (t.flegs > 0)]
flags = sum(b.astype(int).values * (1 << i) for i, b in enumerate(bits))
day = lambda s: ((s - D0).dt.total_seconds() // 86400).fillna(-1).astype(int)
bk = day(t.book); ahead = np.where(t.bl.notna(), t.bl.round(), -1).astype(int)   # days booked ahead, booking clock; -1 = no departure event
deci = lambda x: (x * 10).round().astype(int).values      # tenths of a kg, so trip sums reconcile with the cube to the tonne
cols = dict(e=ei.values, cell=t.cell.values, bk=bk.values, ah=ahead, kg=deci(t.tot), f=flags,
            cs=deci(t.cs), rs=deci(t.rs), rt=c.Route.map(ROUTES.index).values, pm=c.PrimaryMode.map(PM.index).values)
TR = {k: [int(x) for x in v] for k, v in cols.items()}
RTKM = {r: int(round(c[c.Route == r].Transportation_Distance_km.median())) for r in ROUTES}

# ---- fixed-scope facts for the narrative views
dep = c.groupby(['DepartureLocationCity', 'DepartureRegion']).agg(t=('Total_CO2e', 'sum'), n=('Total_CO2e', 'size')).reset_index().sort_values('t', ascending=False)
DEPCITY = [[r.DepartureLocationCity, r.DepartureRegion, round(r.t / 1000, 1), int(r.n)] for r in dep.itertuples()]
md = l.groupby('ModeFamily').agg(n=('Leg_CO2e', 'size'), kg=('Leg_CO2e', 'sum'), km=('distance_km', 'mean')).reset_index()
MODES = [[r.ModeFamily, int(r.n), round(r.kg / 1000, 1), round(r.kg / r.n), round(r.km)] for r in md.sort_values('n', ascending=False).itertuples()]
# root cause test 1: out-of-policy trips look heavier; is it the policy breach, or the route and seat they book?
c['oopf'] = (c.OutOfPolicy == 'Yes').astype(int)
raw = c.groupby('oopf').Total_CO2e.mean()
g = c.groupby(['Route', 'HighestCabinClass', 'oopf']).Total_CO2e.mean().unstack()
w = c[c.oopf == 1].groupby(['Route', 'HighestCabinClass']).size()
g = g.dropna(); w = w.reindex(g.index).fillna(0)
like = float(((g[1] - g[0]) * w).sum() / (g[0] * w).sum())
RC = dict(oopKg=round(float(raw[1])), okKg=round(float(raw[0])), rawGap=float(raw[1] / raw[0] - 1), likeGap=like,
          setAtBooking=float(t[t.nm2 == ''].tot.sum() / t.tot.sum()), approved=float(t.appr.mean()), oopApproved=float(t[t.oop == 1].appr.mean()))

# ---- adherence facts
ADH = dict(all4=float((t.score == 0).mean()), all5=float((t.nrules == 0).mean()), alerts=int((t.nrules > 0).sum()),
           tiers={int(k): int(v) for k, v in t.tier.value_counts().items()}, budget={int(k): int(v) for k, v in budget.items()}, cut=CUT)
out = dict(D0=str(D0.date()), ROUTES=ROUTES, RTKM=RTKM, PM=PM, TR=TR, DEPCITY=DEPCITY, MODES=MODES, RC=RC, ADH=ADH)
json.dump(out, open(os.path.join(OUT, 'ops.json'), 'w'), separators=(',', ':'), ensure_ascii=False)
print('ops.json KB', os.path.getsize(os.path.join(OUT, 'ops.json')) // 1024, '| employees', ei.nunique())
print('rules broken', {k: int(t[k].sum()) for k in R5}, '| alerts (1+ rule)', ADH['alerts'], '| tiers', ADH['tiers'])
print('follow all four (deck def)', ADH['all4'], '| pass all five rules', ADH['all5'])
print('root cause', RC); print('modes', MODES); print('top dep cities', DEPCITY[:5])
print('avoidable t', t.avoid.sum() / 1000, '| cs', t.cs.sum() / 1000, 'rs', t.rs.sum() / 1000, '| LH budget', budget.to_dict())
