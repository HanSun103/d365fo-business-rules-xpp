import csv, json, re
from decimal import Decimal as D, ROUND_HALF_UP
from collections import defaultdict, Counter
def rd(x): return x.quantize(D('0.01'), rounding=ROUND_HALF_UP)
def read(p):
    with open(p, newline='', encoding='utf-8-sig') as f: return list(csv.DictReader(f))
def k(s): return (s or '').strip().casefold()
def write(p, hdr, rows):
    with open('answers/'+p, 'w', newline='', encoding='utf-8') as f:
        w = csv.writer(f); w.writerow(hdr); w.writerows(rows)
gates_out = []
def migration(run):
    b = 'migration/%s/' % run
    batch = json.load(open(b+'batch.json'))
    clr = k(batch['clearing_account']); cut = batch['cutover_date']
    amap = {k(r['legacy_account']): (r['treatment'], r['main_account'].strip()) for r in read(b+'account_map.csv')}
    rates = {k(r['currency']): D(r['rate']) for r in read(b+'cutover_rates.csv')}
    rates[k(batch['accounting_currency'])] = D(1)
    mains = {k(r['main_account']) for r in read(b+'target/main_accounts.csv')}
    depts = {k(r['department']) for r in read(b+'target/departments.csv') if k(r['active']) == 'yes'}
    cust = {k(r['customer']) for r in read(b+'target/customers.csv')}
    vend = {k(r['vendor']) for r in read(b+'target/vendors.csv')}
    ctrl = defaultdict(set)
    for t, m in amap.values():
        if t in ('CustomerControl', 'VendorControl'): ctrl[t].add(k(m))
    allctrl = set().union(*ctrl.values()) if ctrl else set()
    tb = read(b+'trial_balance.csv'); oi = read(b+'open_items.csv')
    rows = []; cnt = Counter()
    dup = Counter((k(r['legacy_account']), k(r['department'])) for r in tb)
    valid_tb = []
    for r in tb:
        c = []; a = k(r['legacy_account']); dr = D(r['debit']); cr = D(r['credit'])
        if a not in amap: c.append('T01')
        if dr < 0 or cr < 0 or (dr != 0 and cr != 0): c.append('T02')
        if dup[(a, k(r['department']))] > 1: c.append('T03')
        if k(r['department']) and k(r['department']) not in depts: c.append('T04')
        if a in amap:
            t, m = amap[a]
            if k(m) not in mains: c.append('T05')
            if t in ('Ledger', 'RetainedEarnings') and (k(m) == clr or k(m) in allctrl): c.append('T06')
        st = 'Rejected' if c else ('Skipped' if dr == 0 and cr == 0 else 'Valid')
        if st == 'Valid': valid_tb.append(r)
        cnt.update(c); rows.append(('trial_balance', r['line_number'], st, ';'.join(c)))
    dupi = Counter((k(r['party_type']), k(r['party_account']), k(r['invoice'])) for r in oi if k(r['invoice']))
    valid_oi = []
    for r in oi:
        c = []; pt = k(r['party_type']); p = k(r['party_account'])
        ac = D(r['amount_currency']); aa = D(r['amount_accounting'])
        if p not in (cust if pt == 'customer' else vend): c.append('I01')
        if k(r['invoice']) and dupi[(pt, p, k(r['invoice']))] > 1: c.append('I02')
        if r['invoice_date'] > cut: c.append('I03')
        if k(r['currency']) not in rates: c.append('I04')
        elif rd(ac * rates[k(r['currency'])]) != aa: c.append('I05')
        if not k(r['invoice']) or ac == 0: c.append('I06')
        if r['due_date'] < r['invoice_date']: c.append('I07')
        st = 'Rejected' if c else 'Valid'
        if st == 'Valid': valid_oi.append(r)
        cnt.update(c); rows.append(('open_items', r['line_number'], st, ';'.join(c)))
    write('migration_%s_rows.csv' % run, ['file', 'line_number', 'status', 'codes'], rows)
    td = sum(D(r['debit']) for r in tb); tc = sum(D(r['credit']) for r in tb)
    def cb(t): return sum((D(r['debit']) - D(r['credit']) for r in tb if amap.get(k(r['legacy_account']), ('',))[0] == t), D(0))
    cc = cb('CustomerControl'); vc = -cb('VendorControl')
    co = sum(D(r['amount_accounting']) for r in oi if k(r['party_type']) == 'customer')
    vo = sum(D(r['amount_accounting']) for r in oi if k(r['party_type']) == 'vendor')
    g = []
    if any(x[2] == 'Rejected' for x in rows): g.append('B01')
    if td != tc: g.append('B02')
    if co != cc: g.append('B03')
    if vo != vc: g.append('B04')
    if not tb: g.append('B05')
    if clr not in mains: g.append('B06')
    if len(ctrl['CustomerControl']) > 1 or len(ctrl['VendorControl']) > 1: g.append('B07')
    gates_out.append((run, ';'.join(g)))
    print('== migration', run, 'gates', g or 'PASS')
    print(' TB debit', td, 'credit', tc, 'diff', td - tc)
    print(' cust items', co, 'control', cc, 'diff', co - cc)
    print(' vend items', vo, 'control', vc, 'diff', vo - vc)
    print(' codes', sorted(cnt.items()), 'status', Counter(x[2] for x in rows))
    for x in rows:
        if x[2] != 'Valid': print('  ', x)
    if run == 'clean' and not g:
        grp = defaultdict(D)
        for r in valid_tb:
            t, m = amap[k(r['legacy_account'])]
            key = (m, r['department'].strip()) if t == 'Ledger' else (m, '') if t == 'RetainedEarnings' else (batch['clearing_account'], '')
            grp[key] += D(r['debit']) - D(r['credit'])
        led = [(m, d, v if v > 0 else '', -v if v < 0 else '') for (m, d), v in sorted(grp.items()) if v != 0]
        write('migration_clean_ledger.csv', ['main_account', 'department', 'debit', 'credit'], led)
        for l in led: print('  L', l)
        print('  ledger debit', sum(l[2] or 0 for l in led), 'credit', sum(l[3] or 0 for l in led))
        nc = sum(1 for r in valid_oi if k(r['party_type']) == 'customer'); nv = len(valid_oi) - nc
        print('  customer lines', nc, 'vendor lines', nv)
        pc = defaultdict(D); pv = defaultdict(D)
        for r in valid_oi:
            if k(r['party_type']) == 'customer': pc[r['party_account']] += D(r['amount_accounting'])
            else: pv[r['party_account']] -= D(r['amount_accounting'])
        pr = [('Control', sorted(ctrl['CustomerControl'])[0], sum(pc.values())), ('Control', sorted(ctrl['VendorControl'])[0], sum(pv.values())), ('Clearing', batch['clearing_account'], D('0.00'))]
        pr += [('Customer', p, v) for p, v in sorted(pc.items())] + [('Vendor', p, v) for p, v in sorted(pv.items())]
        write('migration_clean_parties.csv', ['party_type', 'party', 'expected'], pr)
        for x in pr: print('  P', x)
