import bpy, math, os, random
from mathutils import Vector
ROOT='/Users/fanyifan/Documents/Qoder/2026-10-23/90ee63b2/docs/aiy27/demo/video-webgl'
for o in bpy.data.objects: o.hide_render=False
for c in bpy.data.collections: c.hide_render=False
for o in bpy.data.objects:
    if o.type=='LIGHT': o.hide_render=True
# clear foreground chairs that would block the phone/window
for n in ['Chair','Chair_Thonet.003']:
    o=bpy.data.objects.get(n)
    if o: o.hide_render=True
sc=bpy.context.scene
sc.render.engine='BLENDER_EEVEE'
sc.render.resolution_x=960; sc.render.resolution_y=540; sc.render.resolution_percentage=100
sc.render.image_settings.file_format='PNG'
try: sc.eevee.taa_render_samples=64
except: pass
sc.view_settings.view_transform='AgX'; sc.view_settings.look='AgX - Medium High Contrast'; sc.view_settings.exposure=0.25
sc.world.use_nodes=True
bg=sc.world.node_tree.nodes.get('Background')
if bg: bg.inputs[1].default_value=0.008

def pbr(name,color,metal,rough,alpha=1.0):
    m=bpy.data.materials.new(name); m.use_nodes=True
    b=m.node_tree.nodes.get('Principled BSDF')
    b.inputs['Base Color'].default_value=(*color,1); b.inputs['Metallic'].default_value=metal; b.inputs['Roughness'].default_value=rough
    if alpha<1:
        b.inputs['Alpha'].default_value=alpha; m.blend_method='BLEND'; 
        try: m.shadow_method='HASHED'
        except: pass
    return m
def box(name,loc,scale,mat):
    bpy.ops.mesh.primitive_cube_add(size=1,location=loc); o=bpy.context.object; o.name=name; o.scale=scale
    o.data.materials.append(mat); return o
def plane(name,loc,size,mat,rot=(math.radians(-90),0,0)):
    bpy.ops.mesh.primitive_plane_add(size=1,location=loc); o=bpy.context.object; o.name=name
    o.scale=(size[0],size[1],1); o.rotation_euler=rot; o.data.materials.append(mat); return o

# ---- window wall ----
wall=pbr('Plaster',(0.13,0.125,0.12),0,0.92)
dark=pbr('Frame',(0.035,0.032,0.03),0.3,0.45)
wmat=pbr('WindowWall',(0.1,0.095,0.09),0,0.9)
# wall pieces around opening x 0..4, z .55..2.8 at y -1.03
box('WallL',(-0.55,-1.03,1.5),(1.1,0.1,3.0),wall)
box('WallR',(4.55,-1.03,1.5),(1.1,0.1,3.0),wall)
box('WallTop',(2.0,-1.03,3.0),(4.0,0.1,0.5),wall)
box('WallBot',(2.0,-1.03,0.275),(4.0,0.1,0.55),wall)
# window image
win=bpy.data.images.load(os.path.join(ROOT,'assets/dawn-window.png'))
m=bpy.data.materials.new('DawnWindow'); m.use_nodes=True; nt=m.node_tree; nt.nodes.clear()
tex=nt.nodes.new('ShaderNodeTexImage'); tex.image=win
emi=nt.nodes.new('ShaderNodeEmission'); emi.inputs['Strength'].default_value=1.05
out=nt.nodes.new('ShaderNodeOutputMaterial')
nt.links.new(tex.outputs['Color'],emi.inputs['Color']); nt.links.new(emi.outputs['Emission'],out.inputs['Surface'])
plane('DawnPlane',(2.0,-1.06,1.675),(4.0,2.25),m,rot=(math.radians(90),0,0))
# frame
box('FrameBot',(2.0,-0.98,0.55),(4.08,0.16,0.1),dark)
box('FrameTop',(2.0,-0.98,2.81),(4.08,0.16,0.1),dark)
box('FrameL',(0.0,-0.98,1.68),(0.1,0.16,2.35),dark)
box('FrameR',(4.0,-0.98,1.68),(0.1,0.16,2.35),dark)
for x in (1.0,2.0,3.0): box('Mullion%.1f'%x,(x,-0.99,1.68),(0.05,0.12,2.26),dark)
box('Sill',(2.0,-0.9,0.5),(4.2,0.34,0.07),dark)
# curtains
ctex=bpy.data.images.load(os.path.join(ROOT,'assets/curtain-fabric.png'))
cm=bpy.data.materials.new('Curtain'); cm.use_nodes=True
b=cm.node_tree.nodes.get('Principled BSDF'); b.inputs['Base Color'].default_value=(0.72,0.68,0.62,1)
b.inputs['Roughness'].default_value=0.92; b.inputs['Alpha'].default_value=0.5; cm.blend_method='BLEND'
t=cm.node_tree.nodes.new('ShaderNodeTexImage'); t.image=ctex
cm.node_tree.links.new(t.outputs['Color'],b.inputs['Base Color'])
for x in (0.28,3.72):
    bpy.ops.mesh.primitive_grid_add(x_subdivisions=24,y_subdivisions=24,size=1,location=(x,-0.94,1.55))
    c=bpy.context.object; c.name='Curtain%.2f'%x; c.scale=(0.55,2.35,1); c.rotation_euler=(math.radians(90),0,0)
    me=c.data
    for v in me.vertices: v.co.z += 0.035*math.sin(v.co.x*26.0)
    c.data.materials.append(cm)

