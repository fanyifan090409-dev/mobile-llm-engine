import bpy, math, os, random, sys
from mathutils import Vector

ROOT='/Users/fanyifan/Documents/Qoder/2026-10-23/90ee63b2/docs/aiy27/demo/video-webgl'
argv=sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else []
VARIANT=argv[0] if argv else 'hero'
RES=int(argv[1]) if len(argv)>1 else 540
SAMPLES=int(argv[2]) if len(argv)>2 else 64

bpy.ops.wm.read_homefile(use_empty=True)
sc=bpy.context.scene
sc.render.engine='BLENDER_EEVEE'
sc.render.resolution_x=RES*16//9; sc.render.resolution_y=RES; sc.render.resolution_percentage=100
sc.render.image_settings.file_format='PNG'
try: sc.eevee.taa_render_samples=SAMPLES
except: pass
try:
    sc.eevee.use_raytracing=True
    sc.eevee.ray_tracing_method='SCREEN'
    sc.eevee.use_fast_gi=False
except Exception as e: print('rt',e)
sc.view_settings.view_transform='AgX'
sc.view_settings.look='AgX - Medium High Contrast'
sc.view_settings.exposure=0.55
if sc.world is None: sc.world=bpy.data.worlds.new('World')
sc.world.use_nodes=True
bg=sc.world.node_tree.nodes.get('Background')
if bg: bg.inputs[1].default_value=0.02

random.seed(7)
COL=sc.collection

def mat(name,color,rough=0.5,metal=0.0,emit=None,estr=0.0,coat=0.0):
    m=bpy.data.materials.new(name); m.use_nodes=True
    b=m.node_tree.nodes.get('Principled BSDF')
    b.inputs['Base Color'].default_value=(*color,1)
    b.inputs['Metallic'].default_value=metal
    b.inputs['Roughness'].default_value=rough
    try: b.inputs['Coat Weight'].default_value=coat
    except: pass
    if emit is not None:
        b.inputs['Emission Color'].default_value=(*emit,1)
        b.inputs['Emission Strength'].default_value=estr
    return m

def box(name,loc,size,rot=(0,0,0),material=None,bevel=0.0015):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc, rotation=rot)
    o=bpy.context.object; o.name=name; o.scale=size
    if material: o.data.materials.append(material)
    if bevel>0:
        md=o.modifiers.new('bev','BEVEL'); md.width=bevel; md.segments=2
    return o

def cyl(name,loc,r,depth,rot=(0,0,0),material=None,verts=48):
    bpy.ops.mesh.primitive_cylinder_add(radius=r, depth=depth, location=loc, rotation=rot, vertices=verts)
    o=bpy.context.object; o.name=name
    if material: o.data.materials.append(material)
    return o

def area(name,loc,target,energy,size,color,size_y=None):
    ld=bpy.data.lights.new(name,'AREA'); ld.energy=energy; ld.size=size; ld.color=color
    if size_y: ld.shape='RECTANGLE'; ld.size_y=size_y
    o=bpy.data.objects.new(name,ld); COL.objects.link(o); o.location=loc
    d=Vector(target)-Vector(loc); o.rotation_euler=d.to_track_quat('-Z','Y').to_euler()
    return o

