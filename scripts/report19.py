"""Matched M19 reporting. Keep reused scenarios separate from the independent cohort."""
import json
from pathlib import Path

from scripts.report18 import (COHORTS as HISTORICAL, DRAWS, EPS, GAPS, SEED,
                              bootstrap, deltas, status, summarize as compare,
                              transition, write_csv)

ROOT = Path('evidence/adaptive19')
COHORTS = (*HISTORICAL,'independent')
POLICIES = {'base':'M13','m17':'M17','m18':'M18','m19':'M19'}


def summarize(rows):
    """Reuse the M18 six-gap definitions with a one-step shift in comparators."""
    original = compare(rows, detailed=False)
    shifted = [dict(r,m17=r['m18'],m18=r['m19']) for r in rows]
    current = compare(shifted, detailed=False)
    current['m19'] = current.pop('m18')
    current['m18'] = current.pop('m17')
    current['m17'] = original['m17']
    vs17 = current['vs_m17'] = deltas(rows,'m17','m19')
    old = set(original['paired']['unmet']['increases'])
    new = set(vs17['unmet']['increases'])
    change = transition(old,new)
    change['resolved'] = change.pop('removed')
    change['new'] = change.pop('introduced')
    current['critical_vs_m17'] = change
    current['vs_m13'] = deltas(rows,'base','m19')
    current['bootstrap'] = bootstrap(shifted)
    if all('open_risk' in r for r in rows):
        open_rows = [dict(r,m17=r['m18'],m18=r['open_risk']) for r in rows]
        current['open_risk'] = compare(open_rows,detailed=False)['m18']
        current['open_risk']['higher_vs_m17'] = deltas(rows,'m17','open_risk')['unmet']['worse']
        current['open_risk']['higher_vs_m18'] = deltas(rows,'m18','open_risk')['unmet']['worse']
        current['open_risk']['bootstrap'] = bootstrap(open_rows)
    return current


def case_rows(groups):
    for cohort,rows in groups.items():
        for r in rows:
            a,b,c = (r[k]['unmet'] for k in ('m17','m18','m19'))
            prior,now = b-a>EPS,c-a>EPS
            state = ('persistent' if now else 'resolved') if prior else ('new' if now else 'neither')
            out = dict(cohort=cohort, key=r['key'],days=r['days'],onset=r['onset'],
                       changes=len(r['changes']),critical_vs_m17=state,
                       original_20=int(cohort in HISTORICAL and prior),
                       critical_worse_vs_m18=int(c-b>EPS),
                       joint_vs_m18=status(r['m18'],r['m19']))
            for label,title in POLICIES.items():
                out[title+'_vs_M13'] = status(r['base'],r[label])
                out.update({title+'_'+k:r[label][k] for k in GAPS})
            for label in ('m17','m18'):
                out.update({f'delta_vs_{label}_{k}':r['m19'][k]-r[label][k] for k in GAPS})
            if 'open_risk' in r:
                out['open_vs_M13'] = status(r['base'],r['open_risk'])
                out.update({'open_'+k:r['open_risk'][k] for k in GAPS})
            yield out


