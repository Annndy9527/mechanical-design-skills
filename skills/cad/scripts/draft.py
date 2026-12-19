"""Run a single-solid A2 proof end to end. Re-open the saved DWG and verify repeat output."""
from pathlib import Path
import argparse,hashlib,json,subprocess,sys

HERE=Path(__file__).resolve().parent

def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('source',type=Path)
    p.add_argument('output',type=Path,help='new absolute directory')
    p.add_argument('--title',required=True);p.add_argument('--number',required=True)
    p.add_argument('--cad-python', type=Path, default=Path(sys.executable),
                   help='Python with CAD libraries (defaults to the current interpreter)')
    p.add_argument('--use-step',action='store_true',help='PRT to STEP instead of importing native view lines')
    p.add_argument('--rim',action='store_true');p.add_argument('--hidden',action='store_true')
    a=p.parse_args()
    obj=a.source.resolve(strict=True);out=a.output.resolve()
    if out.exists() or not a.output.is_absolute():p.error('Supply a new absolute output directory')
    ext=obj.suffix.lower()
    if ext not in ('.step','.stp','.prt') or not obj.is_file():p.error('Use a single STEP or NX part')
    if not a.cad_python.is_file():p.error('CAD environment unavailable')
    if obj.stat().st_size>=100*1024**2:p.error('Check the large input and resource budget separately')
    if not 1<=len(a.title)<=8 or not 1<=len(a.number)<=18 or any(ord(c)<32 for c in a.title+a.number):
        p.error('Use a short title (1-8) and drawing number (1-18)')
    nx=ext=='.prt' and not a.use_step
    if nx and (a.rim or a.hidden):p.error('The options --hidden and --rim require STEP or --use-step')
    out.mkdir(parents=True,exist_ok=False)
    meta=dict(source=str(obj),sha256=sha(obj),status='running',commands=[],
              scripts={f.name:sha(f) for f in HERE.glob('*.py')})
    def save():
        (out/'proof.json').write_text(json.dumps(meta,ensure_ascii=False,indent=2),encoding='utf8')
    def run(script,*args):
        python=a.cad_python if script in ('project','model','dxf_ops') else sys.executable
        cmd=list(map(str,[python,'-X','utf8','-B',HERE/(script+'.py'),*args]))
        entry=dict(command=cmd)
        meta['commands'].append(entry);save()
        result=subprocess.run(cmd,cwd=out)
        entry['exit']=result.returncode;save()
        result.check_returncode()
    save()
    try:
        extra=[]
        step=obj
        if ext=='.prt':
            run('native','nx',obj,out/'model','--step','--timeout',180)
            step=out/'model/exchange.stp'
        run('model',step,out/'geometry.json')
        if json.loads((out/'geometry.json').read_text(encoding='utf8'))['solids']!=1:
            raise ValueError('Multiple solids. Use an assembly or multi-body recipe')
        if nx:
            run('native','nx',obj,out/'views','--three-views','--timeout',180)
            run('native','inspect',out/'views/sheet.dwg',out/'curves')
            extra=['--nx-json',out/'views/source.json','--nx-dxf',out/'curves/readback.dxf']
        if a.rim:extra+=['--rim']
        if a.hidden:extra+=['--hidden']
        run('project',step,out/'review.dxf','--title',a.title,'--number',a.number,*extra)
        run('native','publish',out/'review.dxf',out/'cad','--paper','A2')
        run('native','inspect',out/'cad/drawing.dwg',out/'reopen','--paper','A2')
        run('dxf_ops',out/'reopen/readback.dxf',out/'dxf-check.json','--against',out/'review.dxf','--sheet',out/'review.json')
        run('plot_check',out/'cad/plot.pdf',out/'pdf-check.json','--sheet',out/'review.json','--repeat',out/'reopen/plot.pdf')
        if sha(obj)!=meta['sha256']:raise ValueError('Original changed during drafting')
        meta['status']='automatic_checks_passed_visual_review_required'
        meta['deliverables']={f:sha(out/f) for f in ['cad/drawing.dwg','cad/plot.pdf']+(['views/projection.prt'] if nx else [])}
    finally:
        if meta['status']=='running':meta['status']='incomplete'
        save()
    print(meta['status'],out/'cad')

if __name__=='__main__':main()
