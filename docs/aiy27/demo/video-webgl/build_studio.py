import bpy, math, os, sys, random
from mathutils import Vector

ROOT='/Users/fanyifan/Documents/Qoder/2026-10-23/90ee63b2/docs/aiy27/demo/video-webgl'
argv=sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else []
VARIANT=argv[0] if argv else 'sweep'
RES=int(argv[1]) if len(argv)>1 else 540
SAMPLES=int(argv[2]) if len(argv)>2 else 96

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
    sc.eevee.use_fast_gi=True
    sc.eevee.fast_gi_method='GLOBAL_ILLUMINATION'
except Exception as e: print('rt',e)
sc.view_settings.view_transform='AgX'
sc.view_settings.look='AgX - Medium High Contrast'
sc.view_settings.exposure=0.45
if sc.world is None: sc.world=bpy.data.worlds.new('World')
sc.world.use_nodes=True
bg=sc.world.node_tree.nodes.get('Background')
if bg: bg.inputs[1].default_value=0.004
COL=sc.collection
random.seed(3)

def mat(name,color,rough=0.5,metal=0.0,emit=None,estr=0.0,coat=0.0,alpha=None):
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
    if alpha is not None:
        b.inputs['Alpha'].default_value=alpha
        try: m.surface_render_method='BLENDED'
        except: pass
    return m

def area(name,loc,target,energy,size,color,sy=None):
    ld=bpy.data.lights.new(name,'AREA'); ld.energy=energy; ld.size=size; ld.color=color
    if sy: ld.shape='RECTANGLE'; ld.size_y=sy
    o=bpy.data.objects.new(name,ld); COL.objects.link(o); o.location=loc
    d=Vector(target)-Vector(loc); o.rotation_euler=d.to_track_quat('-Z','Y').to_euler()
    return o

# ---------------- phone ----------------
before=set(bpy.data.objects)
bpy.ops.import_scene.gltf(filepath=os.path.join(ROOT,'assets/models/phone.glb'))
imported=[o for o in bpy.data.objects if o not in before and o.type=='MESH']
root=bpy.data.objects.new('PhoneRoot',None); COL.objects.link(root)
for o in imported:
    o.parent=root; o.matrix_parent_inverse=root.matrix_world.inverted()
root.location=(0.18 if VARIANT=='hero' else 0.0,0,0.080); root.rotation_euler=(0,0,math.radians(-136 if VARIANT=='hero' else -128))
mat_body=mat('PhoneBody',(0.030,0.033,0.038),0.30,0.65,coat=0.5)
mat_frame=mat('PhoneFrame',(0.090,0.095,0.105),0.18,1.0)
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
emi=nt.nodes.new('ShaderNodeEmission'); emi.inputs['Strength'].default_value=2.2
out=nt.nodes.new('ShaderNodeOutputMaterial')
nt.links.new(tex.outputs['Color'],emi.inputs['Color']); nt.links.new(emi.outputs['Emission'],out.inputs['Surface'])
bpy.ops.mesh.primitive_plane_add(size=1, location=(0,0,0))
sp=bpy.context.object; sp.name='ScreenPlane'; sp.data.materials.append(m)
sp.scale=(0.069,0.1495,1); sp.rotation_euler=(math.radians(90),0,math.radians(180))
sp.parent=root; sp.location=(0,0.008,0.0)

# screen glass sheen
gm=mat('ScreenGlass',(0,0,0),0.05,1.0,alpha=0.06)
bpy.ops.mesh.primitive_plane_add(size=1, location=(0,0,0))
gp=bpy.context.object; gp.name='ScreenGlass'; gp.data.materials.append(gm)
gp.scale=(0.069,0.1495,1); gp.rotation_euler=(math.radians(90),0,math.radians(180))
gp.parent=root; gp.location=(0,0.0086,0.0)

# ---------------- studio set ----------------
floor=mat('StudioFloor',(0.010,0.010,0.011),0.31,0.10,coat=0.12)
bpy.ops.mesh.primitive_plane_add(size=1, location=(0,0,0))
fl=bpy.context.object; fl.name='Floor'; fl.scale=(10,10,1); fl.data.materials.append(floor)

