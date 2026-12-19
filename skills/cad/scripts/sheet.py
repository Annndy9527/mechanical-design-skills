"""Landscape model-space sheet. Coordinates after projection are paper mm."""
from pathlib import Path
from collections import Counter
import json, math, hashlib
import ezdxf
from ezdxf.enums import TextEntityAlignment as Align

PAPER={'A0':(1189,841),'A1':(841,594),'A2':(594,420),'A3':(420,297),'A4':(297,210)}
# widths in hundredths of a millimetre. Keep ACI 7 for unambiguous monochrome plots.
LAYERS={'OUT':(50,'Continuous'),'THIN':(25,'Continuous'),'CENTER':(25,'GB_AXIS'),
        'HIDDEN':(25,'GB_HID'),'CUT':(70,'Continuous'),'HATCH':(25,'Continuous'),
        'DIM':(25,'Continuous'),'NOTE':(25,'Continuous'),'ITEM':(25,'Continuous'),
        'FRAME':(50,'Continuous'),'TABLE':(25,'Continuous'),'REF':(25,'Continuous')}
def pt(v):return tuple(float(x) for x in v[:2])

class Sheet:
    def __init__(self,size,title,number,scale,*,subject='机械设计',stage='试绘',material='待定',rev='01',sources=()):
        self.size=size;self.w,self.h=PAPER[size]
        self.doc=d=ezdxf.new('R2018',units=4)
        self.m=d.modelspace()
        d.header['$MEASUREMENT']=1;d.header['$LTSCALE']=1.;d.header['$LWDISPLAY']=1
        d.header['$DIMASSOC']=1
        d.linetypes.add('GB_AXIS',pattern=[20.5,16,-2,.5,-2])
        d.linetypes.add('GB_HID',pattern=[6,4,-2])
        for key,(width,linetype) in LAYERS.items():
            d.layers.add(key,color=7,linetype=linetype,lineweight=width)
        for key,font,family in [('HAN','simsun.ttc','SimSun'),('NUM','times.ttf','Times New Roman')]:
            style=d.styles.add(key,font=font)
            style.set_extended_font_data(family)
        d.dimstyles.new('GB-MM',dxfattribs=dict(dimtxsty='NUM',dimtxt=5 if size=='A0' else 3.5,dimtad=1,dimgap=.9,
                           dimasz=4 if size=='A0' else 3,dimexo=1.0,dimexe=2,dimdec=2,dimzin=8,dimdsep=46,
                           dimtih=0,dimtoh=0,dimlfac=1.,dimscale=1.,dimclrd=256,dimclre=256,
                           dimclrt=256,dimlwd=25,dimlwe=25,dimtmove=2))
        self.margin=10 if size in ('A0','A1') else 5
        self.right=self.w-self.margin;self.bottom=self.margin
        self.meta=dict(paper=size,mm=[self.w,self.h],sources=[{'path':str(x),'sha256':hashlib.sha256(Path(x).read_bytes()).hexdigest()} for x in sources],
                       id=number,views=[],dimensions=[],items=[],notes=[],flags=['draft','no_live_link_to_prt'])
        self.rect(25,self.bottom,self.right,self.h-self.margin,'FRAME')
        x,y=self.right-180,self.bottom
        self.title_block(x,y,title,number,subject,stage,material,rev,scale,size)
    def title_block(self,x,y,title,number,subject,stage,material,rev,scale,size):
        self.rect(x,y,self.right,y+54,'FRAME')
        self.line((x+55,y),(x+55,y+54),'TABLE')
        self.line((x+132,y),(x+132,y+54),'TABLE')
        self.line((x+55,y+17),(x+132,y+17),'TABLE')
        self.line((x,y+28),(x+55,y+28),'TABLE')
        self.line((x+150,y),(x+150,y+54),'TABLE')
        for i,(key,v) in enumerate([('图幅',size),('图样',stage),('材料',material),('版次',rev),('比例',scale)]):
            cy=y+5.4+i*10.8
            if i:self.line((x+132,cy-5.4),(x+180,cy-5.4),'TABLE')
            self.text(key,x+141,cy,3.5);self.text(v,x+165,cy,3.5)
        self.text(subject,x+27.5,y+41,4.5)
        self.text('机械工程图',x+27.5,y+14,4)
        self.text(title,x+93.5,y+35,6.5)
        self.text(number,x+93.5,y+8.5,4.6,font='NUM')
    def line(self,p,q,layer='THIN'):
        if math.dist(p,q)>1e-6:return self.m.add_line(p,q,dxfattribs={'layer':layer})
    def chain(self,pts,layer='THIN',close=False):
        return self.m.add_lwpolyline(pts,close=close,dxfattribs={'layer':layer})
    def rect(self,x,y,a,b,layer='THIN'):
        return self.chain([(x,y),(a,y),(a,b),(x,b)],layer,True)
    def text(self,s,x,y,h=3.5,align='c',layer='NOTE',font='HAN',rot=0):
        t=self.m.add_text(str(s),dxfattribs={'layer':layer,'style':font,'height':h,'rotation':rot})
        t.set_placement((x,y),align={'l':Align.MIDDLE_LEFT,'r':Align.MIDDLE_RIGHT,'c':Align.MIDDLE_CENTER}[align])
        return t
    def dim(self,p,q,offset,axis='x',scale=1,*,prefix='',suffix='',digits=2,location=None):
        """offset is an absolute paper ordinate (x for vertical). Extension points are paper XY."""
        if scale<=0:raise ValueError('Invalid view scale')
        override={'dimlfac':1/scale,'dimdec':digits}
        args=dict(dimstyle='GB-MM',text=prefix+'<>'+suffix,override=override,dxfattribs={'layer':'DIM'})
        if axis=='aligned':
            obj=self.m.add_aligned_dim(p,q,offset,**args)
            mm=math.dist(p,q)/scale
        elif axis in ('x','y'):
            i=int(axis=='y')
            obj=self.m.add_linear_dim((offset,p[1]) if i else (p[0],offset),p,q,angle=i*90,**args)
            mm=abs(p[i]-q[i])/scale
        else:raise ValueError('Unknown dimension direction')
        if mm<1e-5:raise ValueError('Zero dimension')
        if location is not None:obj.set_location(location)
        obj.render();e=obj.dimension
        self.meta['dimensions'].append(dict(mm=round(mm,6),scale=scale,handle=e.dxf.handle,axis=axis))
        return e
    def leader(self,start,knee,end,label,*,item=False,h=4):
        x,y=knee
        if item:
            self.m.add_circle(start,.68,dxfattribs={'layer':'ITEM'})
        else:
            dx,dy=x-start[0],y-start[1];d=math.hypot(dx,dy)
            dx/=d;dy/=d
            self.m.add_solid([start,(start[0]+dx*3-dy*.48,start[1]+dy*3+dx*.48),
                            (start[0]+dx*3+dy*.48,start[1]+dy*3-dx*.48)],dxfattribs={'layer':'DIM'})
        layer='ITEM' if item else 'DIM'
        self.chain([start,knee,(end,y)],layer)
        self.text(str(label),(x+end)/2,y+h*.78,h,layer=layer,font='NUM' if item else 'HAN')
    def notes(self,x,y,lines,heading='技术要求',h=3.5,pitch=9):
        self.text(heading,x,y,h*1.43,'l')
        for i,s in enumerate(lines,1):
            self.text(s,x,y-3-i*pitch,h,'l')
        self.meta['notes'].extend(lines)
    def bom(self,rows,*,pitch=12):
        """Rows (item, name, quantity, remark, list of occurrence paths)."""
        if [r[0] for r in rows]!=list(range(1,len(rows)+1)):raise ValueError('BOM order')
        keys=[k for _,_,_,_,ks in rows for k in ks]
        if len(keys)!=len(set(keys)) or any(r[2]!=len(r[4]) for r in rows):raise ValueError('Duplicate occurrence or quantity')
        x,y=self.right-180,self.bottom+54
        top=y+pitch*(1+len(rows))
        if top>self.h-self.margin:raise ValueError('BOM overflow')
        cols=[0,15,82,100,180]
        self.rect(x,y,x+180,top,'FRAME')
        for u in cols[1:-1]:self.line((x+u,y),(x+u,top),'TABLE')
        for i,row in enumerate([('序号','名称','数量','标记或说明')]+[r[:4] for r in rows]):
            if i:self.line((x,y+i*pitch),(x+180,y+i*pitch),'TABLE')
            for u,v,val in zip(cols,cols[1:],row):self.text(val,x+(u+v)/2,y+(i+.5)*pitch,3.5)
        self.meta['items']=rows
    def save(self,path):
        path=Path(path);meta=path.with_suffix('.json')
        if meta.exists() or path.exists() or path.suffix.lower()!='.dxf':raise FileExistsError(path)
        self.doc.set_modelspace_vport(height=self.h*1.07,center=(self.w*.5,self.h*.5))
        self.doc.saveas(path)
        self.meta['sha256']=hashlib.sha256(path.read_bytes()).hexdigest()
        meta.write_text(json.dumps(self.meta,ensure_ascii=False,indent=2),encoding='utf-8')