# ---------------- desk ----------------
WALNUTS=[]
for i,(c0,c1) in enumerate([((0.055,0.034,0.020),(0.115,0.070,0.042)),
                            ((0.048,0.029,0.017),(0.100,0.060,0.036)),
                            ((0.062,0.038,0.022),(0.125,0.078,0.048))]):
    w=mat(f'Walnut{i}',c1,0.33,0.0,coat=0.18)
    nt=w.node_tree; b=nt.nodes.get('Principled BSDF')
    wv=nt.nodes.new('ShaderNodeTexWave'); wv.inputs['Scale'].default_value=2.2; wv.inputs['Distortion'].default_value=7.0; wv.inputs['Detail'].default_value=2.0
    nz=nt.nodes.new('ShaderNodeTexNoise'); nz.inputs['Scale'].default_value=55.0; nz.inputs['Detail'].default_value=3.0
    ramp=nt.nodes.new('ShaderNodeValToRGB')
    ramp.color_ramp.elements[0].color=(*c0,1); ramp.color_ramp.elements[1].color=(*c1,1)
    nt.links.new(wv.outputs['Fac'],ramp.inputs['Fac']); nt.links.new(ramp.outputs['Color'],b.inputs['Base Color'])
    bp=nt.nodes.new('ShaderNodeBump'); bp.inputs['Strength'].default_value=0.05
    nt.links.new(nz.outputs['Fac'],bp.inputs['Height']); nt.links.new(bp.outputs['Normal'],b.inputs['Normal'])
    WALNUTS.append(w)

plank_w=0.172; gap=0.0012
for i in range(5):
    y=-2.56+plank_w/2+i*(plank_w+gap)
    o=box(f'Plank{i}',(1.95,y,0.726),(1.55,plank_w,0.028),rot=(0,0,random.uniform(-0.0015,0.0015)),material=WALNUTS[i%3],bevel=0.0018)
    o.location.z+=random.uniform(-0.0002,0.0002)
box('DeskFrame',(1.95,-2.13,0.686),(1.50,0.80,0.05),material=mat('DeskMetal',(0.020,0.021,0.023),0.45,0.7))
for sx in (1.22,2.68):
    for sy in (-2.42,-1.84):
        cyl(f'Leg{sx}{sy}',(sx,sy,0.36),0.018,0.72,material=mat('LegMetal',(0.018,0.019,0.021),0.4,0.8),verts=24)

# ---------------- room ----------------
bpy.ops.mesh.primitive_plane_add(size=1, location=(1.95,-1.34,1.3), rotation=(math.radians(90),0,0))
wall=bpy.context.object; wall.name='Wall'; wall.scale=(6.0,3.4,1)
wm=mat('Plaster',(0.014,0.015,0.017),0.92)
wn=wm.node_tree; wb=wn.nodes.get('Principled BSDF')
nz=wn.nodes.new('ShaderNodeTexNoise'); nz.inputs['Scale'].default_value=90.0; nz.inputs['Detail'].default_value=4.0
bp=wn.nodes.new('ShaderNodeBump'); bp.inputs['Strength'].default_value=0.12
wn.links.new(nz.outputs['Fac'],bp.inputs['Height']); wn.links.new(bp.outputs['Normal'],wb.inputs['Normal'])
wall.data.materials.append(wm)
bpy.ops.mesh.primitive_plane_add(size=1, location=(1.95,-2.2,-0.001))
fl=bpy.context.object; fl.name='Floor'; fl.scale=(8,8,1); fl.data.materials.append(mat('Floor',(0.012,0.012,0.013),0.7))

# ---------------- phone ----------------
before=set(bpy.data.objects)
bpy.ops.import_scene.gltf(filepath=os.path.join(ROOT,'assets/models/phone.glb'))
imported=[o for o in bpy.data.objects if o not in before and o.type=='MESH']
root=bpy.data.objects.new('PhoneRoot',None); COL.objects.link(root)
for o in imported:
    o.parent=root; o.matrix_parent_inverse=root.matrix_world.inverted()
root.location=(1.95,-2.02,0.740+0.080); root.rotation_euler=(0,0,math.radians(-128))
mat_body=mat('PhoneBody',(0.032,0.035,0.040),0.30,0.65,coat=0.5)
mat_frame=mat('PhoneFrame',(0.085,0.090,0.100),0.20,1.0)
mat_glass=mat('LensGlass',(0.004,0.004,0.006),0.06,0.3)
for o in imported:
    d=o.dimensions
    if abs(d.z-0.131)<0.004 and abs(d.x-0.077)<0.004:
        o.data.materials.clear(); o.data.materials.append(mat_body)
    elif abs(d.z-0.16)<0.006:
        o.data.materials.clear(); o.data.materials.append(mat_frame)
    elif d.z<0.05 and d.x>0.015:
        o.data.materials.clear(); o.data.materials.append(mat_glass)
    else:
        o.data.materials.clear(); o.data.materials.append(mat_body)
    if max(d)>=0.3: o.hide_render=True

