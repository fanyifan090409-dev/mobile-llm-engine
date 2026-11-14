import bpy, math, os, random
from mathutils import Vector

ROOT='/Users/fanyifan/Documents/Qoder/2026-10-23/90ee63b2/docs/aiy27/demo/video-webgl'
# enable all scene objects, hide original lights
for o in bpy.data.objects: o.hide_render=False
for c in bpy.data.collections: c.hide_render=False
for o in bpy.data.objects:
    if o.type=='LIGHT': o.hide_render=True

sc=bpy.context.scene
sc.render.engine='BLENDER_EEVEE'
sc.render.resolution_x=960; sc.render.resolution_y=540; sc.render.resolution_percentage=100
sc.render.image_settings.file_format='PNG'
try: sc.eevee.taa_render_samples=128
except: pass
try:
    sc.eevee.use_raytracing=False
    sc.eevee.use_fast_gi=False
except Exception as e: print('raytrace off',e)
sc.view_settings.view_transform='AgX'; sc.view_settings.look='AgX - Medium High Contrast'; sc.view_settings.exposure=0.5
sc.world.use_nodes=True
bg=sc.world.node_tree.nodes.get('Background')
if bg: bg.inputs[1].default_value=0.03

# ---- glossy dark walnut table top ----
tb=bpy.data.objects.get('Plane.005')
if tb:
    wm=bpy.data.materials.new('Walnut'); wm.use_nodes=True; wn=wm.node_tree
    wb=wn.nodes.get('Principled BSDF'); wb.inputs['Roughness'].default_value=0.36
    try:
        wb.inputs['Coat Weight'].default_value=0.12; wb.inputs['Coat Roughness'].default_value=0.25
    except: pass
    wave=wn.nodes.new('ShaderNodeTexWave'); wave.inputs['Scale'].default_value=3.0; wave.inputs['Distortion'].default_value=1.6; wave.inputs['Detail'].default_value=0.0
    ramp=wn.nodes.new('ShaderNodeValToRGB')
    ramp.color_ramp.elements[0].color=(0.030,0.020,0.013,1); ramp.color_ramp.elements[1].color=(0.072,0.046,0.029,1)
    wn.links.new(wave.outputs['Fac'],ramp.inputs['Fac']); wn.links.new(ramp.outputs['Color'],wb.inputs['Base Color'])
    bump=wn.nodes.new('ShaderNodeBump'); bump.inputs['Strength'].default_value=0.0
    wn.links.new(wave.outputs['Fac'],bump.inputs['Height']); wn.links.new(bump.outputs['Normal'],wb.inputs['Normal'])
    for i in range(len(tb.data.materials)):
        tb.data.materials[i]=wm
    if len(tb.data.materials)==0: tb.data.materials.append(wm)

# ---- phone ----
before=set(bpy.data.objects)
bpy.ops.import_scene.gltf(filepath=os.path.join(ROOT,'assets/models/phone.glb'))
imported=[o for o in bpy.data.objects if o not in before and o.type=='MESH']
root=bpy.data.objects.new('PhoneRoot',None); sc.collection.objects.link(root)
for o in imported:
    o.parent=root; o.matrix_parent_inverse=root.matrix_world.inverted()
# GLB origin is at phone center (bbox z -0.08..+0.08) -> lift to table top 0.7377
root.location=(1.95,-1.98,0.7377+0.080); root.rotation_euler=(0,0,math.radians(-128))

def make_mat(name,color,metal,rough,emit=None,strength=0,coat=0.0):
    m=bpy.data.materials.new(name); m.use_nodes=True
    b=m.node_tree.nodes.get('Principled BSDF')
    b.inputs['Base Color'].default_value=(*color,1)
    b.inputs['Metallic'].default_value=metal
    b.inputs['Roughness'].default_value=rough
    try: b.inputs['Coat Weight'].default_value=coat
    except: pass
    if emit:
        b.inputs['Emission Color'].default_value=(*emit,1)
        b.inputs['Emission Strength'].default_value=strength
    return m
