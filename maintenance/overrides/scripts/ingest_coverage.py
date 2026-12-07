"""Read-only source coverage and revision-bound plans for explicitly selected import goals."""
from __future__ import annotations

from collections import Counter
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from xml.etree.ElementTree import ParseError
import zipfile

from coverage_support import Coverage, MAX_SOURCE, page_numbers, rectangle, stored_coverage
from office_coverage import inspect_office
from vault_batch import canonical, digest, file_hash, make_plan
from vault_paths import inside, is_raw, vault_config

SCHEMA = 1
TEXT = {'.md', '.txt', '.csv', '.tsv'}
MAX_FOLDER = 512


def request_for(goal, ext, *, table=None, sheet=None, area=None, pages=None):
    if goal not in ('archive','extract','full'):
        raise ValueError('select archive, extract or full')
    has_selection=any(x is not None for x in (table,sheet,area,pages))
    if (goal=='extract') != has_selection:
        raise ValueError('extract needs a table, sheet/range or page selection; archive/full take no selector')
    result={'goal':goal}
    if table is not None:
        if ext!='.docx' or type(table)!=int or table<1:raise ValueError('a positive table number requires .docx')
        result['table']=table
    if area is not None and sheet is None:raise ValueError('a cell range requires its worksheet name')
    if sheet is not None:
        if ext!='.xlsx' or not sheet:raise ValueError('worksheet selection requires .xlsx')
        result['sheet']=sheet
        if area is not None:
            rectangle(area);result['range']=area.upper().replace('$','')
    if pages is not None:
        if ext!='.pdf':raise ValueError('page selection requires PDF')
        result['pages']=page_numbers(pages)
    return result


def inspect_file(source,raw_hash,req):
    c=Coverage();ext=source.suffix.lower()
    if req['goal']=='archive':
        return {'status':'archive_only','records':[],'record_count':0,'gaps':[],'gap_count':0,'gaps_omitted':0,'inventory':{'content_read':False}}
    if source.stat().st_size>MAX_SOURCE:
        c.gap(source.name,'source_exceeds_64_MiB_content_limit');return c.result(blocked=True)
    with source.open('rb') as stream:
        data=stream.read(MAX_SOURCE+1)
    if len(data)>MAX_SOURCE or digest(data)!=raw_hash:raise ValueError('source changed during preview; prepare again')
    try:
        if ext in ('.docx','.xlsx'):return inspect_office(data,ext,req)
        if ext=='.pdf':
            conf=Path(__file__).resolve().parents[3]/'runtime-config.json'
            config=json.loads(conf.read_text(encoding='utf-8')) if conf.is_file() else {}
            interpreter=config.get('document_python') or sys.executable
            child=subprocess.run([interpreter,'-I','-B',str(Path(__file__).with_name('pdf_coverage.py')),json.dumps(req)],
                                 input=data,capture_output=True,timeout=45)
            if child.returncode:raise ValueError('PDF worker did not return a result')
            return json.loads(child.stdout)
        if ext in TEXT:
            for number,line in enumerate(data.decode('utf-8-sig').splitlines(),1):
                if not c.add(location=f'L{number}',kind='line',text=line):break
            c.inventory={'decoding':'UTF-8, physical lines','format':ext}
            return c.result()
        c.gap(source.name,'unsupported_content_type')
    except (OSError,ValueError,KeyError,RuntimeError,IndexError,ParseError,zipfile.BadZipFile,NotImplementedError,subprocess.TimeoutExpired) as exc:
        c.gap(source.name,'reader_unavailable_or_invalid: '+type(exc).__name__+' '+str(exc)[:160])
    return c.result(blocked=True)


def output_checks(root,version):
    results=[]
    for item in version.get('outputs',[]):
        path=inside(root,item['path']);actual=file_hash(path)
        status='missing' if actual is None else 'verified' if actual==item['sha256'] else 'changed'
        results.append({'path':item['path'],'sha256':item['sha256'],'actual_sha256':actual,'state':status})
    return results


def proposed_paths(vault,source,sha,request,raw_dir,derived_dir,reusable_raw):
    config=vault_config(vault)
    raw_dir=raw_dir or next(iter(config.get('raw_roots',[])),'raw')
    project=config.get('project_root')
    derived_dir=derived_dir or (project+'/wiki' if project else 'notes')
    stem=re.sub(r'[\[\]#|<>:*?\\/\x00-\x1f]','_',source.stem).strip('.')[:70] or 'source'
    label=stem+'-'+sha[:12]
    raw=reusable_raw or f'{raw_dir}/{label}{source.suffix.lower()}'
    deriv=f'{derived_dir}/{label}-{digest(canonical(request))[:10]}.md'
    raw=inside(vault,raw).relative_to(vault).as_posix()
    deriv=inside(vault,deriv).relative_to(vault).as_posix()
    if not is_raw(vault,raw) or is_raw(vault,deriv) or any(p.casefold().startswith('_meta/') for p in (raw,deriv)):
        raise ValueError('select a raw source directory and an ordinary separate derived-note directory')
    return {'raw':raw,'derived':None if request['goal']=='archive' else deriv}