ui=bpy.data.images.load(os.path.join(ROOT,'assets/screen-ui.png'))
m=bpy.data.materials.new('ScreenUI'); m.use_nodes=True
nt=m.node_tree; nt.nodes.clear()
tex=nt.nodes.new('ShaderNodeTexImage'); tex.image=ui; tex.interpolation='Linear'
emi=nt.nodes.new('ShaderNodeEmission'); emi.inputs['Strength'].default_value=2.6
out=nt.nodes.new('ShaderNodeOutputMaterial')
nt.links.new(tex.outputs['Color'],emi.inputs['Color']); nt.links.new(emi.outputs['Emission'],out.inputs['Surface'])
bpy.ops.mesh.primitive_plane_add(size=1, location=(0,0,0))
sp=bpy.context.object; sp.name='ScreenPlane'; sp.data.materials.append(m)
sp.scale=(0.069,0.1495,1); sp.rotation_euler=(math.radians(90),0,math.radians(180))
sp.parent=root; sp.location=(0,0.008,0.0)

# screen glass sheen: thin reflective sheet
gm=bpy.data.materials.new('ScreenGlass'); gm.use_nodes=True
gt=gm.node_tree; gb=gt.nodes.get('Principled BSDF')
gb.inputs['Base Color'].default_value=(0,0,0,1); gb.inputs['Roughness'].default_value=0.06
gb.inputs['Metallic'].default_value=1.0
try: gb.inputs['Alpha'].default_value=0.07
except: pass
try: gm.surface_render_method='BLENDED'
except: pass
bpy.ops.mesh.primitive_plane_add(size=1, location=(0,0,0))
gs=bpy.context.object; gs.name='ScreenGlass'; gs.data.materials.append(gm)
gs.scale=(0.069,0.1495,1); gs.rotation_euler=(math.radians(90),0,math.radians(180))
gs.parent=root; gs.location=(0,0.0086,0.0)

# ---------------- props ----------------
def blob(name,loc,scale,alpha):
    bpy.ops.mesh.primitive_plane_add(size=1, location=loc)
    cs=bpy.context.object; cs.name=name; cs.scale=(scale[0],scale[1],1)
    ms=bpy.data.materials.new(name+'_m'); ms.use_nodes=True
    try: ms.surface_render_method='BLENDED'
    except: pass
    st=ms.node_tree; st.nodes.clear()
    tc=st.nodes.new('ShaderNodeTexCoord')
    ln=st.nodes.new('ShaderNodeVectorMath'); ln.operation='LENGTH'
    mr=st.nodes.new('ShaderNodeMapRange')
    mr.inputs['From Min'].default_value=0.02; mr.inputs['From Max'].default_value=0.46
    mr.inputs['To Min'].default_value=alpha; mr.inputs['To Max'].default_value=0.0
    tr=st.nodes.new('ShaderNodeBsdfTransparent'); em=st.nodes.new('ShaderNodeEmission'); em.inputs['Strength'].default_value=0.0
    mx=st.nodes.new('ShaderNodeMixShader'); on=st.nodes.new('ShaderNodeOutputMaterial')
    st.links.new(tc.outputs['Object'],ln.inputs[0]); st.links.new(ln.outputs['Value'],mr.inputs['Value'])
    st.links.new(mr.outputs['Result'],mx.inputs['Fac'])
    st.links.new(tr.outputs['BSDF'],mx.inputs[1]); st.links.new(em.outputs['Emission'],mx.inputs[2])
    st.links.new(mx.outputs['Shader'],on.inputs['Surface'])
    cs.data.materials.append(ms)