mat_body=make_mat('PhoneBody',(0.030,0.033,0.038),0.6,0.30,coat=0.4)
mat_frame=make_mat('PhoneFrame',(0.075,0.080,0.090),1.0,0.22)
mat_glass=make_mat('LensGlass',(0.004,0.004,0.006),0.3,0.06)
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

for o in imported:
    if max(o.dimensions)>=0.3: o.hide_render=True

# screen plane
ui=bpy.data.images.load(os.path.join(ROOT,'assets/screen-ui.png'))
m=bpy.data.materials.new('ScreenUI'); m.use_nodes=True
nt=m.node_tree; nt.nodes.clear()
tex=nt.nodes.new('ShaderNodeTexImage'); tex.image=ui; tex.interpolation='Linear'
emi=nt.nodes.new('ShaderNodeEmission'); emi.inputs['Strength'].default_value=3.0
out=nt.nodes.new('ShaderNodeOutputMaterial')
nt.links.new(tex.outputs['Color'],emi.inputs['Color']); nt.links.new(emi.outputs['Emission'],out.inputs['Surface'])
bpy.ops.mesh.primitive_plane_add(size=1, location=(0,0,0))
sp=bpy.context.object; sp.name='ScreenPlane'; sp.data.materials.append(m)
sp.scale=(0.069,0.1495,1); sp.rotation_euler=(math.radians(90),0,math.radians(180))
sp.parent=root; sp.location=(0,0.008,0.0)

# chair beside table -> pulled back, deep bokeh left
ch=bpy.data.objects.get('Chair_Thonet.003')
if ch: ch.location=(0.95,-2.88,0)
# ---- props: plate/pears hidden; mug left of phone; notebook+pen right
for n in ['Pear','Pear.001','Pear.002','Talir']:
    o=bpy.data.objects.get(n)
    if o: o.hide_render=True
cup=bpy.data.objects.get('Cup Kitchen')
if cup:
    c=cup.copy(); c.data=cup.data.copy(); sc.collection.objects.link(c)
    c.location=(1.81,-2.18,0.745); c.scale=(0.5,0.5,0.5)
    cmat=make_mat('MugCeramic',(0.10,0.11,0.105),0.0,0.5)
    c.data.materials.clear(); c.data.materials.append(cmat)
# notebook right of phone, slight angle
bpy.ops.mesh.primitive_cube_add(size=1, location=(2.26,-1.92,0.752))
nb=bpy.context.object; nb.name='Notebook'; nb.scale=(0.20,0.14,0.014); nb.rotation_euler=(0,0,math.radians(-12))
nb.data.materials.append(make_mat('NotebookCover',(0.055,0.065,0.075),0.0,0.55,coat=0.2))
bpy.ops.mesh.primitive_cube_add(size=1, location=(2.265,-1.925,0.766))
pg=bpy.context.object; pg.name='Pages'; pg.scale=(0.19,0.13,0.005); pg.rotation_euler=(0,0,math.radians(-12))
pg.data.materials.append(make_mat('Paper',(0.42,0.40,0.35),0.0,0.9))
bpy.ops.mesh.primitive_cylinder_add(radius=0.0045, depth=0.15, location=(2.27,-1.915,0.7645), rotation=(0,math.radians(90),math.radians(-12)))
pen=bpy.context.object; pen.name='Pen'; pen.data.materials.append(make_mat('Pen',(0.015,0.015,0.017),0.8,0.25))

# ---- lights ----
def area(name,loc,target,energy,size,color,size_y=None):
    ld=bpy.data.lights.new(name,'AREA'); ld.energy=energy; ld.size=size; ld.color=color
    if size_y:
        ld.shape='RECTANGLE'; ld.size_y=size_y
    lo=bpy.data.objects.new(name,ld); sc.collection.objects.link(lo); lo.location=loc
    d=Vector(target)-Vector(loc); lo.rotation_euler=d.to_track_quat('-Z','Y').to_euler()
    return lo