def attach(vault, prepared, ledger, request, raw_dir=None, derived_dir=None, refresh=False):
    source = Path(prepared['source_file'])
    sha = prepared['raw_sha256']
    same = [v for v in ledger['versions'] if v.get('raw_sha256') == sha]
    matching, raw = [], None
    unknown = False
    if source.is_relative_to(vault):
        current = source.relative_to(vault).as_posix()
        if is_raw(vault, current) and (not raw_dir or source.is_relative_to(inside(vault, raw_dir))):
            raw = current
    for version in reversed(same):
        try:
            facts = stored_coverage(version)
        except ValueError:
            facts = None
        if facts is None:
            unknown = True
        checks = output_checks(vault, version)
        if raw is None:
            for out in checks:
                path = out['path']
                if (out['state'] == 'verified' and out['sha256'] == sha and is_raw(vault, path)
                        and (not raw_dir or inside(vault, path).is_relative_to(inside(vault, raw_dir)))):
                    raw = path
                    break
        if facts and facts.get('request') == request:
            matching.append((version, checks))

    paths = proposed_paths(vault, source, sha, request, raw_dir, derived_dir, raw)
    reuse, verified = None, []
    for version, checks in matching:
        facts = version['coverage']
        required = {paths['raw']}
        if facts.get('records'):
            required.add(paths['derived'])
        if (not refresh and version.get('completeness') == 'complete'
                and facts.get('status') in ('archive_only','complete') and facts.get('evidence_sha256')
                and {o['path'] for o in checks} == required
                and all(o['state'] == 'verified' for o in checks)):
            reuse, verified = facts, checks
            break
    if reuse:
        coverage = {'status': reuse['status'], 'records': [], 'record_count': reuse['records'],
                    'inventory': reuse.get('inventory', {}), 'gaps': [], 'gap_count': 0, 'gaps_omitted': 0,
                    'evidence_file': paths['derived'] if reuse['records'] else None,
                    'method': 'reuse_verified_outputs_without_content_extraction'}
    else:
        coverage = inspect_file(source, sha, request)
    if not coverage['record_count']:
        paths['derived'] = None
    targets = {k: file_hash(inside(vault, p)) for k, p in paths.items() if p}
    disposition = 'same' if same else 'changed' if ledger['versions'] else 'new'
    prepared.update(version=2, request=request, format=source.suffix.lower(), coverage_schema=SCHEMA,
                    preview=coverage, source_disposition=disposition, targets=paths, target_before=targets,
                    existing_outputs=[{'path': v['path'], 'sha256': v['sha256']} for v in verified],
                    output_checks=verified or (matching[0][1] if matching else []), raw_reusable=targets.get('raw') == sha,
                    legacy_coverage='unknown' if unknown else 'none',
                    status='already_processed' if reuse else 'resume_or_reprocess' if same else 'new_version',
                    mode='read-only')
    if reuse:
        prepared['reused_coverage'] = reuse
    prepared['descriptor_sha256'] = digest(canonical(prepared))
    return prepared


def cover_summary(prepared):
    if 'reused_coverage' in prepared:
        return prepared['reused_coverage']
    preview=prepared['preview'];inventory=preview['inventory']
    # The full revision-bound evidence lives in the derived output. Keep per-version ledgers small.
    item={'schema':SCHEMA,'request':prepared['request'],'status':preview['status'],
          'evidence_sha256':digest(canonical(preview)),'records':preview['record_count'],
          'gap_count':preview['gap_count'],'gaps':preview['gaps'][:24],
          'gap_details_omitted':preview['gap_count']-min(len(preview['gaps']),24),'format':prepared['format']}
    if 'sheets' in inventory:item['sheets']=[{'sheet':s['sheet'],'visibility':s['visibility'],'selection':s['selection']} for s in inventory['sheets'][:64]]
    if 'physical_pages' in inventory:item['physical_pages']=inventory['physical_pages']
    item['inventory'] = {k: v for k, v in inventory.items() if k not in ('sheets', 'selected_pages')}
    if 'sheets' in item:item['inventory']['sheets'] = item['sheets']
    return item


def validate_descriptor(vault,d):
    if d.get('version')!=2 or d.get('coverage_schema')!=SCHEMA or digest(canonical({k:v for k,v in d.items() if k!='descriptor_sha256'}))!=d.get('descriptor_sha256'):
        raise ValueError('scoped descriptor changed; repeat preview')
    key=digest(d['source_id'].encode())
    if d['ledger_path']!='_meta/sources/'+key+'.json' or file_hash(inside(vault,d['ledger_path']))!=d['ledger_sha256']:
        raise ValueError('ledger changed; prepare again')
    if file_hash(Path(d['source_file']))!=d['raw_sha256']:raise ValueError('source changed; prepare again')