blob('PhoneShadow',(1.93,-2.04,0.7405),(0.30,0.24),0.9)

# books (stack, left back)
book_cols=[(0.020,0.045,0.030),(0.090,0.022,0.016),(0.018,0.026,0.050),(0.150,0.130,0.100)]
zs=0.740
for i in range(4):
    th=[0.030,0.026,0.034,0.024][i]
    w=[0.215,0.20,0.225,0.19][i]; h=[0.15,0.145,0.155,0.14][i]
    x=1.60+random.uniform(-0.008,0.008); y=-1.90+random.uniform(-0.008,0.008)
    rz=math.radians([9,-5,13,2][i])
    box(f'Book{i}',(x,y,zs+th/2),(w,h,th),rot=(0,0,rz),material=mat(f'BookC{i}',book_cols[i],0.82),bevel=0.002)
    zs+=th+0.0018

# notebook + notes (front right)
nrot=math.radians(-8)
box('Notebook',(2.18,-2.24,0.7455),(0.205,0.148,0.009),rot=(0,0,nrot),material=mat('NbCover',(0.040,0.052,0.055),0.55,coat=0.2),bevel=0.002)
box('NbPages',(2.18,-2.24,0.7515),(0.198,0.142,0.006),rot=(0,0,nrot),material=mat('NbPaper',(0.58,0.55,0.47),0.9),bevel=0.001)
pm=bpy.data.images.load(os.path.join(ROOT,'assets/tex/paper_math.png'))
pgm=bpy.data.materials.new('MathSheet'); pgm.use_nodes=True
pt=pgm.node_tree; pt.nodes.clear()
tx=pt.nodes.new('ShaderNodeTexImage'); tx.image=pm
bs=pt.nodes.new('ShaderNodeBsdfPrincipled'); bs.inputs['Roughness'].default_value=0.9
on=pt.nodes.new('ShaderNodeOutputMaterial')
mul=pt.nodes.new('ShaderNodeMix'); mul.data_type='RGBA'; mul.blend_type='MULTIPLY'; mul.inputs['Factor'].default_value=1.0
mul.inputs['B'].default_value=(0.50,0.49,0.47,1)
pt.links.new(tx.outputs['Color'],mul.inputs['A']); pt.links.new(mul.outputs['Result'],bs.inputs['Base Color']); pt.links.new(bs.outputs['BSDF'],on.inputs['Surface'])
bpy.ops.mesh.primitive_plane_add(size=1, location=(2.18,-2.24,0.7552), rotation=(0,0,nrot))
sh=bpy.context.object; sh.name='NotesOnBook'; sh.scale=(0.196,0.138,1); sh.data.materials.append(pgm)

gm2=bpy.data.images.load(os.path.join(ROOT,'assets/tex/paper_graph.png'))
gpm=bpy.data.materials.new('GraphSheet'); gpm.use_nodes=True
gt2=gpm.node_tree; gt2.nodes.clear()
tx2=gt2.nodes.new('ShaderNodeTexImage'); tx2.image=gm2
bs2=gt2.nodes.new('ShaderNodeBsdfPrincipled'); bs2.inputs['Roughness'].default_value=0.9
on2=gt2.nodes.new('ShaderNodeOutputMaterial')
mul2=gt2.nodes.new('ShaderNodeMix'); mul2.data_type='RGBA'; mul2.blend_type='MULTIPLY'; mul2.inputs['Factor'].default_value=1.0
mul2.inputs['B'].default_value=(0.50,0.49,0.47,1)
gt2.links.new(tx2.outputs['Color'],mul2.inputs['A']); gt2.links.new(mul2.outputs['Result'],bs2.inputs['Base Color']); gt2.links.new(bs2.outputs['BSDF'],on2.inputs['Surface'])
bpy.ops.mesh.primitive_plane_add(size=1, location=(2.00,-2.34,0.7416), rotation=(0,0,math.radians(13)))
sh2=bpy.context.object; sh2.name='LooseSheet'; sh2.scale=(0.198,0.140,1); sh2.data.materials.append(gpm)

