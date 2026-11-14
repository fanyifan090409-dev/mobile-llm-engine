import bpy
for o in bpy.data.objects:
    if o.type=='MESH' and ('Chair' in o.name or 'chair' in o.name or 'Talir' in o.name or 'Cup' in o.name or 'Pear' in o.name):
        print(o.name, tuple(round(v,2) for v in o.location), tuple(round(v,2) for v in o.dimensions), [m.name if m else None for m in o.data.materials][:3])
