import bpy, math, os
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
try: sc.eevee.taa_render_samples=64
except: pass
sc.view_settings.view_transform='AgX'; sc.view_settings.look='AgX - Medium High Contrast'; sc.view_settings.exposure=0.4
sc.world.use_nodes=True
bg=sc.world.node_tree.nodes.get('Background')
if bg: bg.inputs[1].default_value=0.02

# dark wood table top
tb=bpy.data.objects.get('Plane.005')
if tb:
    wm=bpy.data.materials.new('Walnut'); wm.use_nodes=True; wn=wm.node_tree
    wb=wn.nodes.get('Principled BSDF'); wb.inputs['Base Color'].default_value=(0.075,0.045,0.028,1); wb.inputs['Roughness'].default_value=0.42
    noise=wn.nodes.new('ShaderNodeTexNoise'); noise.inputs['Scale'].default_value=18.0; noise.inputs['Detail'].default_value=6.0
    bump=wn.nodes.new('ShaderNodeBump'); bump.inputs['Strength'].default_value=0.12
    wn.links.new(noise.outputs['Fac'],bump.inputs['Height']); wn.links.new(bump.outputs['Normal'],wb.inputs['Normal'])
    if len(tb.data.materials)>1: tb.data.materials[1]=wm

# ---- phone ----
before=set(bpy.data.objects)
bpy.ops.import_scene.gltf(filepath=os.path.join(ROOT,'assets/models/phone.glb'))
imported=[o for o in bpy.data.objects if o not in before and o.type=='MESH']
root=bpy.data.objects.new('PhoneRoot',None); sc.collection.objects.link(root)
for o in imported:
    o.parent=root; o.matrix_parent_inverse=root.matrix_world.inverted()
root.location=(1.55,-2.50,0.742); root.rotation_euler=(0,0,math.radians(-128))

def make_mat(name,color,metal,rough,emit=None,strength=0):
    m=bpy.data.materials.new(name); m.use_nodes=True
    b=m.node_tree.nodes.get('Principled BSDF')
    b.inputs['Base Color'].default_value=(*color,1)
    b.inputs['Metallic'].default_value=metal
    b.inputs['Roughness'].default_value=rough
    if emit:
        b.inputs['Emission Color'].default_value=(*emit,1)
        b.inputs['Emission Strength'].default_value=strength
    return m
mat_body=make_mat('PhoneBody',(0.02,0.02,0.025),0.45,0.32)
mat_frame=make_mat('PhoneFrame',(0.05,0.055,0.06),1.0,0.33)
mat_glass=make_mat('LensGlass',(0.005,0.005,0.008),0.2,0.08)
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
emi=nt.nodes.new('ShaderNodeEmission'); emi.inputs['Strength'].default_value=2.2
out=nt.nodes.new('ShaderNodeOutputMaterial')
nt.links.new(tex.outputs['Color'],emi.inputs['Color']); nt.links.new(emi.outputs['Emission'],out.inputs['Surface'])
bpy.ops.mesh.primitive_plane_add(size=1, location=(0,0,0))
sp=bpy.context.object; sp.name='ScreenPlane'; sp.data.materials.append(m)
sp.scale=(0.069,0.123,1); sp.rotation_euler=(math.radians(90),0,math.radians(180))
sp.parent=root; sp.location=(0,0.008,0.004)

# ---- props: move pears/plate aside, add cup/notebook/pen ----
for n in ['Pear','Pear.001','Pear.002','Talir']:
    o=bpy.data.objects.get(n)
    if o: o.location.x=1.90; o.location.y=-2.58
cup=bpy.data.objects.get('Cup Kitchen')
if cup:
    c=cup.copy(); c.data=cup.data.copy(); sc.collection.objects.link(c)
    c.location=(1.12,-2.56,0.75); c.scale=(0.55,0.55,0.55)
# notebook
bpy.ops.mesh.primitive_cube_add(size=1, location=(1.76,-2.64,0.752))
nb=bpy.context.object; nb.name='Notebook'; nb.scale=(0.19,0.13,0.012)
nb.data.materials.append(make_mat('NotebookCover',(0.07,0.08,0.09),0.0,0.6))
bpy.ops.mesh.primitive_cube_add(size=1, location=(1.77,-2.64,0.765))
pg=bpy.context.object; pg.name='Pages'; pg.scale=(0.18,0.12,0.004)
pg.data.materials.append(make_mat('Paper',(0.82,0.79,0.72),0.0,0.85))
# pen
bpy.ops.mesh.primitive_cylinder_add(radius=0.004, depth=0.14, location=(1.83,-2.54,0.775), rotation=(0,math.radians(90),math.radians(25)))
pen=bpy.context.object; pen.data.materials.append(make_mat('Pen',(0.02,0.02,0.02),0.7,0.3))

# ---- lights ----
def area(name,loc,target,energy,size,color):
    ld=bpy.data.lights.new(name,'AREA'); ld.energy=energy; ld.size=size; ld.color=color
    lo=bpy.data.objects.new(name,ld); sc.collection.objects.link(lo); lo.location=loc
    d=Vector(target)-Vector(loc); lo.rotation_euler=d.to_track_quat('-Z','Y').to_euler()
    return lo