area('Dawn',(3.4,-3.2,1.9),(1.95,-1.98,0.85),105,2.4,(1.0,0.68,0.45))
area('Fill',(1.1,-2.9,1.3),(1.9,-2.0,0.85),55,1.6,(0.45,0.6,1.0))
area('Rim',(1.45,-1.5,1.22),(1.95,-1.95,0.9),120,0.5,(1.0,0.75,0.5))
area('Sheen',(2.7,-2.9,1.75),(2.2,-2.1,0.74),24,0.22,(1.0,0.85,0.7),size_y=1.5)
# screen glow
lg=bpy.data.lights.new('ScreenGlow','POINT'); lg.energy=1.6; lg.color=(0.55,0.85,0.75); lg.shadow_soft_size=0.04
go=bpy.data.objects.new('ScreenGlow',lg); sc.collection.objects.link(go); go.location=(2.02,-1.86,0.86)

# studio backdrop: world-space vertical gradient + warm pool behind the phone
bm=bpy.data.materials.new('Backdrop'); bm.use_nodes=True; bt=bm.node_tree; bt.nodes.clear()
geo=bt.nodes.new('ShaderNodeNewGeometry')
sep=bt.nodes.new('ShaderNodeSeparateXYZ'); bt.links.new(geo.outputs['Position'],sep.inputs[0])
zmap=bt.nodes.new('ShaderNodeMapRange'); zmap.inputs['From Min'].default_value=-0.3; zmap.inputs['From Max'].default_value=2.6
bt.links.new(sep.outputs['Z'],zmap.inputs['Value'])
ramp=bt.nodes.new('ShaderNodeValToRGB')
ramp.color_ramp.elements[0].position=0.0; ramp.color_ramp.elements[0].color=(0.026,0.017,0.012,1)
ramp.color_ramp.elements[1].position=0.32; ramp.color_ramp.elements[1].color=(0.009,0.015,0.019,1)
e2=ramp.color_ramp.elements.new(0.8); e2.color=(0.003,0.006,0.008,1)
bt.links.new(zmap.outputs['Result'],ramp.inputs['Fac'])
dist=bt.nodes.new('ShaderNodeVectorMath'); dist.operation='DISTANCE'
dist.inputs[1].default_value=(1.95,-1.55,0.66)
bt.links.new(geo.outputs['Position'],dist.inputs[0])
gmap=bt.nodes.new('ShaderNodeMapRange'); gmap.inputs['From Min'].default_value=0.0; gmap.inputs['From Max'].default_value=1.05
gmap.inputs['To Min'].default_value=1.0; gmap.inputs['To Max'].default_value=0.0
bt.links.new(dist.outputs['Value'],gmap.inputs['Value'])
pw=bt.nodes.new('ShaderNodeMath'); pw.operation='POWER'; pw.inputs[1].default_value=2.4
bt.links.new(gmap.outputs['Result'],pw.inputs[0])
mix=bt.nodes.new('ShaderNodeMix'); mix.data_type='RGBA'
mix.inputs['B'].default_value=(0.34,0.15,0.065,1)
bt.links.new(pw.outputs['Value'],mix.inputs['Factor'])
bt.links.new(ramp.outputs['Color'],mix.inputs['A'])
em=bt.nodes.new('ShaderNodeEmission'); em.inputs['Strength'].default_value=2.0
bt.links.new(mix.outputs['Result'],em.inputs['Color'])
out=bt.nodes.new('ShaderNodeOutputMaterial'); bt.links.new(em.outputs['Emission'],out.inputs['Surface'])
bpy.ops.mesh.primitive_plane_add(size=1, location=(1.9,-1.55,1.3))
bp=bpy.context.object; bp.name='Backdrop'; bp.scale=(6.0,4.0,1); bp.rotation_euler=(math.radians(90),0,0); bp.data.materials.append(bm)

