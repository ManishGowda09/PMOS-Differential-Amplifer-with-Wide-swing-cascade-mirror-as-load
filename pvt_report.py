import csv, re, math
from pathlib import Path
from html import escape

folder = Path(__file__).resolve().parent / 'PVT_RESULTS'
corners = ['TT', 'SS', 'FF']
data, settings = {}, {}
pattern = r'^\s*(\w+)\s*=\s*([-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?)\s*$'
for c in corners:
    log = (folder / f'{c}.txt').read_text()
    net = (folder / f'{c}.spice').read_text()
    if 'PVT_DATA_END' not in log:
        raise SystemExit(f'Incomplete simulation: {c}')
    d = {k.lower(): float(v) for k,v in re.findall(pattern, log, re.M)}
    for k,v in list(d.items()):
        if re.fullmatch(r'vsat\d+', k):
            d['vdsat'+k[4:]] = v
        if re.fullmatch(r'm\d+_region', k):
            d['regionm'+k[1:-7]] = v
        mm = re.fullmatch(r'(region|margin)(\d+)', k)   # accept region1 / margin1 naming too
        if mm:
            d[mm[1]+'m'+mm[2]] = v
    data[c] = d
    p = {k.upper():v for k,v in re.findall(r'^\s*\.param\s+(\w+)\s*=\s*(\S+)',net,re.M|re.I)}
    p['TEMP (C)'] = re.search(r'^\s*\.temp\s+(\S+)',net,re.M|re.I)[1]
    p['PROCESS'] = c.lower()
    settings[c] = p

groups = [('regionm',1,''), ('id',1e6,'uA'), ('vgs',1,'V'),
          ('vds',1,'V'), ('vth',1,'V'), ('vdsat',1,'V'),
          ('vov',1,'V'), ('marginm',1e3,'mV'), ('gm',1e6,'uS'),
          ('gmb',1e6,'uS'), ('gds',1e6,'uS'), ('ro',1e-6,'Mohm'),
          ('gmid',1,'1/V'), ('gain',1,'V/V'), ('lambda',1,'1/V')]
# Set explicitly to every MOS device index in the circuit.
devices = [1,2,3,4,5,6,7,8]
# Add circuit-specific scalar outputs here: (name, scale, unit).
extra = [('vout_dc',1,'V')]
rows = [(f'{p}{m}',s,u) for p,s,u in groups for m in devices] + extra

def fmt(v):
    return '-' if v is None else f'{v:.6g}'

def cell(v, cls=''):
    return f'<td class="{cls}">{escape(str(v))}</td>'

def status(vals, check):
    if any(v is None for v in vals): return 'INCOMPLETE'
    return 'PASS' if all(check(v) for v in vals) else 'FAIL'

style = '''<meta charset="utf-8"><title>PVT results</title>
<style>body{font:14px Arial;margin:24px;color:#243447}
table{border-collapse:collapse;width:100%;margin-bottom:24px}
th,td{border:1px solid #bbc4ce;padding:7px;text-align:right}
th{background:#35495e;color:white;position:sticky;top:0}
td:first-child,th:first-child{text-align:left}
tr:nth-child(even){background:#f0f3f6}
.PASS{background:#d9ead3;color:#176b24}.FAIL{background:#f4cccc;color:#a00000}
.INCOMPLETE{background:#fff2cc}</style>'''
h = [style, '<h1>PVT operating-point results</h1><h2>Design variables</h2>',
     '<table><tr><th>Parameter</th><th>TT</th><th>SS</th><th>FF</th></tr>']
for k in dict.fromkeys(k for c in corners for k in settings[c]):
    h.append('<tr>'+cell(k)+''.join(cell(settings[c].get(k,'-')) for c in corners)+'</tr>')
headers = ['Output','Unit','Spec','Pass/Fail','Min','Max',*corners]
h += ['</table><h2>Operating-point results</h2><table><tr>'+''.join(f'<th>{x}</th>' for x in headers)+'</tr>']
csvrows = []
for key, scale, unit in rows:
    vals = [data[c].get(key) for c in corners]
    vals = [v*scale if v is not None and math.isfinite(v) else None for v in vals]
    valid = [v for v in vals if v is not None]
    lo, hi = (min(valid),max(valid)) if valid else (None,None)
    check, spec = None, '-'
    if key.startswith('regionm'): check,spec = lambda v:v==2, '= 2'
    if key.startswith('marginm'): check,spec = lambda v:v>=0, '>= 0'
    st = status(vals,check) if check else '-'
    row = [key,unit,spec,st,fmt(lo),fmt(hi),*[fmt(v) for v in vals]]
    csvrows.append(row)
    h.append('<tr>'+''.join(cell(v,st if i==3 else '') for i,v in enumerate(row[:6]))+
             ''.join(cell(fmt(v), 'INCOMPLETE' if v is None else
                 ('PASS' if check(v) else 'FAIL') if check else '') for v in vals)+'</tr>')
overall = [status([data[c].get(f'regionm{m}') for m in devices],lambda v:v==2) for c in corners]
h.append('<tr><td colspan="6">Overall region status</td>'+''.join(cell(s,s) for s in overall)+'</tr></table>')
(folder/'PVT_Report.html').write_text('\n'.join(h),encoding='utf-8')
with (folder/'PVT_Report.csv').open('w',newline='') as f:
    w=csv.writer(f); w.writerow(headers); w.writerows(csvrows)
for c,s in zip(corners,overall): print(c,s)
print('Reports saved in',folder)
