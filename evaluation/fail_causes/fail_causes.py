"""Where the FAIL verdicts come from: the tool, a repository without a field for a place or a period, or the record.

A FAIL verdict is assigned to a cause only by a rule on the stored evidence, and only if the rule explains every
failing item of the verdict. Every verdict is counted once. Reads the stored results (evaluation/results in MC_REPO),
the mapping profiles (src/adapters in MC_REPO) and data/mc.pkl.

The tool (the verdict would change after a correction of the tool, with the record unchanged)
  code
    structure     every failing item carries the fact "The supplied entry has the wrong structure for this field" or
                  "Malformed ..." (PANGAEA returns a single value as an object and several values as a list); in
                  CERN Open Data, G7.4 fails although the item that carries this fact is the year of the record
    address       G9.4 fails only because of addresses in which ? = & # or % was encoded before the request
    prose G9.2    G9.2 fails only because of targets that the model extracted from a description
    prose G9.3    G9.3 fails only because of relationships extracted from a description whose target G9.2 rejects
  registry
    extension     G5.3 fails only because of files with the extension .root (CERN Open Data) or .pq (OpenML)
  mapping profile
    role          G6.2 of ENA fails only for the actors that the profile labels "Submitting center" or "Data broker"
    housekeeping  G5.3 of OpenNeuro fails only because of files without an extension or whose name begins with a dot
    organization  G6.1 of GBIF fails although every contact names an organization
    object        G7.2 fails although every failing variable has a name and lacks only the link to the studied
                  entity, which the profiles of PANGAEA and CERN Open Data do not state
    collection    G9.2 of MDposit fails only because of the labels of collections (metadata.COLLECTIONS), alone or
                  together with targets that the model extracted from a description
  language model
    same value    G5.2 of MAST fails although the only representation is the value "timeseries", which passes for
                  other observations

The repository
    no field      G7.3 or G7.4 fails in a repository whose profile maps no field for a place or a period

The record
    everything else: the verdict follows from what the record states, or fails to state, in the mapped fields

The conditions were proposed by a language model (Claude Fable 5.2) that read the stored evidence, starting from
the checks that fail for nearly all records of a repository. This script only applies them. Its last block lists a
random sample of the verdicts of every cause (fixed seed) for a check by hand.
"""
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
from paths import MC_REPO
import json, glob, os, re, collections, random
from urllib.parse import quote
from common import CHECKS, REPOS, NAMES

WRONG = ('wrong structure', 'Malformed')
ADDRESS_CHARS = collections.Counter()   # special characters in the addresses of the cause "address", per verdict
root = os.path.join(MC_REPO, 'evaluation', 'results')
profiles = {r: json.load(open(os.path.join(MC_REPO, 'src', 'adapters', r + '.translation.json'), encoding='utf-8'))['bindings'] for r in REPOS}
NOFIELD = {'G7.3': [r for r in REPOS if not profiles[r].get('spatial')], 'G7.4': [r for r in REPOS if not profiles[r].get('temporal')]}

GROUP = {'structure': 'code', 'address': 'code', 'prose G9.2': 'code', 'prose G9.3': 'code', 'extension': 'registry',
         'role': 'profile', 'housekeeping': 'profile', 'organization': 'profile', 'object': 'profile', 'collection': 'profile',
         'same value': 'model'}
rows = collections.Counter(); detail = collections.Counter(); by_check = collections.Counter(); by_repo = collections.Counter()
total_fail = 0; fail_check = collections.Counter(); fail_repo = collections.Counter(); n_records = collections.Counter()
SAMPLE = {'record': 10}; SAMPLE_DEFAULT = 3   # verdicts of every cause that are listed for a check by hand
rng = random.Random(2026); seen = collections.Counter(); samples = collections.defaultdict(list)


def brief(c):
    """The first failing value of a verdict and what the tool says about it."""
    ex = c.get('explanation') or {}
    for it in ex.get('items') or []:
        if it.get('status') == 'FAIL':
            facts = '; '.join(f"{fa.get('label')}: {fa.get('text')}" for fa in it.get('facts') or [])
            value = re.sub(r'\s+', ' ', str(it.get('value') or ''))[:60]
            return f'value "{value}" | ' + re.sub(r'\s+', ' ', facts)[:150]
    return re.sub(r'\s+', ' ', str(ex.get('summary') or ''))[:200]


def ext(name):
    base = str(name or '').split('?')[0].rstrip('/').split('/')[-1]
    if base.startswith('.'):
        return '(dotfile)'
    m = re.search(r'\.([A-Za-z0-9_]{1,12})$', base)
    return '.' + m.group(1).lower() if m else '(none)'


