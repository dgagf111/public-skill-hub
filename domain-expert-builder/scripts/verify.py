import hashlib
import json
import sys
from pathlib import Path


def digest(p):
    with p.open('rb') as f:
        h = hashlib.sha256()
        for chunk in iter(lambda: f.read(1048576), b''):
            h.update(chunk)
        return h.hexdigest()


def run(mode, *args):
    spec = Path(__file__).with_name('checks.json')
    checks = json.loads(spec.read_text(encoding='utf-8'))
    version = dict(criteria=digest(spec))
    routes = spec.with_name('routes.json')
    if routes.exists():
        if len(args) != (1 if mode == 'plan' else 3):
            raise ValueError('请提供任务编号，多个编号用英文逗号分隔')
        data = json.loads(routes.read_text(encoding='utf-8'))
        ids = sorted(set(s.strip() for s in args[-1].split(',')))
        if not all(i in data['tasks'] for i in ids):
            raise ValueError('任务未覆盖，先研究缺口，不得借用其他任务')
        selected = {s for i in ids for s in data['tasks'][i]['steps']}
        checks = {k:q for k,q in checks.items() if q['step'] in selected}
        if not selected or selected != {q['step'] for q in checks.values()}:
            raise ValueError('任务步骤缺少检查')
        version.update(routes=digest(routes), tasks=ids)
        if mode == 'plan':
            for s in data['order']:
                if s in selected:
                    print(f'step-{s}.md',*[i for i,q in checks.items() if q['step']==s])
            return
        args = args[:-1]
    if len(args)!=2:
        raise ValueError('使用 init 或 check，后接成品路径和记录路径')
    product, record = map(Path,args)
    if not checks or not product.is_file() or not product.stat().st_size:
        raise ValueError('缺少判据或成品')
    version['product'] = digest(product)
    if mode == 'init':
        rows = {i:dict(status='未验',evidence='',note='') for i in checks}
        with record.open('x', encoding='utf-8') as f:
            json.dump(dict(**version, results=rows),f,ensure_ascii=False,indent=2)
        print('待验', *rows)
        return
    if mode != 'check':
        raise ValueError('使用 init 或 check')
    data = json.loads(record.read_text(encoding='utf-8-sig'))
    if any(data[k]!=v for k,v in version.items()):
        raise ValueError('成品或判据已经变化，请新建记录复验')
    rows = data['results']
    if set(rows)!=set(checks):
        raise ValueError('验收项与原清单不一致')
    errors = []
    for i,r in rows.items():
        rel = Path(r['evidence'])
        p = (record.parent/rel).resolve()
        if (r['status']!='通过' or not isinstance(r['note'],str) or not r['note'].strip() or rel.is_absolute()
                or not p.is_relative_to(record.parent.resolve()) or p in (product.resolve(),record.resolve(),spec.resolve())
                or not p.is_file() or not p.stat().st_size):
            errors.append(i)
    if errors:
        raise ValueError('未通过或缺证据 '+', '.join(errors))
    print('记录完整，仍需对照实测内容独立复核')


if __name__=='__main__':
    try:
        run(*sys.argv[1:])
    except (IndexError,KeyError,ValueError,TypeError,AttributeError,OSError) as e:
        sys.exit(f'未放行 {e}')
