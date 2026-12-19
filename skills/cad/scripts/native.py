"""Windows: run Autodesk Core Console or NX journal on a private copy. Never attach to an open drawing."""
import argparse, hashlib, json, os, re, shutil, subprocess, sys, time, winreg
from pathlib import Path
from datetime import datetime, timezone
import psutil

HERE = Path(__file__).resolve().parent
def digest(p):
    with p.open('rb') as f:
        return dict(path=str(p),bytes=p.stat().st_size,sha256=hashlib.file_digest(f,'sha256').hexdigest())

def dump(p,obj):
    p.write_text(json.dumps(obj,ensure_ascii=False,indent=2,default=str)+'\n',encoding='utf-8')

def acad_path():
    with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,r'SOFTWARE\Autodesk\AutoCAD\R25.0') as k:
        for i in range(winreg.QueryInfoKey(k)[0]):
            with winreg.OpenKey(k,winreg.EnumKey(k,i)) as prod:
                try:
                    exe=Path(winreg.QueryValueEx(prod,'AcadLocation')[0])/'accoreconsole.exe'
                    if exe.is_file():return exe
                except FileNotFoundError:pass
    raise FileNotFoundError('AutoCAD 2025 not found. Supply --exe.')

def version(p):
    from win32api import GetFileVersionInfo, HIWORD, LOWORD
    v=GetFileVersionInfo(str(p),'\\')
    return '.'.join(str(f(v['FileVersion'+k])) for k in ['MS','LS'] for f in (HIWORD,LOWORD))

def text_revision(plan,source):
    """Apply plain, single-chunk note edits in a staged DWG without re-importing DXF."""
    if plan.get('dwg_sha256')!=source:raise ValueError('Stale DWG edit plan')
    ops=plan.get('edits',[])
    if not 1<=len(ops)<=50:raise ValueError('Need 1 to 50 named text edits')
    lines=[];keys=set()
    for op in ops:
        handle=str(op['handle']).upper();kind=op['kind']
        if not re.fullmatch('[A-F0-9]{1,16}',handle) or handle in keys:raise ValueError('Invalid or repeated handle')
        keys.add(handle)
        if op['op']!='replace' or kind not in ('TEXT','MTEXT'):raise ValueError('Only note text can change')
        old,new=op['from'],op['to']
        if old==new or any(not isinstance(t,str) or not re.fullmatch(r'[\w .,+×Ø°±/，。·、\-]{1,64}',t) for t in (old,new)):
            raise ValueError('Use distinct, short plain text')
        for t in (old,new):t.encode('gbk')
        # The input syntax is restricted to literal text and handles. No external Lisp files.
        lines.extend([f'(setq CADENT (handent "{handle}") CADOLD "{old}" CADNEW "{new}")',
           '(setq CADDATA (if CADENT (entget CADENT)) CADTXT (cdr (assoc 1 CADDATA)))',
           '(setq CADLAYER (if CADDATA (tblsearch "LAYER" (cdr (assoc 8 CADDATA)))))',
           f'(setq CADOK (and CADTXT (= (cdr (assoc 0 CADDATA)) "{kind}") (assoc 410 CADDATA) (/= (cdr (assoc 67 CADDATA)) 1) (not (assoc 3 CADDATA)) CADLAYER (= 0 (logand 5 (cdr (assoc 70 CADLAYER)))) (> (cdr (assoc 62 CADLAYER)) 0)))',
           '(setq CADPOS (if CADOK (vl-string-search CADOLD CADTXT)))',
           '(setq CADOK (and CADPOS (not (vl-string-search "%<" CADTXT)) (not (vl-string-search CADOLD CADTXT (1+ CADPOS)))))',
           '(if CADOK (setq CADVAL (vl-string-subst CADNEW CADOLD CADTXT)))',
           '(progn (if (and CADOK (< (strlen CADVAL) 240) (entmod (subst (cons 1 CADVAL) (assoc 1 CADDATA) CADDATA)) (= (cdr (assoc 1 (entget CADENT))) CADVAL)) (princ (strcat "CADNOTE-" "OK-" (cdr (assoc 5 CADDATA)))) (princ "CADNOTE-FAILED")) (princ))'])
    return lines,['CADNOTE-OK-'+h for h in keys]