def nt(s): return re.sub(r'\s+', ' ', (s or '').strip()).casefold()
def pay(run):
    b = 'pay/%s/' % run
    rj = json.load(open(b+'run.json')); ps, pe = rj['period_start'], rj['period_end']
    tm = {nt(r['raw_title']): r['role'] for r in read(b+'title_map.csv')}
    rules = read(b+'pay_rules.csv'); emps = read(b+'employees.csv')
    appr = {}
    for r in read(b+'approved_pay.csv'):
        assert k(r['employee']) not in appr; appr[k(r['employee'])] = (r['employee'], D(r['amount']))
    # overlap check
    for i, x in enumerate(rules):
        for y in rules[i+1:]:
            if (k(x['role']), k(x['level']), k(x['department'])) == (k(y['role']), k(y['level']), k(y['department'])):
                if x['valid_from'] <= (y['valid_to'] or '9999') and y['valid_from'] <= (x['valid_to'] or '9999'): print('  OVERLAP', x['rule'], y['rule'])
    def best(role, lvl, dep, date):
        c = [r for r in rules if k(r['role']) == k(role) and r['valid_from'] <= date and (not r['valid_to'] or date <= r['valid_to'])
             and (not k(r['level']) or k(r['level']) == k(lvl)) and (not k(r['department']) or k(r['department']) == k(dep))]
        if not c: return []
        sc = lambda r: bool(k(r['level'])) + bool(k(r['department']))
        m = max(map(sc, c)); return [r for r in c if sc(r) == m]
    ec = Counter(k(e['employee']) for e in emps)
    out = []; cnt = Counter(); jr = defaultdict(D)
    for e in emps:
        c = []; role = tm.get(nt(e['raw_title'])) if nt(e['raw_title']) else None
        h = D(e['hours']); rule = ''; calc = None
        if not role: c.append('P01')
        if ec[k(e['employee'])] > 1: c.append('P02')
        if role:
            bs = best(role, e['level'], e['department'], pe)
            if not bs: c.append('P03')
            elif len(bs) > 1: c.append('P04')
            else:
                st = best(role, e['level'], e['department'], ps)
                if not (len(st) == 1 and st[0]['rule'] == bs[0]['rule']): c.append('P05')
                if h > 0: rule = bs[0]['rule']; calc = rd(h * D(bs[0]['hourly_rate']))
        if h <= 0: c.append('P06')
        a = appr.get(k(e['employee']))
        if a is None: c.append('P07')
        elif calc is not None and calc != a[1]: c.append('P08')
        st = 'Open' if c else 'Calculated'
        if st == 'Calculated': jr[e['department']] += calc
        cnt.update(c)
        out.append((e['line_number'], e['employee'], ';'.join(c), rule, '' if calc is None else calc, st))
    for ke, (emp, amt) in sorted(appr.items()):
        if ke not in ec: out.append((0, emp, 'P09', '', '', 'Open')); cnt['P09'] += 1
    write('pay_%s_lines.csv' % run, ['line_number', 'employee', 'codes', 'rule', 'calculated', 'status'], out)
    print('== pay', run, 'codes', sorted(cnt.items()), Counter(o[5] for o in out))
    for o in out:
        if o[2]: print('  ', o, 'approved', appr.get(k(o[1]), ('', ''))[1])
    print('  rules used', sorted(Counter(o[3] for o in out).items()))
    print('  sum calculated', sum(o[4] for o in out if o[4] != ''), 'sum approved', sum(v for _, v in appr.values()))
    if run == 'clean' and all(o[5] != 'Open' for o in out):
        j = [(rj['expense_account'], d, v, '') for d, v in sorted(jr.items()) if v != 0]
        tot = sum(jr.values()); j.append((rj['accrual_account'], '', '', tot))
        write('pay_clean_journal.csv', ['account', 'department', 'debit', 'credit'], j)
        for x in j: print('  J', x)
migration('clean'); migration('defects')
write('migration_gates.csv', ['run', 'gates'], gates_out)
pay('clean'); pay('exceptions')