def cause(repo, check, c, ch):
    items = c['explanation'].get('items') or []
    evidence = c.get('evidence') or []
    failing = [(it, e) for it, e in zip(items, evidence) if it.get('status') == 'FAIL']
    wrong = [it for it in items if any(any(w in (fa.get('text') or '') for w in WRONG) for fa in it.get('facts') or [])]
    if wrong and repo == 'pangaea':
        return 'structure' if all(it in wrong for it, _ in failing) else None
    if wrong and repo == 'cern-open-data' and check == 'G7.4':
        return 'structure'
    if check == 'G9.4':
        changed = [it for it, e in failing if re.match(r'https?://', str(it.get('value') or '')) and re.search(r'[?=&#%]', str(it.get('value')))
                   and e.get('sourceUrl') == quote(str(it.get('value')), safe='/:')]
        if failing and len(changed) == len(failing):
            for ch_ in sorted({x for it in changed for x in re.findall(r'[?=&#%]', str(it.get('value')))}):
                ADDRESS_CHARS[ch_] += 1
            return 'address'
        return None
    if check == 'G5.3':
        exts = {ext(it.get('value')) for it, _ in failing}
        if repo == 'cern-open-data' and exts == {'.root'}: return 'extension'
        if repo == 'openml' and exts == {'.pq'}: return 'extension'
        if repo == 'openneuro' and exts and exts <= {'(dotfile)', '(none)'}: return 'housekeeping'
        return None
    if check == 'G6.2' and repo == 'ena':
        return 'role' if failing and all(str(it.get('path')) in ('/center_name', '/broker_name') for it, _ in failing) else None
    if check == 'G6.1' and repo == 'gbif':
        actors = [row.get('values') or {} for s in c.get('steps') or [] if s.get('operation') == 'READ'
                  for row in ((s.get('output') or {}).get('rows') or [])]
        return 'organization' if actors and any(a.get('affiliation') for a in actors) and not any(a.get('given') or a.get('family') for a in actors) else None
    if check == 'G7.2':
        def only_link_missing(it):
            facts = {(fa.get('label'), fa.get('text')) for fa in it.get('facts') or []}
            return ('Variable name', 'Present.') in facts and ('Variable linked to the studied entity', 'Missing.') in facts
        fail_items = [it for it in items if it.get('status') == 'FAIL']
        return 'object' if fail_items and all(only_link_missing(it) for it in fail_items) and not profiles[repo].get('entities_for_variables') else None
    if check == 'G9.2':
        keys = [str(e.get('key')) for _, e in failing]
        if failing and all(k.startswith('text:') for k in keys):
            return 'prose G9.2'
        if repo == 'mdposit' and failing and all(k.startswith('text:') or k.startswith('/metadata/COLLECTIONS/') for k in keys):
            return 'collection'
        return None
    if check == 'G9.3':
        ev92 = {str(e.get('key')): e for e in (ch['G9.2'].get('evidence') or [])}
        ok = failing and all(str(e.get('key')).startswith('text:') for _, e in failing) and \
            not any((ev92.get(str(e.get('key'))) or {}).get('status') == 'PASS' for _, e in failing)
        return 'prose G9.3' if ok else None
    if check == 'G5.2' and repo == 'mast':
        values = [((row.get('values') or {}).get('value')) for s in c.get('steps') or []
                  if s.get('operation') == 'READ' and (s.get('input') or {}).get('binding') == 'representations'
                  for row in ((s.get('output') or {}).get('rows') or [])]
        return 'same value' if values == ['timeseries'] else None
    return None


for repo in REPOS:
    for path in sorted(glob.glob(os.path.join(root, repo, '*.json'))):
        with open(path, encoding='utf-8') as f:
            r = json.load(f)
        ch = {c['testId']: c for c in r['checks']['recordLevel']}
        n_records[repo] += 1
        for check, c in ch.items():
            if c['status'] != 'FAIL':
                continue
            total_fail += 1; fail_check[check] += 1; fail_repo[repo] += 1
            k = cause(repo, check, c, ch)
            if k is None and check in NOFIELD and repo in NOFIELD[check]:
                k = 'no field'
            if k is None:
                k = 'record'
            rows[k] += 1; detail[(k, NAMES[repo], check)] += 1; by_check[(check, k)] += 1; by_repo[(repo, k)] += 1
            size = SAMPLE.get(k, SAMPLE_DEFAULT); seen[k] += 1
            example = (repo, os.path.basename(path), check, brief(c))
            if len(samples[k]) < size:
                samples[k].append(example)
            else:
                j = rng.randrange(seen[k])
                if j < size: samples[k][j] = example