# warm backlight/rim behind the phone
ld=bpy.data.lights.new('BackRim','AREA'); ld.energy=60; ld.size=1.2; ld.color=(1.0,0.68,0.42)
lo=bpy.data.objects.new('BackRim',ld); sc.collection.objects.link(lo); lo.location=(1.4,-1.35,1.2)
d=Vector((2.0,-1.9,0.9))-lo.location; lo.rotation_euler=d.to_track_quat('-Z','Y').to_euler()

# dust motes (bokeh fireflies)
random.seed(7)
dustmat=make_mat('Dust',(1,0.9,0.8),0,1,emit=(1.0,0.85,0.65),strength=4.0)
for i in range(22):
    x=random.uniform(1.55,2.35); y=random.uniform(-1.72,-1.33); z=random.uniform(0.92,1.5)
    bpy.ops.mesh.primitive_uv_sphere_add(radius=random.uniform(0.0006,0.0015), location=(x,y,z), segments=8, ring_count=6)
    ob=bpy.context.object; ob.data.materials.append(dustmat)

# contact shadow under phone + mug (object-space radial falloff)
def blob(name,loc,scale,alpha):
    bpy.ops.mesh.primitive_plane_add(size=1, location=loc)
    cs=bpy.context.object; cs.name=name; cs.scale=(scale[0],scale[1],1)
    ms=bpy.data.materials.new(name+'_mat'); ms.use_nodes=True
    try: ms.surface_render_method='BLENDED'
    except: pass
    st=ms.node_tree; st.nodes.clear()
    tc=st.nodes.new('ShaderNodeTexCoord')
    ln=st.nodes.new('ShaderNodeVectorMath'); ln.operation='LENGTH'
    mr=st.nodes.new('ShaderNodeMapRange')
    mr.inputs['From Min'].default_value=0.02; mr.inputs['From Max'].default_value=0.46
    mr.inputs['To Min'].default_value=alpha; mr.inputs['To Max'].default_value=0.0
    tr=st.nodes.new('ShaderNodeBsdfTransparent'); em=st.nodes.new('ShaderNodeEmission'); em.inputs['Strength'].default_value=0.0
    mx=st.nodes.new('ShaderNodeMixShader'); outn=st.nodes.new('ShaderNodeOutputMaterial')
    st.links.new(tc.outputs['Object'],ln.inputs[0]); st.links.new(ln.outputs['Value'],mr.inputs['Value'])
    st.links.new(mr.outputs['Result'],mx.inputs['Fac'])
    st.links.new(tr.outputs['BSDF'],mx.inputs[1]); st.links.new(em.outputs['Emission'],mx.inputs[2])
    st.links.new(mx.outputs['Shader'],outn.inputs['Surface'])
    cs.data.materials.append(ms)
blob('PhoneShadow',(1.93,-2.00,0.7390),(0.34,0.26),0.85)
blob('CupShadow',(1.81,-2.18,0.7392),(0.12,0.11),0.6)

# ---- camera ----
cd=bpy.data.cameras.new('HeroCam'); cam=bpy.data.objects.new('HeroCam',cd); sc.collection.objects.link(cam); sc.camera=cam
cd.sensor_fit='HORIZONTAL'; cd.sensor_width=36
cd.lens=65; cd.dof.use_dof=True; cd.dof.aperture_fstop=2.2
cam.location=(2.45,-2.85,1.00); tgt=Vector((1.95,-1.97,0.84)); d=tgt-cam.location
cam.rotation_euler=d.to_track_quat('-Z','Y').to_euler(); cd.dof.focus_distance=d.length

sc.render.filepath=os.path.join(ROOT,'assets/blender/hero_final.png')
bpy.ops.render.render(write_still=True)
print('DONE')
