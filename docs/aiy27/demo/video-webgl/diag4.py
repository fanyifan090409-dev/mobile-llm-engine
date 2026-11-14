import bpy, os
ROOT='/Users/fanyifan/Documents/Qoder/2026-10-23/90ee63b2/docs/aiy27/demo/video-webgl'
src=open(os.path.join(ROOT,'build_hero_v2.py')).read()
part=src.split("# ---- props")[0]
exec(part)
tb=bpy.data.objects['Plane.005']
for i,m in enumerate(tb.data.materials):
    print('SLOT',i,m.name)
    if m and m.use_nodes:
        bsdf=[n for n in m.node_tree.nodes if n.type=='BSDF_PRINCIPLED'][0]
        bc=bsdf.inputs['Base Color']
        print('  base default',tuple(round(v,3) for v in bc.default_value), 'linked',bc.is_linked)
        for l in m.node_tree.links:
            print('  link',l.from_node.name,'->',l.to_node.name,l.to_socket.name)
# also find big horizontal surfaces near z=0.74
for o in bpy.data.objects:
    if o.type=='MESH' and abs(o.location.z+0.0)<0.2 and o.dimensions.x>1.0 and o.dimensions.y>0.5:
        print('SURF',o.name, tuple(round(v,2) for v in o.location), tuple(round(v,2) for v in o.dimensions), [mm.name if mm else None for mm in o.data.materials][:4])
