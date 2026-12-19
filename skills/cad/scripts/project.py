"""Create an A2 first-angle review sheet. Choose STEP HLR or the verified NX --three-views geometry."""
import argparse,hashlib,json,math
from pathlib import Path
from collections import Counter
import ezdxf
from ezdxf import bbox
from model import read,box,walk,TopAbs_SOLID
from sheet import Sheet,View
X=(1,0,0);Y=(0,1,0);Z=(0,0,1)
CAMERAS={'Front':((0,-1,0),X,(0,2)),'Right':(X,Y,(1,2)),'Top':(Z,X,(0,1))}

def load(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))

def verified(file):
    reg=load(file.parent/'registration.json');result=load(file.parent/'result.json')
    matches=[x for x in result['files'] if Path(x['path']).resolve()==file.resolve()]
    if not result['ok'] or len(matches)!=1 or matches[0]['sha256']!=hashlib.sha256(file.read_bytes()).hexdigest():
        raise ValueError('Stale or unverified native output '+str(file))
    return reg['inputs'][0]['sha256']

def bounds(elems):
    b=bbox.extents(elems)
    if not b.has_data:raise ValueError('Missing geometry')
    return b.extmin.x,b.extmin.y,b.extmax.x,b.extmax.y

def import_nx(s,step,data,dxf):
    if verified(step)!=verified(data) or verified(dxf)!=hashlib.sha256((data.parent/'sheet.dwg').read_bytes()).hexdigest():
        raise ValueError('STEP, native views and DXF must have the same source')
    verified(data.parent/'sheet.dwg')
    facts=load(data);record=facts['projection'];sh=facts['sheets'][0]
    if (facts['units']!='mm' or sh['stale'] or any(v['stale'] for v in sh['views']) or
        [sh['width'],sh['height']]!=[594,420] or [e[0] for e in record['plan']]!=list(CAMERAS)):
        raise ValueError('Expect current VIEW_A2 from native.py --three-views')
    doc=ezdxf.readfile(dxf)
    if doc.units!=4:raise ValueError('Expected mm')
    def key(b):return tuple(round(x,3) for x in b)
    frames=Counter()
    for x,y,u,v in [*record['borders'],(0,0,594,420)]:
        frames.update(map(key,[(x,y,x,v),(x,v,u,v),(u,y,u,v),(x,y,u,y)]))
    groups={name:[] for name in CAMERAS}
    for ent in doc.modelspace():
        if ent.dxftype() not in {'ARC','SPLINE','CIRCLE','LINE','ELLIPSE','LWPOLYLINE'}:
            raise ValueError('Unexpected entity. Use a custom recipe for existing drawings.')
        b=bounds([ent])
        if ent.dxftype()=='LINE' and ent.dxf.color==8 and frames[key(b)]:
            frames[key(b)]-=1;continue
        views=[name for (name,_,_),(x,y,u,v) in zip(record['plan'],record['borders'])
               if b[0]>=x-.01 and b[1]>=y-.01 and b[2]<=u+.01 and b[3]<=v+.01]
        if len(views)!=1:raise ValueError('Unassigned or ambiguous curve '+ent.dxf.handle)
        ent=ent.copy()
        ent.dxf.layer='HIDDEN' if ent.dxf.linetype.lower() not in ('bylayer','continuous','byblock') else 'OUT'
        ent.dxf.color=256;ent.dxf.lineweight=-1;ent.dxf.linetype='BYLAYER'
        ent.dxf.discard('true_color')
        s.m.add_foreign_entity(ent)
        groups[views[0]].append(ent)
    if any(frames.values()):raise ValueError('Not all 16 NX border lines identified')
    return groups

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('step',type=Path);p.add_argument('out',type=Path)
    p.add_argument('--title',required=True);p.add_argument('--number',required=True)
    p.add_argument('--nx-json',type=Path);p.add_argument('--nx-dxf',type=Path)
    p.add_argument('--hidden',action='store_true',help='STEP only')
    p.add_argument('--rim',action='store_true',help='STEP only, use tessellated supplemental edges')
    a=p.parse_args()
    if bool(a.nx_json)!=bool(a.nx_dxf) or a.nx_json and (a.rim or a.hidden):p.error('Use both NX inputs or neither. --rim and --hidden are STEP only.')
    if len(a.title)>8 or len(a.number)>18:p.error('Shorten the title or drawing number to fit the sample title block')
    part=read(a.step)
    if len(list(walk(part,TopAbs_SOLID)))!=1:raise ValueError('Use an assembly recipe for multiple solids')
    b=box(part);d=[b[i+3]-b[i] for i in range(3)];ref=[b[i]+d[i]/2 for i in range(3)]
    dx,dy,dz=d
    if a.nx_json:
        rec=load(a.nx_json)['projection'];k=rec['scale'];plan=rec['plan'];sources=(a.step,a.nx_json,a.nx_dxf)
    else:
        k=next((v for v in (10.,5.,2.,1.,.5,.2,.1,.05) if v*(dx+dy)<=450 and v*(dz+dy)<=250),None)
        if k is None:raise ValueError('Select a larger sheet')
        plan=[('Front',308+dy*k/2+29,234+dy*k/2+24),('Right',308-dx*k/2-29,234+dy*k/2+24),
              ('Top',308+dy*k/2+29,234-dz*k/2-24)]
        sources=(a.step,)
    scale=f'{max(k,1):g}:{max(1/k,1):g}'
    s=Sheet('A2',a.title,a.number,scale,stage='校样',sources=sources)
    s.meta['method']='NX curves' if a.nx_json else 'OCCT projection'
    s.meta['model_bounds']=b
    nx=import_nx(s,*sources) if a.nx_json else {}
    for name,x,y in plan:
        normal,right,(i,j)=CAMERAS[name]
        v=View(s,name,normal,right,(x,y),k,ref)
        if nx:
            group=nx[name]
            v.data['entities']=Counter(e.dxftype() for e in group)
        else:
            start=len(s.m)
            v.draw(part,hidden=a.hidden)
            if a.rim:v.check_rim(part,supplement=True)
            group=[e for e in list(s.m)[start:] if e.dxf.layer=='OUT']
        l,bt,r,t=bounds(group)
        err=max(abs(r-l-d[i]*k),abs(t-bt-d[j]*k))
        if err>.04 or abs((r+l)/2-x)>.04 or abs((t+bt)/2-y)>.04:
            raise ValueError(f'{name}: projected envelope differs from STEP, check view and scale. {err:.3f} mm on paper')
        if l<31 or r>558 or t>387 or bt<65:raise ValueError('Use a smaller scale or custom placement')
        v.data['max_span_error_paper_mm']=round(err,5)
        if name in ('Front','Right'):
            s.dim((l,t),(r,t),t+16,scale=k,prefix='(',suffix=')')
        if name=='Front':
            s.dim((r,bt),(r,t),r+15,'y',k,prefix='(',suffix=')')
    s.notes(42,49,['第一角投影。括号内为模型外形参考尺寸，单位为毫米。','孔槽、基准、配合与制造要求需另行标注。'],
            heading='视图校核',h=3.5,pitch=10)
    s.save(a.out)
    print(s.meta['method'],scale,d)

if __name__=='__main__':main()