# pencil on notebook
pcol=mat('Pencil',(0.55,0.33,0.10),0.45)
cyl('Pencil',(2.24,-2.19,0.7605),0.0036,0.145,rot=(0,math.radians(90),math.radians(-20)),material=pcol,verts=6)
bpy.ops.mesh.primitive_cone_add(radius1=0.0036, radius2=0.0004, depth=0.018, location=(2.31,-2.17,0.7605), rotation=(0,math.radians(90),math.radians(-20)))
ptip=bpy.context.object; ptip.name='PencilTip'; ptip.data.materials.append(mat('Graphite',(0.02,0.02,0.022),0.35,0.4))

# mug (front left)
mugm=mat('Mug',(0.30,0.27,0.22),0.32)
cyl('Mug',(1.55,-2.30,0.790),0.044,0.100,material=mugm)
bpy.ops.mesh.primitive_torus_add(major_radius=0.026, minor_radius=0.0065, location=(1.594,-2.30,0.790), rotation=(0,math.radians(90),0))
hd=bpy.context.object; hd.name='MugHandle'; hd.data.materials.append(mugm)
cyl('Coffee',(1.55,-2.30,0.8335),0.039,0.002,material=mat('Coffee',(0.045,0.022,0.012),0.12,coat=0.6))
blob('MugShadow',(1.55,-2.30,0.7408),(0.11,0.11),0.55)

# desk lamp (back right)
lamp_base=mat('LampBase',(0.030,0.032,0.034),0.35,0.8)
cyl('LampBase',(2.36,-1.80,0.751),0.075,0.022,material=lamp_base)
cyl('LampStem',(2.36,-1.80,0.905),0.007,0.32,material=lamp_base,verts=16)
bpy.ops.mesh.primitive_cone_add(radius1=0.100, radius2=0.032, depth=0.095, location=(2.36,-1.80,1.100))
shm=bpy.context.object; shm.name='LampShade'
shm.data.materials.append(mat('Shade',(0.035,0.055,0.042),0.55))
bpy.ops.mesh.primitive_uv_sphere_add(radius=0.020, location=(2.36,-1.80,1.072), segments=24, ring_count=16)
bulb=bpy.context.object; bulb.name='Bulb'; bulb.data.materials.append(mat('Bulb',(1.0,0.72,0.42),0.2,emit=(1.0,0.62,0.30),estr=26))
ld=bpy.data.lights.new('LampLight','POINT'); ld.energy=7.0; ld.color=(1.0,0.55,0.26); ld.shadow_soft_size=0.03
lo=bpy.data.objects.new('LampLight',ld); COL.objects.link(lo); lo.location=(2.36,-1.80,1.065)

# ---------------- window wall + sun ----------------
win_c=Vector((1.10,-3.50,1.75))
tgt=Vector((2.06,-1.34,1.00))
dv=(tgt-win_c).normalized()
rig=bpy.data.objects.new('WindowRig',None); COL.objects.link(rig)
rig.location=win_c; rig.rotation_euler=dv.to_track_quat('Y','Z').to_euler()
frame_m=mat('WinFrame',(0.010,0.010,0.011),0.65)
def wbox(name,lx,lz,sx,sz):
    bpy.ops.mesh.primitive_cube_add(size=1, location=(0,0,0))
    o=bpy.context.object; o.name=name; o.data.materials.append(frame_m)
    o.parent=rig; o.scale=(sx,0.06,sz); o.location=(lx,0,lz)