class View:
    """Orthographic camera. normal points toward observer, right is horizontal on paper."""
    def __init__(self,sheet,name,normal,right,origin,scale=1,reference=(0,0,0)):
        import numpy as np
        def norm(v):return np.asarray(v,dtype=float)/np.linalg.norm(v)
        n=norm(normal);y=norm(np.cross(n,right));x=np.cross(y,n)
        if not np.isfinite(y).all() or scale<=0:raise ValueError('Bad camera')
        self.n=tuple(n);self.x=tuple(x);self.y=tuple(y)
        self.s=sheet;self.k=scale;self.o=origin;self.ref=reference
        self.data=dict(name=name,normal=self.n,right=self.x,up=self.y,scale=scale,origin=origin,reference=reference)
        self.s.meta['views'].append(self.data)
    def xy(self,u,v):
        return self.o[0]+self.k*u,self.o[1]+self.k*v
    def uv(self,p):
        return tuple(sum(a*b for a,b in zip(p,v)) for v in (self.x,self.y))
    def point(self,p):
        return self.xy(*self.uv(tuple(a-b for a,b in zip(p,self.ref))))
    def draw(self,shape,hidden=False,layer='OUT'):
        from model import linework
        if 'entities' in self.data: raise ValueError('Use a compound for joint visibility')
        a,b=self.uv(self.ref);counts=Counter();self._outline=[];self.shape=shape
        for hid,g in linework(shape,self.n,self.x,hidden,tol=.009/max(1,self.k)):
            attr={'layer':'HIDDEN' if hid else layer}
            m=self.s.m;typ=g[0];counts[attr['layer']+'_'+typ]+=1
            p=self.xy(g[1]-a,g[2]-b)
            if typ=='line':e=m.add_line(p,self.xy(g[3]-a,g[4]-b),dxfattribs=attr)
            elif typ=='arc':e=m.add_arc(p,g[3]*self.k,g[4],g[5],dxfattribs=attr)
            elif typ=='circle':e=m.add_circle(p,g[3]*self.k,dxfattribs=attr)
            else:
                pts=[self.xy(x-a,y-b) for x,y in zip(g[1::2],g[2::2])]
                e=self.s.chain(pts,attr['layer'])
            if not hid and e:self._outline.append(e)
        if not counts:raise ValueError('No projected edges')
        self.data['entities']=counts
        return self
    def item(self,num,shapes,target,through,knee,side=1,*,h=6,width=19):
        from model import front_hits
        hits=front_hits(getattr(self,'cut_parts',shapes),through,self.n)
        if hits!=[target]:raise ValueError(f'{target} item anchor intersects {hits}')
        p=self.point(through)
        self.s.leader(p,knee,knee[0]+side*width,num,item=True,h=h)
        self.s.meta.setdefault('leaders',[]).append(dict(item=num,anchor=p,view=self.data['name'],front=target,through=through))
    def check_rim(self,shape,*,supplement=False):
        """Compare exact HLR against an independently tessellated outer silhouette."""
        from model import perimeter
        from shapely import LineString,MultiLineString,Point
        from ezdxf.path import make_path
        paths=[]
        for e in self._outline:
            pts=[tuple(v)[:2] for v in make_path(e).flattening(.004)]
            if len(pts)>1:paths.append(LineString(pts))
        lines=MultiLineString(paths)
        gaps=[]
        for ring in perimeter(shape,self.point,.007/self.k):
            xy=list(ring.coords)
            def uncovered(p,q):
                mid=Point((p[0]+q[0])/2,(p[1]+q[1])/2)
                return lines.distance(mid)>.025 or lines.distance(Point(p))>.03 or lines.distance(Point(q))>.03
            run=[]
            for p,q in zip(xy,xy[1:]):
                if uncovered(p,q):
                    if not run:run.append(p)
                    run.append(q)
                elif run:
                    gaps.append(run);run=[]
            if run:gaps.append(run)
        self.data['silhouette']={'approximate_additions':supplement,'deflection_mm':.007/self.k,
                                'detected_lengths_paper_mm':[round(LineString(r).length,4) for r in gaps]}
        if supplement:
            for r in gaps:self.s.chain(r,'OUT')
        return gaps
    def section(self,items,level,*,uncut=(),hidden=False,spacing=3,hatches=None):
        """items maps occurrence IDs to world shapes. Opposite hatch directions for adjacent items."""
        from model import slice_part,compound
        axis=max(range(3),key=lambda i:abs(self.n[i]))
        if abs(self.n[axis])<.9999999:raise ValueError('Use an axial cut plane')
        sign=1 if self.n[axis]>0 else -1
        remain=[];counts={};self.cut_parts={}
        for i,(key,s) in enumerate(items.items()):
            obj,faces=(s,[]) if key in uncut else slice_part(s,axis,sign,level)
            if obj is not None:
                remain.append(obj);self.cut_parts[key]=obj
            counts[key]=len(faces)
            for loops in faces:
                hatch=self.s.m.add_hatch(color=7,dxfattribs={'layer':'HATCH'})
                angle,pitch=(hatches or {}).get(key,(90*(i%2),spacing))
                if pitch<=0:raise ValueError('Invalid hatch pitch')
                hatch.set_pattern_fill('ANSI31',color=7,angle=angle,style=0,scale=pitch/3.175)
                for j,ring in enumerate(loops):
                    hatch.paths.add_polyline_path([self.point(v) for v in ring],is_closed=True,flags=1 if not j else 16)
        if not any(counts.values()):raise ValueError('No cross section through selected solids')
        self.data.update(cut_axis=axis,level=level,hatch_regions=counts,uncut=list(uncut),hatches=hatches or {})
        return self.draw(compound(remain),hidden)
