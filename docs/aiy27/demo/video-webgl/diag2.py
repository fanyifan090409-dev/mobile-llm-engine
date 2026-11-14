import bpy
sc=bpy.context.scene
print('EEVEE attrs:', [a for a in dir(sc.eevee) if 'shadow' in a.lower() or 'ray' in a.lower() or 'gi' in a.lower()])
print('render engine', sc.render.engine)
tb=bpy.data.objects.get('Plane.005')
print('table mats', [(i,m.name if m else None) for i,m in enumerate(tb.data.materials)])
print('table polys', len(tb.data.polygons))
from collections import Counter
print('mat idx counts', Counter(p.material_index for p in tb.data.polygons))
print('has uv', [uv.name for uv in tb.data.uv_layers])