def pct(x): return f'{100 * x / total_fail:.1f} %'
print(f'FAIL verdicts: {total_fail}\n')
print('Cause                         verdicts   share   where')
tool_total = 0
for group, label in (('code', 'the tool: code'), ('registry', 'the tool: registry'), ('profile', 'the tool: mapping profile'), ('model', 'the tool: language model')):
    keys = [k for k in GROUP if GROUP[k] == group]
    g = sum(rows[k] for k in keys); tool_total += g
    print(f'{label:28s} {g:7d}  {pct(g):>7s}')
    for k in keys:
        where = collections.Counter()
        for (kk, name, check), v in detail.items():
            if kk == k: where[f'{name} {check}'] += v
        print(f'    {k:24s} {rows[k]:7d}  {pct(rows[k]):>7s}   ' + ', '.join(f'{a} {b}' for a, b in sorted(where.items())))
print(f'{"the tool, together":28s} {tool_total:7d}  {pct(tool_total):>7s}')
print('    cause "address": verdicts whose altered addresses contain the character ' + ', '.join(f'{k} {v}' for k, v in ADDRESS_CHARS.most_common()))
nf = rows['no field']
where = collections.Counter()
for (kk, name, check), v in detail.items():
    if kk == 'no field': where[check] += v
print(f'{"repository without a field":28s} {nf:7d}  {pct(nf):>7s}   ' + ', '.join(f'{a} {b}' for a, b in sorted(where.items())))
print('    profiles without a field for a place: ' + ', '.join(NAMES[r] for r in NOFIELD['G7.3']))
print('    profiles without a field for a period: ' + ', '.join(NAMES[r] for r in NOFIELD['G7.4']))
sim = sum(v for (kk, name, check), v in detail.items() if kk == 'no field' and name in ('MDposit', 'NOMAD'))
print(f'    of them in MDposit and NOMAD (simulations and computations): {sim}')
rec = rows['record']
print(f'{"the record":28s} {rec:7d}  {pct(rec):>7s}')
assert tool_total + nf + rec == total_fail

print('\nFAIL verdicts by check: total | tool | no field | record')
for c in CHECKS:
    if fail_check[c]:
        t = sum(by_check[(c, k)] for k in GROUP)
        print(f'  {c}  {fail_check[c]:5d} | {t:5d} | {by_check[(c, "no field")]:5d} | {by_check[(c, "record")]:5d}')
print('\nFAIL verdicts by repository: total | tool | no field | record')
for r in REPOS:
    t = sum(by_repo[(r, k)] for k in GROUP)
    print(f'  {NAMES[r]:15s} {fail_repo[r]:5d} | {t:5d} | {by_repo[(r, "no field")]:5d} | {by_repo[(r, "record")]:5d}')

print('\nThe largest groups of FAIL verdicts that follow from the record (repository, check: verdicts):')
big = sorted(((v, name, check) for (kk, name, check), v in detail.items() if kk == 'record'), reverse=True)[:25]
for v, name, check in big:
    print(f'  {name:15s} {check}  {v}')

print('\nChecks that FAIL for at least 95% of the records of a repository, with the causes of these verdicts:')
group_of = lambda k: 'tool' if k in GROUP else k
counts = collections.Counter(); constant_tool = 0
for r in REPOS:
    for c in CHECKS:
        split = collections.Counter()
        for (kk, name, check), v in detail.items():
            if name == NAMES[r] and check == c:
                split[group_of(kk)] += v
        n = sum(split.values())
        if n / n_records[r] >= 0.95:
            main = split.most_common(1)[0][0]
            counts[main] += 1
            if main == 'tool':
                constant_tool += split['tool']
            print(f'  {NAMES[r]:15s} {c}  FAIL {n:3d} of {n_records[r]:3d} | ' + ', '.join(f'{k} {v}' for k, v in split.most_common()) + f' | main cause: {main}')
print('  combinations by main cause: ' + ', '.join(f'{k} {v}' for k, v in counts.most_common()))
print(f'  FAIL verdicts attributed to the tool in the combinations whose main cause is the tool: {constant_tool} of {tool_total}')

print('\nSample for a check by hand: verdicts drawn at random from every cause (fixed seed).')
print('Each line gives the stored result (evaluation/results/<repository>/<file>), the check, the first failing value')
print('and what the tool says about it. The identifier of the record is the file name without "id_" and ".json".')
for k in list(GROUP) + ['no field', 'record']:
    label = {'no field': 'the repository: no field for a place or a period', 'record': 'the record'}.get(k, f'the tool: {GROUP.get(k)}, {k}')
    print(f'\n  {label} ({rows[k]} verdicts)')
    for repo, name, check, text in sorted(samples[k]):
        print(f'    {repo}/{name}  {check}  {text}')
