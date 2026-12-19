"""Small in-memory regressions, run under the CAD interpreter. No native applications."""
import unittest
from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
from OCP.BRepPrimAPI import BRepPrimAPI_MakeCylinder
from dxf_ops import apply,compare,signature
from sheet import Sheet,View

class DraftingTests(unittest.TestCase):
    def setUp(self):
        self.sheet=Sheet('A2','检查','DEMO','2:1')
        self.doc=self.sheet.doc
        self.t=self.sheet.text('初稿',80,50)
        self.op=dict(handle=self.t.dxf.handle,kind='TEXT',op='replace')
        self.op.update({'from':'初稿','to':'复核'})
    def edit(self,**args):
        apply(self.doc,dict(sha256='known',edits=[dict(self.op,**args)]),'known')
    def test_stale_plan(self):
        with self.assertRaisesRegex(ValueError,'Stale'):
            apply(self.doc,dict(sha256='stale',edits=[self.op]),'current')
        self.assertEqual(self.t.dxf.text,'初稿')
    def test_lock_and_scope(self):
        with self.assertRaisesRegex(ValueError,'scope'):self.edit(kind='MTEXT')
        self.doc.layers.get('NOTE').lock()
        with self.assertRaisesRegex(ValueError,'Locked'):self.edit()
        self.assertEqual(self.t.dxf.text,'初稿')
    def test_change(self):
        initial=signature(self.doc)
        self.edit()
        self.assertIn('text values or formatting',compare(signature(self.doc),initial))
        self.edit(op='move_note',delta=[3,-2])
        self.assertIn('TEXT geometry or assigned layer',compare(signature(self.doc),initial))
        self.edit(op='layer',**{'from':'NOTE','to':'REF'})
        self.assertEqual(self.t.dxf.layer,'REF')
        self.assertEqual(self.t.dxf.text,'复核')
    def test_dimension(self):
        e=self.sheet.dim((35,35),(55,35),22,scale=2)
        self.assertEqual(signature(self.doc)['dimensions'][0]['mm'],10.)
        with self.assertRaisesRegex(ValueError,'dimension'):
            self.edit(kind='DIMENSION',handle=e.dxf.handle)
        e.dxf.text='56'
        self.assertTrue(signature(self.doc)['dimensions'][0]['manual'])
    def test_hole_and_anchor(self):
        outer=BRepPrimAPI_MakeCylinder(10.,5.).Shape()
        hole=BRepPrimAPI_MakeCylinder(3.,5.).Shape()
        ring=BRepAlgoAPI_Cut(outer,hole).Shape()
        parts={'ring':ring}
        v=View(self.sheet,'A-A',(0,0,1),(1,0,0),(100,100),2).section(parts,2.5)
        hatch=self.sheet.m.query('HATCH').first
        self.assertEqual(len(hatch.paths),2)
        self.assertEqual(hatch.dxf.hatch_style,0)
        self.assertTrue(hatch.paths[1].path_type_flags & 16)
        with self.assertRaisesRegex(ValueError,'anchor'):v.item(1,parts,'ring',(0,0,0),(151,140))
        v.item(1,parts,'ring',(5,0,0),(151,140))
        self.assertEqual(self.sheet.meta['leaders'][0]['anchor'],(110,100))
    def test_bad_bom(self):
        with self.assertRaisesRegex(ValueError,'quantity'):
            self.sheet.bom([(1,'套',2,'',['A/1'])])
        with self.assertRaisesRegex(ValueError,'Duplicate'):
            self.sheet.bom([(1,'套',1,'',['A/1']),(2,'盖',1,'',['A/1'])])

class ReviewDrawingTests(unittest.TestCase):
    def setUp(self):
        from detailing import Drawing
        self.s=Drawing('A0','试装图','TEST-02','1:1')

    def test_native_anchors_and_crossings(self):
        from dxf_ops import leader_crossings
        for label,pt,knee in [(1,(50,30),(90,72)),(2,(90,30),(50,72))]:
            self.s.leader(pt,knee,knee[0]+15,label,item=True,h=9)
        leaders=self.s.m.query('MULTILEADER[layer=="ITEM"]')
        self.assertEqual(len(leaders),2)
        self.assertEqual(leader_crossings(leaders),[('2','1')])
        before=signature(self.s.doc)
        leaders.first.context.mtext.default_content='9'
        self.assertIn('MULTILEADER geometry or assigned layer',compare(signature(self.s.doc),before))

    def test_native_radial(self):
        self.s.radial((160,160),(171.25,160),(180,210),5,diameter=True,prefix='2×')
        self.s.radial((270,160),(272.5,160),(300,190),5,prefix='4×')
        dims=signature(self.s.doc)['dimensions']
        self.assertEqual([(d['type'],d['mm'],d['manual']) for d in dims],[(3,4.5,False),(4,.5,False)])

    def test_coverage(self):
        rows=[(1,'紧固件','—','M2.5','',['A/1','A/2']),(2,'插座','—','P01','',['B/1'])]
        with self.assertRaisesRegex(ValueError,'occurrence'):
            self.s.parts(rows,['A/1','A/2','B/2'],split=1)
        self.s.parts(rows,iter(['A/1','A/2','B/1']),split=1)
        self.assertEqual(len(self.s.meta['all_paths']),3)
        self.assertEqual(self.s.meta['items'][0][2],2)

    def test_direction(self):
        with self.assertRaisesRegex(ValueError,'normal'):
            self.s.section_marks('C',[(30,30),(30,40)],(0,1))

if __name__=='__main__':unittest.main()