wbox('ww_top',0,1.275,4.0,1.60); wbox('ww_bot',0,-1.075,4.0,1.20)
wbox('ww_left',-1.275,0,1.40,0.95); wbox('ww_right',1.275,0,1.40,0.95)
wbox('wm_v1',-0.195,0,0.030,0.95); wbox('wm_v2',0.195,0,0.030,0.95)
wbox('wm_h',0,0.0,1.15,0.030)
sd=bpy.data.lights.new('Sun','SUN'); sd.energy=0.9; sd.angle=math.radians(0.8); sd.color=(1.0,0.88,0.74)
so=bpy.data.objects.new('Sun',sd); COL.objects.link(so); so.location=win_c-dv*3
so.rotation_euler=dv.to_track_quat('-Z','Y').to_euler()
area('BounceCool',(1.2,-2.6,1.5),(1.95,-2.05,0.9),14,2.4,(0.45,0.58,0.85))
area('FillSoft',(1.0,-3.4,1.35),(1.95,-2.05,0.9),10,2.6,(0.42,0.55,0.85))
area('RimWarm',(1.45,-1.60,1.08),(1.95,-2.0,0.92),30,0.45,(1.0,0.70,0.42))
lg=bpy.data.lights.new('ScreenGlow','POINT'); lg.energy=1.2; lg.color=(0.55,0.85,0.75); lg.shadow_soft_size=0.05
go=bpy.data.objects.new('ScreenGlow',lg); COL.objects.link(go); go.location=(2.02,-1.90,0.86)

# dust motes in the light path
dm=mat('Dust',(1,1,1),0.4,emit=(1.0,0.95,0.85),estr=0.25)
for i in range(10):
    x=random.uniform(1.45,2.30); y=random.uniform(-2.10,-1.55); z=random.uniform(0.85,1.45)
    bpy.ops.mesh.primitive_uv_sphere_add(radius=random.uniform(0.0004,0.0008), location=(x,y,z), segments=8, ring_count=6)
    bpy.context.object.data.materials.append(dm)

# ---------------- camera ----------------
CAMS={
 'hero':((2.42,-3.02,1.05),(1.98,-2.04,0.870),66,2.0),
 'wide':((2.62,-3.30,1.22),(1.95,-2.05,0.82),55,2.4),
 'close':((2.22,-2.62,0.95),(1.96,-2.00,0.845),85,1.8),
}
loc,target,lens,fstop=CAMS[VARIANT]
cd=bpy.data.cameras.new('Cam'); cam=bpy.data.objects.new('Cam',cd); COL.objects.link(cam); sc.camera=cam
cd.sensor_fit='HORIZONTAL'; cd.sensor_width=36; cd.lens=lens
cam.location=loc
d=Vector(target)-Vector(loc)
cam.rotation_euler=d.to_track_quat('-Z','Y').to_euler()
cd.dof.use_dof=True; cd.dof.focus_object=root; cd.dof.aperture_fstop=fstop; cd.dof.aperture_blades=7
try: cd.dof.aperture_ratio=1.0
except: pass

# compositor: subtle bloom
try:
    sc.use_nodes=True
    ct=sc.node_tree
    for n in list(ct.nodes): ct.nodes.remove(n)
    rl=ct.nodes.new('CompositorNodeRLayers')
    gl=ct.nodes.new('CompositorNodeGlare')
    gl.glare_type='FOG_GLOW'; gl.quality='HIGH'; gl.threshold=1.0; gl.size=7; gl.mix=-0.88
    comp=ct.nodes.new('CompositorNodeComposite')
    ct.links.new(rl.outputs['Image'],gl.inputs['Image'])
    ct.links.new(gl.outputs['Image'],comp.inputs['Image'])
except Exception as e: print('comp fail',e)

outp=f'{ROOT}/assets/blender/hero_{VARIANT}.png'
sc.render.filepath=outp
bpy.ops.render.render(write_still=True)
print('DONE',outp)