area('Dawn',(4.4,-4.6,2.0),(2.0,-2.4,0.8),260,2.2,(1.0,0.62,0.38))
area('Fill',(2.9,-3.4,1.55),(1.6,-2.4,0.85),55,1.8,(0.35,0.5,1.0))
area('Rim',(2.4,-1.2,1.5),(1.7,-2.4,0.9),90,0.8,(1.0,0.78,0.55))
# screen glow
lg=bpy.data.lights.new('ScreenGlow','POINT'); lg.energy=2.2; lg.color=(0.55,0.85,0.75); lg.shadow_soft_size=0.05
go=bpy.data.objects.new('ScreenGlow',lg); sc.collection.objects.link(go); go.location=(1.58,-2.30,0.9)

# studio backdrop
bd=bpy.data.images.load(os.path.join(ROOT,'assets/backdrop.png'))
bm=bpy.data.materials.new('Backdrop'); bm.use_nodes=True; bt=bm.node_tree; bt.nodes.clear()
tx=bt.nodes.new('ShaderNodeTexImage'); tx.image=bd
em=bt.nodes.new('ShaderNodeEmission'); em.inputs['Strength'].default_value=0.55
out=bt.nodes.new('ShaderNodeOutputMaterial'); bt.links.new(tx.outputs['Color'],em.inputs['Color']); bt.links.new(em.outputs['Emission'],out.inputs['Surface'])
bpy.ops.mesh.primitive_plane_add(size=1, location=(2.0,-1.28,1.7))
bp=bpy.context.object; bp.name='Backdrop'; bp.scale=(6.0,3.6,1); bp.rotation_euler=(math.radians(90),0,0); bp.data.materials.append(bm)

# warm backlight/rim behind the phone
ld=bpy.data.lights.new('BackRim','AREA'); ld.energy=70; ld.size=1.4; ld.color=(1.0,0.70,0.44)
lo=bpy.data.objects.new('BackRim',ld); sc.collection.objects.link(lo); lo.location=(1.1,-1.25,1.45)
d=Vector((1.6,-2.35,0.9))-lo.location; lo.rotation_euler=d.to_track_quat('-Z','Y').to_euler()

# ---- camera ----
cd=bpy.data.cameras.new('HeroCam'); cam=bpy.data.objects.new('HeroCam',cd); sc.collection.objects.link(cam); sc.camera=cam
cd.lens=60; cd.dof.use_dof=True; cd.dof.aperture_fstop=2.0
cam.location=(2.32,-2.95,1.32); tgt=Vector((1.55,-2.45,0.86)); d=tgt-cam.location
cam.rotation_euler=d.to_track_quat('-Z','Y').to_euler(); cd.dof.focus_distance=d.length
sh=bpy.data.images.new('ContactShadow',64,64,alpha=True); px=sh.pixels
for yy in range(64):
    for xx in range(64):
        dx=(xx-31.5)/31.5; dy=(yy-31.5)/31.5; v=max(0,1-(dx*dx+dy*dy))**.6
        i=(yy*64+xx)*4; px[i]=0; px[i+1]=0; px[i+2]=0; px[i+3]=v*.55
bpy.ops.mesh.primitive_plane_add(size=1, location=(1.55,-2.36,0.742))
cs=bpy.context.object; cs.name='ContactShadow'; cs.scale=(0.46,0.36,1)
ms=bpy.data.materials.new('ShadowMat'); ms.use_nodes=True; ms.blend_method='BLEND'
st=ms.node_tree; st.nodes.clear(); tx=st.nodes.new('ShaderNodeTexImage'); tx.image=sh
tr=st.nodes.new('ShaderNodeBsdfTransparent'); em=st.nodes.new('ShaderNodeEmission'); em.inputs['Strength'].default_value=0
mx=st.nodes.new('ShaderNodeMixShader'); outn=st.nodes.new('ShaderNodeOutputMaterial')
st.links.new(tx.outputs['Alpha'],mx.inputs['Fac']); st.links.new(tr.outputs['BSDF'],mx.inputs[1]); st.links.new(em.outputs['Emission'],mx.inputs[2]); st.links.new(mx.outputs['Shader'],outn.inputs['Surface'])
cs.data.materials.append(ms)
sh=bpy.data.images.new('ContactShadow',64,64,alpha=True); px=sh.pixels
for yy in range(64):
    for xx in range(64):
        dx=(xx-31.5)/31.5; dy=(yy-31.5)/31.5; v=max(0,1-(dx*dx+dy*dy))**.6
        i=(yy*64+xx)*4; px[i]=0; px[i+1]=0; px[i+2]=0; px[i+3]=v*.65
bpy.ops.mesh.primitive_plane_add(size=1, location=(1.55,-2.50,0.742))
cs=bpy.context.object; cs.name='ContactShadow'; cs.scale=(0.44,0.34,1)
ms=bpy.data.materials.new('ShadowMat'); ms.use_nodes=True; ms.blend_method='BLEND'
st=ms.node_tree; st.nodes.clear(); tx=st.nodes.new('ShaderNodeTexImage'); tx.image=sh
tr=st.nodes.new('ShaderNodeBsdfTransparent'); em=st.nodes.new('ShaderNodeEmission'); em.inputs['Strength'].default_value=0
mx=st.nodes.new('ShaderNodeMixShader'); outn=st.nodes.new('ShaderNodeOutputMaterial')
st.links.new(tx.outputs['Alpha'],mx.inputs['Fac']); st.links.new(tr.outputs['BSDF'],mx.inputs[1]); st.links.new(em.outputs['Emission'],mx.inputs[2]); st.links.new(mx.outputs['Shader'],outn.inputs['Surface'])
cs.data.materials.append(ms)
sc.render.filepath=os.path.join(ROOT,'assets/blender/hero_final.png')
bpy.ops.render.render(write_still=True)
print('DONE')
