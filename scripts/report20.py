"""Report M20 on matched historical, unseen and continuous stress missions."""
import json
from pathlib import Path
from math import fsum

from scripts.report18 import (DRAWS, EPS, GAPS, SEED, bootstrap, deltas, status,
                              summarize as compare, write_csv)

ROOT = Path('evidence/adaptive20')
HISTORY = ('replay','fresh','holdout','independent')
COHORTS = (*HISTORY,'unseen','extended')
MAIN = ('historical','unseen','extended')
POLICIES = {'base':'M13','m17':'M17','m18':'M18','m19':'M19','m20':'M20'}
REFERENCE_COSTS = dict(zip(HISTORY,(22,29,30,14)))


def summarize(rows):
    """Shift comparators only for the shared M18 bookkeeping functions."""
    prior = compare(rows,detailed=False)
    shifted = [dict(r,m17=r['m19'],m18=r['m20']) for r in rows]
    result = compare(shifted,detailed=False)
    result['m19'] = result.pop('m17')
    result['m20'] = result.pop('m18')
    for k in ('m17','m18'):
        result[k] = prior[k]
        result['vs_'+k] = deltas(rows,k,'m20')
    result['vs_m13'] = deltas(rows,'base','m20')
    result['bootstrap'] = bootstrap(shifted)
    regressions = {}
    for ref in ('m17','m18','m19'):
        gap = result['paired' if ref=='m19' else 'vs_'+ref]['unmet']
        worse = gap['increases']
        regressions[ref] = dict(worse=gap['worse'], better=gap['better'], ties=gap['ties'],
                                 total_excess=fsum(worse.values()), worst_excess=max(worse.values(),default=0.))
    result['regressions'] = regressions
    result['late_events'] = sum(r['onset'] is not None and r['onset']>=24 for r in rows)
    if any('plain' in r for r in rows):
        plain = compare([dict(r,m17=r['m19'],m18=r['plain']) for r in rows],detailed=False)
        result['plain'] = dict(plain['m18'],higher_vs_m19=plain['paired']['unmet']['worse'])
        result['vs_plain'] = deltas(rows,'plain','m20')
        result['lighting'] = dict(shifted_jobs=sum(r['m20']['shifted']>0 for r in rows),
                                  shifted=fsum(r['m20']['shifted'] for r in rows),
                                  deferred=fsum(r['m20']['deferred'] for r in rows))
    result['costly']['initial_ids'] = sorted(result['costly']['removed']+result['costly']['persistent'])
    return result


def verify_history(groups, archive):
    """Check the historical M19 comparator is the archived open-ended option."""
    for group, n in REFERENCE_COSTS.items():
        rows = groups[group]
        if len(rows)!=600 or sum(status(x['base'],x['m19'])=='worse' for x in rows)!=n:
            raise ValueError(f'{group}: expected 600 rows and {n} costly M19 missions')
        path = archive/f'{group}.json'
        if path.exists():
            old = {r['key']:r for r in json.loads(path.read_text(encoding='utf-8-sig'))}
            if set(old)!={r['key'] for r in rows}:
                raise ValueError(f'{group}: archived keys differ')
            for r in rows:
                ref = old[r['key']]
                for label in ('base','m17','m18','m19'):
                    source = ref['open_risk' if label=='m19' else label]
                    if any(abs(r[label][k]-source[k])>EPS for k in GAPS):
                        raise ValueError(f"{r['key']}: archive mismatch for {label}")


def case_rows(groups):
    for group,rows in groups.items():
        for r in rows:
            a,b = (status(r['base'],r[k])=='worse' for k in ('m19','m20'))
            out = dict(cohort=group,key=r['key'],days=r['days'],onset=r['onset'],
                       original_95=int(a and group in HISTORY),
                       costly_transition=('persistent' if b else 'removed') if a else ('introduced' if b else 'neither'),
                       changed_hours=len(r['changes']),joint_vs_m19=status(r['m19'],r['m20']))
            for label,title in POLICIES.items():
                out[title+'_vs_M13'] = status(r['base'],r[label])
                out.update({title+'_'+k:r[label][k] for k in GAPS})
            for ref in ('m17','m18','m19'):
                d = r['m20']['unmet']-r[ref]['unmet']
                out['critical_delta_vs_'+ref] = d
                out['critical_worse_vs_'+ref] = int(d>EPS)
            out['flex_delta_vs_m19'] = r['m20']['flex_gap']-r['m19']['flex_gap']
            if 'plain' in r:
                out.update(plain_vs_M13=status(r['base'],r['plain']),
                           plain_critical_worse_vs_m19=int(r['plain']['unmet']-r['m19']['unmet']>EPS),
                           plain_unmet=r['plain']['unmet'],plain_flex_gap=r['plain']['flex_gap'],
                           shifted_kwh=r['m20']['shifted'],deferred_kwh=r['m20']['deferred'],
                           late_event=int(r['onset'] is not None and r['onset']>=24))
            yield out