def backdrop_grad(name, base_top, base_bot, emission=0.0):
    m2=bpy.data.materials.new(name); m2.use_nodes=True
    t=m2.node_tree; t.nodes.clear()
    geo=t.nodes.new('ShaderNodeNewGeometry')
    sep=t.nodes.new('ShaderNodeSeparateXYZ'); t.links.new(geo.outputs['Position'],sep.inputs[0])
    mr=t.nodes.new('ShaderNodeMapRange'); mr.inputs['From Min'].default_value=0.0; mr.inputs['From Max'].default_value=1.6
    t.links.new(sep.outputs['Z'],mr.inputs['Value'])
    ramp=t.nodes.new('ShaderNodeValToRGB')
    ramp.color_ramp.elements[0].color=(*base_bot,1)
    ramp.color_ramp.elements[1].color=(*base_top,1)
    t.links.new(mr.outputs['Result'],ramp.inputs['Fac'])
    if emission>0:
        e=t.nodes.new('ShaderNodeEmission'); e.inputs['Strength'].default_value=emission
        t.links.new(ramp.outputs['Color'],e.inputs['Color'])
        o=t.nodes.new('ShaderNodeOutputMaterial'); t.links.new(e.outputs['Emission'],o.inputs['Surface'])
    else:
        b=t.nodes.new('ShaderNodeBsdfPrincipled'); b.inputs['Roughness'].default_value=0.92
        t.links.new(ramp.outputs['Color'],b.inputs['Base Color'])
        o=t.nodes.new('ShaderNodeOutputMaterial'); t.links.new(b.outputs['BSDF'],o.inputs['Surface'])
    return m2

if VARIANT=='hero':
    hm=bpy.data.materials.new('Halo'); hm.use_nodes=True
    ht=hm.node_tree; ht.nodes.clear()
    geo=ht.nodes.new('ShaderNodeNewGeometry')
    dist=ht.nodes.new('ShaderNodeVectorMath'); dist.operation='DISTANCE'
    dist.inputs[1].default_value=(0.32,1.05,0.62)
    ht.links.new(geo.outputs['Position'],dist.inputs[0])
    mr=ht.nodes.new('ShaderNodeMapRange'); mr.inputs['From Min'].default_value=0.0; mr.inputs['From Max'].default_value=1.35
    mr.inputs['To Min'].default_value=1.0; mr.inputs['To Max'].default_value=0.0
    ht.links.new(dist.outputs['Value'],mr.inputs['Value'])
    pw=ht.nodes.new('ShaderNodeMath'); pw.operation='POWER'; pw.inputs[1].default_value=2.6
    ht.links.new(mr.outputs['Result'],pw.inputs[0])
    mixn=ht.nodes.new('ShaderNodeMix'); mixn.data_type='RGBA'
    mixn.inputs['A'].default_value=(0.004,0.006,0.009,1)
    mixn.inputs['B'].default_value=(0.085,0.125,0.165,1)
    ht.links.new(pw.outputs['Value'],mixn.inputs['Factor'])
    em=ht.nodes.new('ShaderNodeEmission'); em.inputs['Strength'].default_value=2.1
    ht.links.new(mixn.outputs['Result'],em.inputs['Color'])
    om=ht.nodes.new('ShaderNodeOutputMaterial'); ht.links.new(em.outputs['Emission'],om.inputs['Surface'])
    bpy.ops.mesh.primitive_plane_add(size=1, location=(0,1.05,1.5), rotation=(math.radians(90),0,0))
    wl=bpy.context.object; wl.name='HaloWall'; wl.scale=(7,3.4,1); wl.data.materials.append(hm)
    area('Key',(-0.70,-0.90,1.85),(0.18,0,0.10),40,1.3,(0.85,0.90,1.0),sy=1.0)
    area('RimWarm',(0.72,0.42,0.42),(0.18,0,0.12),55,0.10,(1.0,0.72,0.44),sy=1.1)
    area('CoolTop',(0.05,0.20,1.15),(0.18,0,0.12),18,0.6,(0.55,0.72,1.0),sy=0.6)
    area('FillR',(0.95,-0.55,0.55),(0.18,0,0.10),7,0.9,(0.55,0.66,0.95))
