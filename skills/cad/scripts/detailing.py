"""Editable title, parts list, section markers and native leaders for review drawings."""
from collections import Counter
from math import dist
from ezdxf.math import Vec2
from ezdxf.render.mleader import HorizontalConnection as HC,ConnectionSide,TextAlignment
from sheet import Sheet,View

class Drawing(Sheet):
    def title_block(self,x,y,title,number,subject,stage,material,rev,scale,size):
        self.large=size in ('A0','A1')
        self.tw=206 if self.large else 180
        self.bom_base=y+54
        x=self.right-self.tw
        self.doc.dimstyles.get('GB-MM').update_dxf_attribs(dict(dimtxt=7 if self.large else 3.5,
            dimasz=4.5 if self.large else 3,dimexo=1.1,dimexe=2.2,dimgap=1.0))
        self.meta['title']=dict(name=title,number=number,subject=subject,stage=stage,rev=rev,scale=scale)
        self.meta['profile']='review'
        self.rect(x,y,self.right,y+54,'FRAME')
        a=65 if self.large else 57
        b=self.tw-52
        def line(x1,y1,x2,y2,weight='TABLE'):self.line((x+x1,y+y1),(x+x2,y+y2),weight)
        def text(value,h,k,height=3.5,font='HAN'):self.text(value,x+h,y+k,height,font=font)
        for h in (a,b):line(h,0,h,54,'FRAME')
        for h in (16,a-19):line(h,0,h,40)
        for k in (10,20,30,40):line(0,k,a,k)
        for i,key in enumerate(['审核','校对','制图']):
            text(key,8,5+10*i,3)
        for h,key in [(8,'栏别'),((16+a-19)/2,'签名'),(a-9.5,'日期')]:text(key,h,35,3)
        text(subject,a/2,47,4.4 if self.large else 3.8)
        line(a,16,b,16)
        text(number,(a+b)/2,8,5 if self.large else 4.3,'NUM')
        text(title,(a+b)/2,35,min(6.5,(b-a-5)/(1.4*max(1,len(title)))))
        line(b+18,0,b+18,54)
        for i,(tag,val) in enumerate([('图样',stage),('图幅',size),('材料',material),('版本',rev),('比例',scale)]):
            if i:line(b,10.8*i,self.tw,10.8*i)
            text(tag,b+9,5.4+i*10.8,3)
            text(val,b+35,5.4+i*10.8,3.4)
        for name in ('PARTS','SPEC','SECTION'):
            self.doc.layers.add(name,color=7,linetype='Continuous',lineweight=25)
    def leader(self,start,knee,end,label,*,item=False,h=4):
        """Use the leader's own underlined MTEXT, so moving its label retains the arrow."""
        name='ITEM' if item else 'DIM'
        builder=self.m.add_multileader_mtext('Standard',dxfattribs={'layer':name})
        right=end>knee[0]
        builder.set_content(str(label),color=7,char_height=h,style='NUM' if item else 'HAN',
                            alignment=TextAlignment.left if right else TextAlignment.right)
        builder.set_connection_properties(landing_gap=.3,dogleg_length=.7)
        builder.set_connection_types(left=HC.bottom_of_bottom_line_underline,right=HC.bottom_of_bottom_line_underline)
        builder.set_leader_properties(color=7,linetype='Continuous',lineweight=25)
        builder.set_arrow_properties('DOT' if item else '',size=1.6 if item else 3.)
        builder.add_leader_line(ConnectionSide.left if right else ConnectionSide.right,[Vec2(start)])
        builder.build(Vec2(knee[0],knee[1]+1.2*h))
        ml=builder.multileader
        self.meta.setdefault('callouts',[]).append(dict(text=str(label),layer=name,anchor=start,
            insert=[knee[0],knee[1]+1.2*h],height=h,side=1 if right else -1))
        return ml
    def parts(self,rows,all_paths,*,split,pitch=10.5):
        """Rows are (id,name,material,designation,remark,paths). First bank at bottom right."""
        all_paths=list(all_paths)
        ids=[r[0] for r in rows]
        if not rows or ids!=list(range(1,len(rows)+1)) or not 0<split<=len(rows):raise ValueError('Invalid parts order')
        paths=[p for r in rows for p in r[-1]]
        if len(paths)!=len(set(paths)) or Counter(paths)!=Counter(all_paths) or any(not r[-1] for r in rows):
            raise ValueError('Missing or repeated occurrence')
        self.meta['items']=[(n,t,len(ps),tag,ps) for n,t,mat,tag,note,ps in rows]
        self.meta['parts_rows']=rows
        self.meta['all_paths']=list(all_paths)
        self.meta['part_cells']=[]
        self.meta['native_items']=True
        for bank,chunk in enumerate([rows[:split],rows[split:]]):
            if not chunk:continue
            x=self.right-(bank+1)*self.tw
            y=self.bottom if bank else self.bom_base
            top=y+pitch*(1+len(chunk))
            if x<=25 or top>self.h-self.margin:raise ValueError('BOM does not fit')
            cuts=[0,15,74,89,115,161,self.tw]
            # A continuation heading is repeated under both banks.
            self.rect(x,y,x+self.tw,top,'FRAME')
            for u in cuts[1:-1]:self.line((x+u,y),(x+u,top),'TABLE')
            table=[('序号','名称','数量','材料','代号或规格','备注')]+[(n,t,len(ps),mat,tag,remark) for n,t,mat,tag,remark,ps in chunk]
            for i,row in enumerate(table):
                if i:self.line((x,y+pitch*i),(x+self.tw,y+pitch*i),'FRAME' if i==1 else 'TABLE')
                for j,(a,b,value) in enumerate(zip(cuts,cuts[1:],row)):
                    if not str(value):continue
                    cx=x+(a+b)/2;cy=y+pitch*(i+.5)
                    font='NUM' if i and j in (0,2) else 'HAN'
                    height=(4.6 if j==0 else 4) if font=='NUM' else 3.6
                    self.text(value,cx,cy,height,layer='PARTS',font=font)
                    self.meta['part_cells'].append([str(value),cx,cy,b-a,pitch])
    def spec(self,x,y,widths,rows,*,pitch=12,heading='技术特性',height=3.5):
        """y is the bottom of the table, rows in reading order."""
        w=sum(widths);t=y+pitch*len(rows)
        self.rect(x,y,x+w,t,'FRAME')
        if heading:self.text(heading,x+w/2,t+2.7*height,1.5*height,layer='SPEC')
        for i,row in enumerate(rows):
            if len(row)!=len(widths):raise ValueError('Invalid table')
            if i:self.line((x,t-i*pitch),(x+w,t-i*pitch),'TABLE')
            a=x
            for width,label in zip(widths,row):
                if not i and a!=x:self.line((a,y),(a,t),'TABLE')
                self.text(label,a+width/2,t-(i+.5)*pitch,height,layer='SPEC')
                a+=width
    def instructions(self,x,y,width,rows,*,heading='技术要求',h=4,pitch=11):
        self.text(heading,x+width/2,y,h*1.52)
        for i,row in enumerate(rows):
            self.text(row,x,y-4-pitch*(i+1),h,'l')
        self.meta['notes'].extend(rows)
    def section_marks(self,name,ends,direction,*,size=1.0):
        """ends are paper XY tips. Direction is the viewing direction in paper XY."""
        d=Vec2(direction).normalize()
        t=d.orthogonal()
        a,b=map(Vec2,ends)
        if abs(d.dot((a-b).normalize()))>.0001:raise ValueError('Marker not normal to cut')
        for p in (a,b):
            q=p-d*(11*size)
            self.line(p-t*size*4,p+t*size*4,'CUT')
            self.line(q,p,'CUT')
            f=p-d*size*4.5
            self.m.add_solid([p,f+t*size*.85,f-t*size*.85],dxfattribs={'layer':'CUT'})
            self.text(name,*(q-d*size*4.7),5.3*size,font='NUM',layer='SECTION')
        self.meta.setdefault('marks',[]).append(dict(name=name,ends=ends,direction=direction))
    def radial(self,center,point,location,scale,*,diameter=False,prefix='',digits=2):
        """Point supplies radius. Text location sets leader direction. All coordinates are paper mm."""
        radius=dist(center,point)
        if radius<.001 or scale<=0:raise ValueError('Invalid radial geometry')
        add=self.m.add_diameter_dim if diameter else self.m.add_radius_dim
        builder=add(center,radius=radius,location=location,text=prefix+'<>',
                    dimstyle='GB-MM',override=dict(dimlfac=1/scale,dimdec=digits,dimtad=1,dimtmove=1,
                    dimtoh=1,dimtih=1,dimcen=0,dimtofl=0),dxfattribs={'layer':'DIM'})
        builder.render()
        self.meta['dimensions'].append(dict(mm=round(radius*(2 if diameter else 1)/scale,6),scale=scale,
            axis='diameter' if diameter else 'radius',handle=builder.dimension.dxf.handle))
        return builder.dimension
    def save(self,path):
        if self.meta.get('native_items'):
            occurrences={n:set(ps) for n,_,_,_,ps in self.meta['items']}
            refs=self.meta.get('leaders',[])
            if Counter(r['item'] for r in refs)!=Counter(occurrences.keys()):raise ValueError('Expected one leader per row')
            for r in refs:
                if r.get('path',r['front']) not in occurrences[r['item']]:raise ValueError('Wrong occurrence for item '+str(r['item']))
        super().save(path)