def markdown(results):
    c = results['historical']['costly']
    lines = ['# M20 paired simulation results','',
        f"Of the {c['before']} historical missions classified as costly under M19, "
        f"{len(c['removed'])} left that category and {len(c['persistent'])} remained. "
        f"M20 introduced {len(c['introduced'])} other costly missions, bringing the total to {c['after']}.",
        '', 'M19 uses its open-ended default throughout. Historical combines replay, fresh, holdout and independent. '
        'These four names refer to earlier experiments. Unseen tests new standard missions. Extended tests 48 hours of continuous post-repair stress separately.',
        '', '## Costly missions against M13','',
        '| Cohort | Missions | M19 | Removed | Persistent | Introduced | M20 |',
        '|---|---:|---:|---:|---:|---:|---:|']
    for group in (*HISTORY,*MAIN):
        s = results[group]
        c = s['costly']
        lines.append(f"| {group} | {s['n']} | {c['before']} | {len(c['removed'])} | "
                     f"{len(c['persistent'])} | {len(c['introduced'])} | {c['after']} |")
    lines += ['', 'A mission is costly when at least one of six gaps exceeds M13 and none improves, '
              'with tolerance 1e-8. The six gaps cover critical power, flexible loads, oxygen, water, food '
              'and scrubber loss hours. A trade-off can leave this category while still worsening a particular outcome.',
              '', '## Critical and flexible energy','',
              'Energy is in kWh. Cases count missions with a positive critical shortfall above tolerance. '
              'CVaR90 averages the worst 10% of shortfalls by empirical mass.',
              '', '| Cohort | Policy | Costly | Critical cases | Critical total | Worst | CVaR90 | Flexible gap |',
              '|---|---|---:|---:|---:|---:|---:|---:|']
    for group in MAIN:
        for k,title in POLICIES.items():
            s = results[group][k]
            lines.append(f"| {group} | {title} | {s['costly']} | {s['critical_count']} | "
                         f"{s['unmet']:.3f} | {s['worst']:.3f} | {s['cvar90']:.3f} | {s['flex_gap']:.3f} |")
    if 'plain' in results['historical']:
        stress = results['extended']
        lines += ['', '## Lighting ablation','',
                  'Both variants use the same M20 controller. Plain disables lighting rescheduling. '
                  'Deferred energy counts postponed lighting requests. Shifted energy counts delivery at a later time. '
                  'The two amounts overlap and should not be added.',
                  '', '| Cohort | Plain costly | Plain critical higher vs M19 | Plain critical kWh | Plain flexible gap | M20 flexible gap | Missions with shifted lighting | Deferred kWh | Shifted kWh |',
                  '|---|---:|---:|---:|---:|---:|---:|---:|---:|']
        for name in MAIN:
            s = results[name]
            a,l = s['plain'],s['lighting']
            lines.append(f"| {name} | {a['costly']} | {a['higher_vs_m19']} | {a['unmet']:.3f} | "
                         f"{a['flex_gap']:.3f} | {s['m20']['flex_gap']:.3f} | {l['shifted_jobs']} | "
                         f"{l['deferred']:.3f} | {l['shifted']:.3f} |")
        lines += ['', f"Extended had {stress['late_events']} late repeat failures out of {stress['events']} repeat failures "
                  "across the 48-hour window. Late means onset at hour 24 or later after repair. "
                  "Command changes compare only farm, extraction and recovery fractions. "
                  "They exclude the delivery of shifted lighting energy."]
    lines += ['', '## Per-mission changes in critical shortfall','',
              'Excess counts only increases under M20. Improvements on other missions do not offset those increases.',
              '', '| Cohort | Reference | Lower | Tied | Higher | Sum of increases | Largest increase |',
              '|---|---|---:|---:|---:|---:|---:|']
    for group in MAIN:
        for label,r in results[group]['regressions'].items():
            lines.append(f"| {group} | {label.upper()} | {r['better']} | {r['ties']} | {r['worse']} | "
                         f"{r['total_excess']:.3f} | {r['worst_excess']:.3f} |")
    lines += ['', '## M20 minus M19','',
              'Negative changes mean smaller gaps or fewer costly missions. Brackets show 95% paired bootstrap intervals.',
              '', '| Cohort | Missions with changed commands | Critical change | Flexible change | Costly change |',
              '|---|---:|---:|---:|---:|']
    for group in MAIN:
        s = results[group]
        cells = []
        for k in ('unmet','flex_gap','costly'):
            delta = s['m20'][k]-s['m19'][k]
            low,high = s['bootstrap'][k]
            fmt = '+.0f' if k=='costly' else '+.3f'
            cells.append(f'{delta:{fmt}} [{low:{fmt}}, {high:{fmt}}]')
        lines.append(f"| {group} | {s['changed']} | "+' | '.join(cells)+' |')
    lines += ['', f'Each of {DRAWS:,} draws resamples paired missions within each horizon using seed {SEED}. '
              'The intervals describe sampling uncertainty under the simulation. They exclude model error. '
              'A sample with zero regressions cannot establish operational safety.',
              '', '[All missions and regression flags](cases.csv) · [Detailed results and affected IDs](summary.json)']
    return '\n'.join(lines)+'\n'


def build(root=ROOT):
    groups = {k:json.loads((root/f'{k}.json').read_text(encoding='utf-8-sig')) for k in COHORTS}
    verify_history(groups,root.parent/'adaptive19')
    if any(len(v)!=600 for v in groups.values()):
        raise ValueError('expected 600 missions per cohort')
    keys = [r['key'] for rows in groups.values() for r in rows]
    if len(set(keys))!=len(keys):
        raise ValueError('mission ID overlap')
    results = {k:summarize(v) for k,v in groups.items()}
    results['historical'] = summarize([r for k in HISTORY for r in groups[k]])
    (root/'summary.json').write_text(json.dumps(results,indent=2,allow_nan=False),encoding='utf8')
    write_csv(root/'cases.csv',case_rows(groups))
    (root/'report.md').write_text(markdown(results),encoding='utf8')
    return results


if __name__=='__main__':
    data = build()
    for name in MAIN:
        s = data[name]
        print(name,s['n'],s['m19']['costly'],s['m20']['costly'],s['regressions'])


