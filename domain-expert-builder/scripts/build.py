"""Assemble a standalone skill from a researched brief. Python 3.10+."""
import json
import re
import shutil
import sys
from pathlib import Path


def require(ok, message):
    if not ok:
        raise ValueError(message)


def text(obj, fields):
    for k in fields.split():
        require(isinstance(obj.get(k), str) and obj[k].strip(), f'缺少文本 {k}')


def build(src, dst):
    require(not dst.exists(), '输出已存在，请使用新版本目录')
    assets = src.parent / 'assets'
    require(assets.is_dir() and not assets.is_symlink(), '缺少独立 assets 目录')
    require(not dst.resolve().is_relative_to(assets.resolve()), '输出须在 assets 之外')
    for p in assets.rglob('*'):
        require(not p.is_symlink() and p.resolve().is_relative_to(assets.resolve()), '禁止链接或外部文件')
    d = json.loads(src.read_text(encoding='utf-8-sig'))
    text(d, 'name description intake')
    mode = d.get('mode', 'industry' if 'tasks' in d else 'task')
    require(mode in ('task','industry','specialty'), '无效构建模式')
    multi = mode != 'task'
    if multi:
        text(d,'domain map')
        path = Path(d['map'])
        require(not path.is_absolute() and '..' not in path.parts and (assets/path).is_file() and (assets/path).read_text(encoding='utf-8-sig').strip(), '缺少领域地图')
        d['product'] = d['domain']
    else:
        require('tasks' not in d, '专项模式不应混入多任务目录')
        text(d,'product')
    name = d['name']
    require(len(name) <= 64 and re.fullmatch('[a-z0-9]+(-[a-z0-9]+)*', name), '名称须为小写英文、数字、短横线')
    def group(key, fields):
        rows = d[key]
        require(isinstance(rows, list) and rows, f'{key} 必须非空')
        result = {}
        for r in rows:
            text(r, 'id '+fields)
            i = r['id']
            require(re.fullmatch('[A-Za-z][A-Za-z0-9_-]*', i) and i not in result, f'无效或重复编号 {i}')
            if 'file' in fields.split():
                f = r['file']
                require('\\' not in f and not Path(f).is_absolute() and '..' not in Path(f).parts, '仅允许包内相对路径')
                p = (assets/f).resolve()
                require(p.is_relative_to(assets.resolve()) and p.is_file() and p.read_text(encoding='utf-8-sig').strip(), f'缺少文档 {f}')
            result[i] = r
        return result
    def refs(r, key, choices):
        ids = r[key]
        require(isinstance(ids, list) and (ids or key == 'needs') and all(i in choices for i in ids), f"{r['id']} 的 {key} 为空、无效或依赖顺序错误")
        return '、'.join(ids) or '无'
    sources = group('sources','ref locator claim')
    cases = group('cases','kind file')
    steps = group('steps','when file action')
    checks = group('checks','step criterion method repair')
    require({q['step'] for q in checks.values()} == set(steps), '每步都需必检，检查不得指向未知步骤')
    lines = ['---','name: '+name,'description: '+json.dumps(d['description'],ensure_ascii=False),'---','# '+d['product'],d['intake'],
             '先读 checks.json，按输入逐项确定路径，记录证据和依赖。每步打开所列文档、关联案例并核实前置条件。模拟例只用于测试。缺少信息先查原件，无法核定时明确最小补测。口述数值只作条件推算，区分假设和实测。即使专项全部通过，结论也仅限已验证的项目，不得扩大到整件或量产。按实际条件列出本单计划，逐步执行并检查。']
    front = lines[:6]
    routes, pages = {}, {}
    done = set()
    for i,r in steps.items():
        start = len(lines)
        dep = refs(r,'needs',done)
        cs = refs(r,'cases',cases)
        require(any(cases[c]['kind']=='真实' for c in r['cases']),f'{i} 未关联真实案例')
        lines += [f"## {i} · {r['when']}",f"前置 {dep}。阅读 [操作文档](assets/{r['file']})，参照 {cs} 与 {refs(r,'sources',sources)}。",r['action']]
        for k,q in checks.items():
            if q['step']==i:
                lines += [f"**{k}** {q['criterion']}\n\n核验方法　{q['method']}\n\n失败处理　{q['repair']}"]
        pages[i] = lines[start:]
        done.add(i)
    end = len(lines)
    lines += ['## 案例与依据']
    for i,r in cases.items():
        require(r['kind'] in ['真实','模拟'], '无效案例类型')
        lines += [f"[{i} · {r['kind']}](assets/{r['file']})　{refs(r,'sources',sources)}"]
    lines += [f"{i}　{r['ref']} · {r['locator']}。{r['claim']}" for i,r in sources.items()]
    lines += ['## 修复与交付', '保留失败样本和已通过版本。区分输入、工艺、工具和检测问题，用最小对照试验区分原因。一次改变一个关键变量，复验原缺陷、相关依赖和最终文件。无改善时回查原始要求和假设，必要时回退。不得放宽判据。未测、失败、缺少外部条件均不交付为合格品。',
              '在独立任务目录运行 `python 包路径/verify.py init 成品文件 记录.json`，逐项将 status 改为“通过”“失败”或“未验”，在 evidence 中填写相对记录目录的实测报告文件名，note 写实际结果及定位。多文件成品先打包固定版本。执行 `python 包路径/verify.py check 成品文件 记录.json`。换版须新建记录并复验。程序只核对清单、文件与版本，不判断证据真假。独立复核原始证据与客户要求，全部成立后才能交付。将修复前后差异与适用范围留作回归候选，不自动改写通用规则。']
    if multi:
        tasks = group('tasks','title trigger exclude output test status')
        gaps = d['gaps']
        require(isinstance(gaps,list) and all(isinstance(x,str) and x.strip() for x in gaps),'gaps 须为待补说明数组')
        require(len(tasks)+len(gaps)>=2,'综合专家需要展开任务谱系，单一任务请用 task')
        common = d.get('common',[])
        require(isinstance(common,list) and all(s in steps for s in common),'未知公共步骤')
        intro = front + [f"范围 {mode}。先读 [领域地图](assets/{d['map']}) 和下列任务目录。没有委托时说明能力及缺口，不要求先提供订单。",
            '先列出本次全部目标，按触发和排除条件选择一个或多个编号，记录选择依据。使用 `python verify.py plan 编号1,编号2` 获取依赖排序和必检项。仅按计划打开对应步骤文档，执行时结合实际输入写出操作、工具、检查和修复计划。组合任务检查交接条件，不重复执行相同输入的共用步骤。同一委托有多个文件时打包作为单一版本，每项检查分别填写对应证据文件，note 标明包内文件名及位置。不同订单各建记录。无依赖关系的步骤可按需求调整先后。',
            '遇到未知任务或未覆盖目标，先研究差异和补测方法，向构建器提交新增能力及回归题。不可借用已有任务放行，不能只选容易通过的分支。', '## 任务目录']
        used = set()
        for key,t in tasks.items():
            refs(t,'steps',steps)
            refs(t,'sources',sources)
            require(t['status'] in ('待验证','模拟已测','真实任务已测'), '无效验证状态')
            if t['status']!='待验证':
                text(t,'proof')
                require((assets/t['proof']).resolve().is_relative_to(assets.resolve()) and (assets/t['proof']).is_file() and (assets/t['proof']).stat().st_size, '缺少测试报告')
            selected = set(common+t['steps'])
            for i in reversed(steps):
                if i in selected:
                    selected.update(steps[i]['needs'])
            used.update(selected)
            order = [s for s in steps if s in selected]
            routes[key] = dict(t,steps=order)
            intro += [f"### {key} · {t['title']}（{t['status']}）",f"触发　{t['trigger']}\n\n排除　{t['exclude']}\n\n交付　{t['output']}", ' → '.join(f'[{s}](step-{s}.md)' for s in order)]
        require(used==set(steps), '存在未挂接任务的步骤')
        intro += ['## 待补能力', *gaps] if gaps else []
        intro += ['案例和原始依据见 [来源表](references.md)。依据任务编号初始化及复核，两个命令须提供相同编号。']
        intro += [x.replace('记录.json`','记录.json 编号1,编号2`') for x in lines[-3:]]
        require(len(set(i.lower() for i in steps))==len(steps),'步骤编号不能仅大小写不同')
    dst.mkdir(parents=True)
    if multi:
        (dst/'routes.json').write_text(json.dumps(dict(mode=mode,tasks=routes,gaps=gaps,order=list(steps)),ensure_ascii=False,indent=2),encoding='utf-8')
        for i,page in pages.items():
            (dst/f'step-{i}.md').write_text('\n\n'.join(page)+'\n\n打开 [来源表](references.md) 中关联的案例和证据。',encoding='utf-8')
        (dst/'references.md').write_text('\n\n'.join(lines[end:-3]),encoding='utf-8')
        lines = intro
    shutil.copytree(assets,dst/'assets')
    shutil.copyfile(Path(__file__).with_name('verify.py'),dst/'verify.py')
    (dst/'checks.json').write_text(json.dumps(checks,ensure_ascii=False,indent=2),encoding='utf-8')
    (dst/'SKILL.md').write_text('\n\n'.join(['\n'.join(lines[:4])]+lines[4:])+'\n',encoding='utf-8')
    print(name, len(steps),'steps',len(checks),'checks')


if __name__ == '__main__':
    try:
        build(Path(sys.argv[1]),Path(sys.argv[2]))
    except (IndexError,KeyError,ValueError,OSError,TypeError,AttributeError) as e:
        sys.exit(f'构建失败 {e}')