elif VARIANT=='band':
    wall_m=mat('Void',(0.008,0.008,0.009),0.85)
    bpy.ops.mesh.primitive_plane_add(size=1, location=(0,1.2,1.6), rotation=(math.radians(90),0,0))
    wl=bpy.context.object; wl.name='Void'; wl.scale=(8,4,1); wl.data.materials.append(wall_m)
    # vertical light strip behind the phone
    strip_m=mat('Strip',(1,1,1),1.0,emit=(0.86,0.93,1.0),estr=1.4)
    bpy.ops.mesh.primitive_plane_add(size=1, location=(0.14,0.55,0.62), rotation=(math.radians(90),0,0))
    st=bpy.context.object; st.name='Strip'; st.scale=(0.055,2.0,1); st.data.materials.append(strip_m)
    area('RimL',(-0.42,0.30,0.35),(0,0,0.12),38,0.10,(1.0,0.72,0.45),sy=1.2)
    area('WarmStrip',(-0.52,-0.30,0.30),(0,0,0.12),26,0.06,(1.0,0.66,0.38),sy=2.0)
    area('RimR',(0.46,0.30,0.45),(0,0,0.14),40,0.10,(0.55,0.75,1.0),sy=1.2)
    area('Front',(0.2,-1.5,0.55),(0,0,0.10),3,1.2,(0.6,0.7,1.0))
else:  # duo: two-tone hard light
    wall_m=backdrop_grad('DuoWall',(0.045,0.042,0.040),(0.010,0.010,0.011))
    bpy.ops.mesh.primitive_plane_add(size=1, location=(0,1.0,1.5), rotation=(math.radians(90),0,0))
    wl=bpy.context.object; wl.name='DuoWall'; wl.scale=(7,3.2,1); wl.data.materials.append(wall_m)
    area('WarmKey',(-1.05,-0.75,0.85),(0,0,0.10),120,0.10,(1.0,0.62,0.34),sy=1.3)
    area('CoolRim',(0.85,0.25,0.70),(0,0,0.14),140,0.10,(0.45,0.68,1.0),sy=1.5)
    area('Front',(0.1,-1.6,0.45),(0,0,0.10),5,1.0,(0.7,0.75,1.0))

# screen bounce on the surface
lg=bpy.data.lights.new('ScreenGlow','POINT'); lg.energy=0.18; lg.color=(0.55,0.85,0.75); lg.shadow_soft_size=0.12
go=bpy.data.objects.new('ScreenGlow',lg); COL.objects.link(go); go.location=(0.02,0.16,0.10)

# blob contact shadow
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
blob('Contact',(0.02,-0.035,0.0010),(0.30,0.24),0.92)

# dust
dm=mat('Dust',(1,1,1),0.4,emit=(1.0,0.96,0.9),estr=0.5)
for i in range(12):
    x=random.uniform(-0.45,0.55); y=random.uniform(-0.35,0.55); z=random.uniform(0.05,0.55)
    bpy.ops.mesh.primitive_uv_sphere_add(radius=random.uniform(0.0003,0.0007), location=(x,y,z), segments=8, ring_count=6)
    bpy.context.object.data.materials.append(dm)

# ---------------- camera ----------------
CAMS={
 'hero':((0.55,-0.98,0.37),(0.13,0.0,0.086),85,2.2),
 'band':((0.44,-1.10,0.34),(0.02,0.0,0.088),74,2.4),
 'duo':((0.34,-1.10,0.32),(0.0,0.0,0.086),70,2.4),
}
loc,target,lens,fstop=CAMS[VARIANT]
cd=bpy.data.cameras.new('Cam'); cam=bpy.data.objects.new('Cam',cd); COL.objects.link(cam); sc.camera=cam
cd.sensor_fit='HORIZONTAL'; cd.sensor_width=36; cd.lens=lens
cam.location=loc
d=Vector(target)-Vector(loc); cam.rotation_euler=d.to_track_quat('-Z','Y').to_euler()
cd.dof.use_dof=True; cd.dof.focus_object=root; cd.dof.aperture_fstop=fstop; cd.dof.aperture_blades=7

try:
    sc.use_nodes=True
    ct=sc.node_tree
    for n in list(ct.nodes): ct.nodes.remove(n)
    rl=ct.nodes.new('CompositorNodeRLayers')
    gl=ct.nodes.new('CompositorNodeGlare')
    gl.glare_type='FOG_GLOW'; gl.quality='HIGH'; gl.threshold=1.1; gl.size=7; gl.mix=-0.9
    comp=ct.nodes.new('CompositorNodeComposite')
    ct.links.new(rl.outputs['Image'],gl.inputs['Image'])
    ct.links.new(gl.outputs['Image'],comp.inputs['Image'])
except Exception as e: print('comp',e)

outp=f'{ROOT}/assets/blender/studio_{VARIANT}.png'
sc.render.filepath=outp
bpy.ops.render.render(write_still=True)
print('DONE',outp)