def derived_note(d):
    preview=d['preview']
    lines=['# '+Path(d['source_file']).name+' · 内容提取','',f"原件 [[{d['targets']['raw']}]]",
           '原件 SHA-256 '+d['raw_sha256'],'本次范围 '+json.dumps(d['request'],ensure_ascii=False),
           '覆盖状态 '+preview['status'],'','## 来源定位','']
    for r in preview['records']:
        other={k:v for k,v in r.items() if k not in ('location','text')}
        lines.append('**'+r['location']+'**  '+json.dumps(other,ensure_ascii=False))
        if 'text' in r and isinstance(r['text'],str):lines.extend('> '+line for line in r['text'].splitlines())
        lines.append('')
    lines+=['## 未读范围','',json.dumps({'gap_count':preview['gap_count'],'gaps':preview['gaps'],'gaps_omitted':preview['gaps_omitted']},ensure_ascii=False),
            '','## 文件结构','',json.dumps(preview['inventory'],ensure_ascii=False)]
    return '\n'.join(lines)+'\n'


def expected_outputs(d):
    if 'reused_coverage' in d:
        return {o['path']: o['sha256'] for o in d['existing_outputs']}
    raw=d['targets']['raw'];items={raw:d['raw_sha256']}
    if d['targets']['derived']:items[d['targets']['derived']]=digest(derived_note(d).encode())
    return items


def output_plan(vault,d):
    validate_descriptor(vault,d);changes=[];guards=[{'path':d['source_file'],'sha256':d['raw_sha256']}]
    if 'reused_coverage' in d:
        for rel, sha in expected_outputs(d).items():
            path = inside(vault, rel)
            if file_hash(path) != sha:
                raise ValueError('saved evidence changed; prepare again: ' + rel)
            guards.append({'path': str(path), 'sha256': sha})
        return make_plan(vault, [], guards=guards)
    for kind,rel in d['targets'].items():
        if not rel:continue
        path=inside(vault,rel);before=file_hash(path)
        if before!=d['target_before'][kind]:raise ValueError('output changed after preview: '+rel)
        if kind=='raw':
            expected=d['raw_sha256'];payload={'source_file':d['source_file']}
        else:
            content=derived_note(d);expected=digest(content.encode());payload={'content':content}
        if before==expected:
            guards.append({'path':str(path),'sha256':before});continue
        if before is not None:raise ValueError('preserve changed output; select a new destination: '+rel)
        changes.append({'path':rel,**payload,'expected_sha256':None})
    plan=make_plan(vault,changes,guards=guards)
    for item in plan['changes']:
        if item['after_sha256']!=expected_outputs(d)[item['path']]:raise ValueError('input changed while preparing outputs')
    return plan


def verify_final(vault,d,outputs,completeness):
    validate_descriptor(vault,d)
    if completeness=='complete' and d['preview']['status'] not in ('complete','archive_only'):
        raise ValueError('unread portions in this scope require partial registration')
    expected=expected_outputs(d)
    if {inside(vault,p).relative_to(vault).as_posix() for p in outputs}!=set(expected):
        raise ValueError('register the actual raw and scoped extraction outputs shown in the preview')
    if any(file_hash(inside(vault,p))!=h for p,h in expected.items()):raise ValueError('scoped output missing or changed')
    return expected


def folder(vault,path,goal,raw_dir=None,derived_dir=None,refresh=False):
    from vault_ingest import prepare
    if goal not in ('full','archive'):raise ValueError('preview a mixed folder with archive or full; select areas per file')
    paths=[];errors=[]
    def failed(exc):errors.append({'file':str(exc.filename),'reason':'directory_unreadable'})
    for parent,dirs,names in os.walk(path,followlinks=False,onerror=failed):
        links=[d for d in dirs if (Path(parent)/d).is_symlink()]
        dirs[:]=sorted(d for d in dirs if d not in links)
        paths.extend(Path(parent)/n for n in names+links)
        if len(paths)>MAX_FOLDER:raise ValueError('folder preview exceeds 512 entries; select smaller named folders')
    rows=[]
    for source in sorted(paths):
        row={'file':source.relative_to(path).as_posix()}
        try:
            if source.is_symlink() or not source.is_file():raise ValueError('link or non-regular entry outside file coverage')
            d=prepare(vault,source,goal=goal,raw_dir=raw_dir,derived_dir=derived_dir,refresh=refresh)
            p=d['preview'];row.update(source_sha256=d['raw_sha256'],format=d['format'],source_disposition=d['source_disposition'],
                category='restricted' if p['status']=='restricted' else d['source_disposition'],coverage=p['status'],reuse=d['status'],
                targets=d['targets'],records=p['record_count'],gap_count=p['gap_count'],gaps=p['gaps'][:4])
        except (ValueError,OSError,KeyError,TypeError) as exc:
            row.update(category='restricted',coverage='restricted',reason=str(exc)[:230])
        rows.append(row)
    return {'mode':'read-only','folder':str(path),'goal':goal,'files':rows,'file_count':len(rows),
            'category_counts':dict(Counter(r['category'] for r in rows)),'coverage_counts':dict(Counter(r['coverage'] for r in rows)),
            'listing_errors':errors,'enumeration_complete':not errors,'targets_written':[]}