# ---- phone ----
bpy.ops.import_scene.gltf(filepath=os.path.join(ROOT,'assets/models/phone.glb'))
imp=[o for o in bpy.context.selected_objects if o.type=='MESH']
root=bpy.data.objects.new('PhoneRoot',None); sc.collection.objects.link(root)
for o in imp:
    o.parent=root; o.matrix_parent_inverse=root.matrix_world.inverted()
root.location=(1.55,-2.36,0.83); root.rotation_euler=(0,0,math.radians(-132))
mat_body=pbr('PhoneBody',(0.015,0.015,0.018),0.4,0.35)
mat_frame=pbr('PhoneFrame',(0.14,0.15,0.17),1.0,0.28)
mat_glass=pbr('LensGlass',(0.002,0.002,0.003),0.2,0.06)
for o in imp:
    d=o.dimensions
    if abs(d.z-0.131)<0.004 and abs(d.x-0.077)<0.004: o.data.materials.clear(); o.data.materials.append(mat_body)
    elif abs(d.z-0.16)<0.006: o.data.materials.clear(); o.data.materials.append(mat_frame)
    elif d.z<0.05 and d.x>0.015: o.data.materials.clear(); o.data.materials.append(mat_glass)
    else: o.data.materials.clear(); o.data.materials.append(mat_body)
ui=bpy.data.images.load(os.path.join(ROOT,'assets/screen-ui.png'))
sm=bpy.data.materials.new('ScreenUI'); sm.use_nodes=True; st=sm.node_tree; st.nodes.clear()
tx=st.nodes.new('ShaderNodeTexImage'); tx.image=ui; em=st.nodes.new('ShaderNodeEmission'); em.inputs['Strength'].default_value=1.5
ou=st.nodes.new('ShaderNodeOutputMaterial'); st.links.new(tx.outputs['Color'],em.inputs['Color']); st.links.new(em.outputs['Emission'],ou.inputs['Surface'])
bpy.ops.mesh.primitive_plane_add(size=1,location=(0,0,0)); sp=bpy.context.object; sp.name='ScreenPlane'
sp.data.materials.append(sm); sp.scale=(0.069,0.123,1); sp.rotation_euler=(math.radians(90),0,math.radians(180))
sp.parent=root; sp.location=(0,0.008,0.004)

# ---- props ----
for n in ['Pear','Pear.001','Pear.002','Talir']:
    o=bpy.data.objects.get(n)
    if o: o.location.x+=0.40
cup=bpy.data.objects.get('Cup Kitchen')
if cup:
    c=cup.copy(); c.data=cup.data.copy(); sc.collection.objects.link(c)
    c.location=(1.22,-2.58,0.75); c.scale=(0.5,0.5,0.5)
bpy.ops.mesh.primitive_cube_add(size=1,location=(1.92,-2.60,0.752)); nb=bpy.context.object; nb.name='Notebook'; nb.scale=(0.18,0.12,0.012)
nb.data.materials.append(pbr('NotebookCover',(0.06,0.07,0.08),0,0.6))
bpy.ops.mesh.primitive_cube_add(size=1,location=(1.93,-2.60,0.765)); pg=bpy.context.object; pg.name='Pages'; pg.scale=(0.17,0.11,0.004)
pg.data.materials.append(pbr('Paper',(0.82,0.79,0.72),0,0.85))
bpy.ops.mesh.primitive_cylinder_add(radius=0.004,depth=0.13,location=(1.98,-2.50,0.775),rotation=(0,math.radians(90),math.radians(25)))
pen=bpy.context.object; pen.data.materials.append(pbr('Pen',(0.01,0.01,0.01),0.7,0.3))

