from pathlib import Path
import ast, json,runpy
root=Path(__file__).resolve().parents[1]
c=root/'custom_components/casa_network'
for p in c.glob('*.py'):
    ast.parse(p.read_text())
const=runpy.run_path(str(c/'const.py'))
for p in root.rglob('*.json'):
    json.loads(p.read_text())
for lang in ['hu','en']:
    flow=json.loads((c/'translations'/f'{lang}.json').read_text())
    for name,keys in const['GROUPS'].items():
        assert set(flow['options']['step'][name]['data'])==set(keys)
assert json.loads((c/'manifest.json').read_text())['version']==const['VERSION']
m=runpy.run_path(str(c/'metrics.py'))
assert [m['connectivity'](s) for s in ('on','off','unknown','unavailable',None)]==[True,False,None,None,None]
assert m['missing'](['0','normal','on','off','unknown',None,'unavailable'])==3
print('OK: sources, metadata, translations, WAN and missing states')