def markdown(results):
    past = results['historical']['critical_vs_m17']
    lines = ['# M19 paired simulation results','',
        f"Of {past['before']} historical missions where M18 increased critical shortfall against M17, "
        f"{len(past['resolved'])} recovered to M17 or better and {len(past['persistent'])} still exceeded M17. "
        f"M19 introduced {len(past['new'])} increases on other historical missions.",
        '', 'Historical pools replay, fresh and holdout. Those three cohorts were used previously. '
        'Only the independent cohort uses new missions. The historical total and its component rows overlap.',
        '', '## Critical shortfall against M17','',
        '| Cohort | Missions | Higher under M18 | Resolved | Persistent | New under M19 | Higher under M19 |',
        '|---|---:|---:|---:|---:|---:|---:|']
    for name,s in results.items():
        v = s['critical_vs_m17']
        lines.append(f"| {name} | {s['n']} | {v['before']} | {len(v['resolved'])} | "
                     f"{len(v['persistent'])} | {len(v['new'])} | {v['after']} |")
    lines += ['', '## Totals and risk','',
        'Energy is in kWh. Critical cases count missions with any critical shortfall. '
        'CVaR90 averages the worst 10% of mission shortfalls, weighting the last observation fractionally when needed.',
        '', '| Cohort | Policy | Costly vs M13 | Critical cases | Critical total | Worst | CVaR90 | Flexible gap |',
        '|---|---|---:|---:|---:|---:|---:|---:|']
    for group in ('historical','independent'):
        for label,title in POLICIES.items():
            s = results[group][label]
            lines.append(f"| {group} | {title} | {s['costly']} | {s['critical_count']} | "
                         f"{s['unmet']:.3f} | {s['worst']:.3f} | {s['cvar90']:.3f} | {s['flex_gap']:.3f} |")
    lines += ['', '## M19 minus M18','',
        'Negative changes indicate lower shortfalls or fewer costly missions. Brackets show paired 95% bootstrap intervals.',
        '', '| Cohort | Commands changed in missions | Critical improved / tied / worse | Critical change | Flexible change | Costly change |',
        '|---|---:|---:|---:|---:|---:|']
    for name,s in results.items():
        q = s['paired']['unmet']
        vals = []
        for k in ('unmet','flex_gap','costly'):
            d = s['m19'][k]-s['m18'][k]
            lo,hi = s['bootstrap'][k]
            fmt = '+.0f' if k=='costly' else '+.3f'
            vals.append(f'{d:{fmt}} [{lo:{fmt}}, {hi:{fmt}}]')
        lines.append(f"| {name} | {s['changed']} | {q['better']} / {q['ties']} / {q['worse']} | "
                     +' | '.join(vals)+' |')
    lines.append('')
    for group in ('historical','independent'):
        s = results[group]
        q,c = s['critical_cases'],s['costly']
        lines.append(f"- **{group.capitalize()}** had {len(q['worse'])} critical increases against M18 totaling "
                     f"{q['sum_excess']:.3f} kWh. The largest was {q['worst_excess']:.3f} kWh. "
                     f"{len(c['removed'])} missions left the costly category, {len(c['persistent'])} remained "
                     f"and {len(c['introduced'])} entered it.")
    if 'open_risk' in results['historical']:
        lines[2:2] = ['M19 in the comparison tables uses the known 24-hour exposure window of this simulator. The controller defaults to open-ended risk. The table below separates these two configurations.', '']
        lines += ['', '## Open-ended risk sensitivity', '',
                  'Without a known terminal tick, the controller continues to consider supplemental charging through the last reading. Both settings use the same calibrated predictor.', '',
                  '| Cohort | Costly vs M13 | Higher critical vs M17 | Higher critical vs M18 | Critical kWh | Flexible gap kWh |',
                  '|---|---:|---:|---:|---:|---:|']
        for name,s in results.items():
            r = s['open_risk']
            lines.append(f"| {name} | {r['costly']} | {r['higher_vs_m17']} | {r['higher_vs_m18']} | {r['unmet']:.3f} | {r['flex_gap']:.3f} |")
    lines += ['', '## Interpretation','',
        'A costly mission has at least one larger gap than M13 and no smaller gap. '
        'The six metrics cover critical energy, flexible energy, oxygen, water, food and scrubber loss hours. '
        'Trade-offs can change the costly count even if one outcome worsens. Comparisons use a tolerance of 1e-8.',
        '', f'Each of {DRAWS:,} bootstrap draws resamples complete matched missions within each mission horizon '
        f'with replacement using seed {SEED}. The intervals describe scenario sampling under this simulator. '
        'They exclude model error. Zero observed regressions cannot establish that regressions are impossible.',
        '', '[Mission IDs and changes](cases.csv) · [Detailed totals and affected IDs](summary.json)']
    return '\n'.join(lines)+'\n'


def build(root=ROOT):
    groups = {k:json.loads((root/f'{k}.json').read_text(encoding='utf-8-sig')) for k in COHORTS}
    historical = [r for k in HISTORICAL for r in groups[k]]
    if {r['key'] for r in historical} & {r['key'] for r in groups['independent']}:
        raise ValueError('independent cohort overlaps historical missions')
    results = {k:summarize(groups[k]) for k in HISTORICAL}
    results['historical'] = summarize(historical)
    results['independent'] = summarize(groups['independent'])
    archive = root.parent/'integration18/summary.json'
    if archive.exists():
        baseline = json.loads(archive.read_text(encoding='utf8'))
        for k in HISTORICAL:
            v = results[k]['critical_vs_m17']
            if sorted(v['resolved']+v['persistent'])!=sorted(baseline[k]['critical_cases']['worse']):
                raise ValueError(f'original M18 regressions changed in {k}')
    (root/'summary.json').write_text(json.dumps(results,indent=2,allow_nan=False),encoding='utf8')
    write_csv(root/'cases.csv',case_rows(groups))
    (root/'report.md').write_text(markdown(results),encoding='utf8')
    return results


if __name__=='__main__':
    for group,s in build().items():
        q = s['critical_vs_m17']
        print(group,s['n'],q['before'],len(q['resolved']),len(q['persistent']),len(q['new']),
              'critical increases vs M18',s['paired']['unmet']['worse'])