# ---- lights ----
def area(name,loc,target,energy,size,color,sy=None):
    ld=bpy.data.lights.new(name,'AREA'); ld.energy=energy; ld.size=size; ld.color=color
    if sy: ld.shape='RECTANGLE'; ld.size_y=sy
    lo=bpy.data.objects.new(name,ld); sc.collection.objects.link(lo); lo.location=loc
    d=Vector(target)-Vector(loc); lo.rotation_euler=d.to_track_quat('-Z','Y').to_euler(); return lo
area('WindowLight',(2.0,-1.12,1.7),(2.0,-2.5,0.8),520,3.6,(1.0,0.6,0.34),2.0)
area('CoolFill',(2.7,-3.35,1.5),(1.7,-2.36,0.88),26,1.8,(0.45,0.58,1.0))
area('WarmEdge',(0.45,-1.9,1.2),(1.55,-2.35,0.9),40,0.7,(1.0,0.76,0.5))
lg=bpy.data.lights.new('ScreenGlow','POINT'); lg.energy=1.6; lg.color=(0.55,0.9,0.8); lg.shadow_soft_size=0.06
go=bpy.data.objects.new('ScreenGlow',lg); sc.collection.objects.link(go); go.location=(1.58,-2.29,0.9)

# dust
random.seed(11)
for i in range(9):
    x=1.0+random.random()*1.6; y=-1.5-random.random()*0.9; z=0.95+random.random()*0.7
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=1,radius=0.0013,location=(x,y,z))
    dd=bpy.context.object; mm=bpy.data.materials.new('Dust%d'%i); mm.use_nodes=True
    nn=mm.node_tree.nodes.get('Principled BSDF'); nn.inputs['Emission Color'].default_value=(1,0.8,0.55,1); nn.inputs['Emission Strength'].default_value=2.5
    dd.data.materials.append(mm)

# camera
cd=bpy.data.cameras.new('HeroCam'); cam=bpy.data.objects.new('HeroCam',cd); sc.collection.objects.link(cam); sc.camera=cam
cd.lens=75; cd.dof.use_dof=True; cd.dof.aperture_fstop=2.0
cam.location=(2.34,-2.9,1.08); tgt=Vector((1.6,-2.35,0.84)); d=tgt-cam.location
cam.rotation_euler=d.to_track_quat('-Z','Y').to_euler(); cd.dof.focus_distance=d.length

sc.render.filepath=os.path.join(ROOT,'assets/blender/test_dawn_hero.png')
bpy.ops.render.render(write_still=True)
# debug wide
cd2=bpy.data.cameras.new('Wide'); c2=bpy.data.objects.new('Wide',cd2); sc.collection.objects.link(c2); sc.camera=c2
cd2.lens=35; cd2.dof.use_dof=False
c2.location=(2.2,-4.6,1.7); d2=Vector((2.0,-0.9,1.5))-c2.location; c2.rotation_euler=d2.to_track_quat('-Z','Y').to_euler()
sc.render.filepath=os.path.join(ROOT,'assets/blender/test_dawn_wide.png')
bpy.ops.render.render(write_still=True)
print('DONE')

# contact shadow (horizontal, under phone)
sh=bpy.data.images.new('ContactShadow',64,64,alpha=True); px=sh.pixels
for yy in range(64):
    for xx in range(64):
        dx=(xx-31.5)/31.5; dy=(yy-31.5)/31.5; v=max(0,1-(dx*dx+dy*dy))**.6
        i=(yy*64+xx)*4; px[i]=0; px[i+1]=0; px[i+2]=0; px[i+3]=v*.6
bpy.ops.mesh.primitive_plane_add(size=1, location=(1.55,-2.36,0.742))
cs=bpy.context.object; cs.name='ContactShadow'; cs.scale=(0.5,0.42,1)
ms=bpy.data.materials.new('ShadowMat'); ms.use_nodes=True; ms.blend_method='BLEND'
st=ms.node_tree; st.nodes.clear(); tx=st.nodes.new('ShaderNodeTexImage'); tx.image=sh
tr=st.nodes.new('ShaderNodeBsdfTransparent'); em=st.nodes.new('ShaderNodeEmission'); em.inputs['Strength'].default_value=0
mx=st.nodes.new('ShaderNodeMixShader'); outn=st.nodes.new('ShaderNodeOutputMaterial')
st.links.new(tx.outputs['Alpha'],mx.inputs['Fac']); st.links.new(tr.outputs['BSDF'],mx.inputs[1]); st.links.new(em.outputs['Emission'],mx.inputs[2]); st.links.new(mx.outputs['Shader'],outn.inputs['Surface'])
cs.data.materials.append(ms)
bpy.ops.render.render(write_still=True)