def console_script(args):
    seq=(['_.TILEMODE','1'] if args.paper else [])+['_.UCS','_World']
    seq+=getattr(args,'revision',[])
    if args.mode=='publish':
        seq+=['_.ZOOM','_Extents','_.SAVEAS','_2018','drawing.dwg']
    if args.paper:
        w,h={'A0':(1189,841),'A1':(841,594),'A2':(594,420),'A3':(420,297),'A4':(297,210)}[args.paper]
        x,y=args.origin
        paper=f'ISO full bleed {args.paper} ({h}.00 x {w}.00 毫米)'
        seq+=['_.-PLOT','_Yes','','DWG To PDF.pc3',paper,'_Millimeters','_Landscape',
              '_No','_Window','_non',f'{x},{y}','_non',f'{x+w},{y+h}','1=1','_Center',
              '_Yes','monochrome.ctb','_Yes','_As','plot.pdf','_Yes' if args.mode=='publish' else '_No','_Yes']
        if args.mode=='publish':seq+=['_.QSAVE']
    seq+=['_.DXFOUT','readback.dxf','16','_.QUIT','_Yes']
    return '\r\n'.join(seq)+'\r\n'

def identity(p):
    return dict(pid=p.pid,created=p.create_time(),exe=p.exe())

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('mode',choices=['inspect','publish','nx'])
    ap.add_argument('input',type=Path)
    ap.add_argument('run',type=Path,help='fresh absolute run directory')
    ap.add_argument('--text-plan',type=Path,help='DWG-only note edit plan with dwg_sha256 and edits')
    ap.add_argument('--paper',choices=['A0','A1','A2','A3','A4'],help='landscape model-space window, paper mm 1:1')
    ap.add_argument('--origin',nargs=2,type=float,default=[0,0])
    ap.add_argument('--exe',type=Path)
    ap.add_argument('--step',action='store_true')
    ap.add_argument('--parts',action='store_true',help='include sibling .prt dependencies')
    ap.add_argument('--sheet',help='NX drawing sheet to export as DWG')
    ap.add_argument('--three-views',action='store_true',help='NX standalone mm part to separate A2 PRT and DWG')
    ap.add_argument('--timeout',type=int,default=120)
    a=ap.parse_args()
    src=a.input.resolve(strict=True); out=a.run.resolve()
    nx=a.mode=='nx'
    if not a.run.is_absolute() or out.exists():ap.error('Use a new absolute directory')
    ext=src.suffix.lower()
    if ext not in (['.prt'] if nx else ['.dwg','.dxf']):ap.error('Wrong input type')
    if nx and a.paper or not nx and (a.parts or a.sheet or a.step):ap.error('Invalid mode/options')
    if a.three_views and (not nx or a.sheet or a.parts or a.step):ap.error('Use --three-views on a single NX part by itself')
    if not all(abs(v)<1e8 for v in a.origin) or not 1<=a.timeout<=900:ap.error('Invalid limits')
    exe=(a.exe or (Path(os.environ['UGII_BASE_DIR'])/'NXBIN/run_journal.exe' if nx else acad_path())).resolve(strict=True)
    if exe.name.lower()!=('run_journal.exe' if nx else 'accoreconsole.exe'):ap.error('Invalid native executable')
    inputs=[src]+([p for p in src.parent.glob('*.prt') if p!=src] if a.parts else [])
    if any(not p.is_file() for p in inputs) or sum(p.stat().st_size for p in inputs)>=100*1024**2:
        ap.error('Check files and total size before staging a large job')
    records=list(map(digest,inputs))
    confirmations=[]
    if a.text_plan:
        if a.mode!='publish' or ext!='.dwg':ap.error('Use --text-plan only with publish and DWG')
        if a.text_plan.stat().st_size>100000:ap.error('Unexpectedly large note plan')
        a.revision,confirmations=text_revision(json.loads(a.text_plan.read_text(encoding='utf-8-sig')),records[0]['sha256'])
    active=[]
    for proc in psutil.process_iter(['name','pid','create_time']):
        if (proc.info['name'] or '').lower() in ['ugraf.exe','run_journal.exe','acad.exe','accoreconsole.exe']:
            active.append(proc.info)
    if any(v['name'].lower()==exe.name.lower() for v in active):raise RuntimeError('A batch instance is in use')
    free=shutil.disk_usage(next(p for p in out.parents if p.exists())).free
    if free<2*1024**3 or psutil.virtual_memory().available<2*1024**3:raise RuntimeError('Insufficient free disk or memory')
    out.mkdir(parents=True,exist_ok=False)
    work=out/'input';work.mkdir()
    for f in inputs:
        dest=work/(f.name if nx else 'source'+ext)
        shutil.copyfile(f,dest)
        if digest(dest)['sha256']!=records[inputs.index(f)]['sha256']:raise ValueError('Copy mismatch')
    scripts=[Path(__file__).resolve()]
    if a.text_plan:scripts.append(a.text_plan.resolve())
    if nx:
        journal=HERE/'nx_source.py';scripts.append(journal)
        command=[str(exe),str(journal),'-args',str(work/src.name),str(out),'views' if a.three_views else 'step' if a.step else 'info',a.sheet or '-']
        expected=['source.json']+(['exchange.stp'] if a.step else [])+(['sheet.dwg'] if a.sheet or a.three_views else [])+(['projection.prt'] if a.three_views else [])
    else:
        scr=out/'batch.scr';scr.write_bytes(console_script(a).encode('gbk'));scripts.append(scr)
        command=[str(exe),'/i',str(work/('source'+ext)),'/s',str(scr)]
        expected=['readback.dxf']+(['drawing.dwg'] if a.mode=='publish' else [])+(['plot.pdf'] if a.paper else [])
    meta=dict(id=out.name,utc=datetime.now(timezone.utc),mode=a.mode,inputs=records,program=digest(exe),
        version=version(exe.parent/'ugraf.exe' if nx else exe),code=list(map(digest,scripts)),
        axes='WCS, mm expected; XY sheet, origin '+str(a.origin)+'; check drawing units and view scale',
        domain='copied mechanical drawing/model only; no fluid region, BCs, mesh or iterations',
        purpose='read native geometry/annotations'+(' and export' if a.mode!='inspect' or a.paper else ''),
        limits=dict(seconds=a.timeout,ram_MiB=4096,run_MiB=90,min_free_MiB=1024),
        gui='noninteractive journal / Core Console for scripted reproducibility on private copies; no UI actions',
        ownership='only direct child, PID and creation time recorded',active=active,free=free,
        command=command,cwd=out,expected=expected)
    dump(out/'registration.json',meta)
    start=time.monotonic();result={'ok':False};logpath=out/'console.bin'
    try:
        with logpath.open('wb') as log,(out/'samples.jsonl').open('w') as sample:
            proc=subprocess.Popen(command,cwd=out,stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT,
                                  creationflags=subprocess.CREATE_NO_WINDOW)
            owned=psutil.Process(proc.pid);result['owner']=identity(owned)
            dump(out/'owner.json',result['owner'])
            while proc.poll() is None:
                try:
                    rss=owned.memory_info().rss;dt=time.monotonic()-start
                    disk=sum(f.stat().st_size for f in out.rglob('*') if f.is_file())
                    row=dict(seconds=round(dt,3),rss=rss,bytes=disk,free=shutil.disk_usage(out).free)
                    sample.write(json.dumps(row)+'\n');sample.flush()
                    if dt>a.timeout or rss>4096*1024**2 or disk>90*1024**2 or row['free']<1024**3:
                        result['stop']='budget'
                        if owned.is_running() and identity(owned)==result['owner']:proc.terminate()
                        proc.wait(timeout=10);break
                except (psutil.NoSuchProcess,FileNotFoundError):pass
                time.sleep(.4)
            result['exit']=proc.wait()
        raw=logpath.read_bytes()
        encoding='utf-16-le' if raw.count(b'\x00')>len(raw)//8 else 'utf-8'
        summary=raw.decode(encoding,errors='replace').replace('\x00','')
        (out/'console.txt').write_text(summary,encoding='utf-8')
        result['files']=[digest(out/f) for f in expected if (out/f).is_file() and (out/f).stat().st_size>0]
        result['ok']=len(result['files'])==len(expected) and result['exit']==0 and 'stop' not in result
        if confirmations:
            seen=re.findall(r'CADNOTE-OK-([0-9A-F]+)',summary)
            result['confirmed_notes']=seen
            result['ok']=result['ok'] and sorted('CADNOTE-OK-'+h for h in seen)==sorted(confirmations)
    finally:
        result['seconds']=round(time.monotonic()-start,2)
        result['after']=list(map(digest,inputs))
        result['unchanged']=records==result['after']
        result['ok']=result['ok'] and result['unchanged']
        dump(out/'result.json',result)
    print(out,'transport',result['ok'],'seconds',result['seconds'],'unchanged',result['unchanged'])
    if not result['ok']:sys.exit(2)
if __name__=='__main__':main()
