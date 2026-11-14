import bpy, math, os
from mathutils import Vector
from bpy_extras.object_utils import world_to_camera_view

ROOT='/Users/fanyifan/Documents/Qoder/2026-10-23/90ee63b2/docs/aiy27/demo/video-webgl'
exec(open(os.path.join(ROOT,'build_hero_v2.py')).read().split("# ---- camera ----")[0])

sc=bpy.context.scene
cam_old=sc.camera
cd=bpy.data.cameras.new('DiagCam'); cam=bpy.data.objects.new('DiagCam',cd); sc.collection.objects.link(cam); sc.camera=cam
cd.sensor_fit='HORIZONTAL'; cd.sensor_width=36; cd.lens=65
cam.location=(2.25,-2.98,1.256); tgt=Vector((1.56,-2.47,0.845)); d=tgt-cam.location
cam.rotation_euler=d.to_track_quat('-Z','Y').to_euler()

def wbbox(objs):
    pts=[]
    for o in objs:
        if o.type!='MESH': continue
        for c in o.bound_box:
            pts.append(o.matrix_world@Vector(c))
    xs=[p.x for p in pts]; ys=[p.y for p in pts]; zs=[p.z for p in pts]
    return (min(xs),min(ys),min(zs)),(max(xs),max(ys),max(zs))

imp=[o for o in bpy.data.objects if o.name.startswith(('Object_','Plane_','Sphere','Cube')) and o.type=='MESH']
allm=[o for o in bpy.data.objects if o.type=='MESH' and o.name not in ('Plane.005','Backdrop','ScreenPlane','Notebook','Pages','Pen','PhoneShadow','CupShadow')]
print('SCENE unit', sc.unit_settings.scale_length, sc.unit_settings.system)
ph=[o for o in bpy.data.objects if o.parent and o.parent.name=='PhoneRoot']
mn,mx=wbbox(ph)
print('PHONE bbox', mn, mx, 'size', (mx[0]-mn[0],mx[1]-mn[1],mx[2]-mn[2]))
sp=bpy.data.objects['ScreenPlane']; mn2,mx2=wbbox([sp])
print('SCREEN bbox', mn2, mx2)
print('CAM loc', tuple(cam.location), 'lens', cd.lens, 'sensor', cd.sensor_width, 'fit', cd.sensor_fit, 'res', sc.render.resolution_x, sc.render.resolution_y)

for label,pt in [('phone_bottom',Vector((1.55,-2.50,0.742))),('phone_top',Vector((1.55,-2.50,0.902))),('screen_bottom',Vector((1.55,-2.50,0.7425))),('screen_top',Vector((1.55,-2.50,0.8655)))]:
    v=world_to_camera_view(sc,cam,pt)
    print(label, 'ndc', round(v.x,3), round(v.y,3), 'px_y', round(v.y*540,1))
print('table plane005 loc', tuple(bpy.data.objects['Plane.005'].location), 'dims', tuple(bpy.data.objects['Plane.005'].dimensions))

# solve required distance scale for 60% height
print('DONE-DIAG')
