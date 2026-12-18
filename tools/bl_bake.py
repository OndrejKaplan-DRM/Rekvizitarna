"""Blender (bpy): úsporný model dostane UV, ostré hrany a zapečený detail z detailního.

Volání: python bl_bake.py <hi.glb> <lo.glb> <out_dir> <recipe.json>
Výstup v out_dir: lo_uv.glb (UV, normály, tečny; bez materiálů), normal.npy, ao.npy,
curv.npy (float32, RGBA, řádky od spodu jako v Blenderu) a bake.json (časy, počty).
Díly se párují podle jména uzlu; každý úsporný díl se peče jen ze svého detailního.
"""
import bpy  # noqa: F401  (musí být před bmesh)
import bmesh
import json
import math
import os
import sys
import time

import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

T0 = time.time()
hi_path, lo_path, out_dir, recipe_path = sys.argv[1:5]
R = json.load(open(recipe_path))
B = R.get('bake', {})
SIZE = int(B.get('size', 1024))
SS = int(B.get('supersample', 1))   # normála a hrany se pečou SS× větší a compose je zmenší (vyhlazení hran)
SMOOTH = math.radians(B.get('smooth_angle', 40))
UV_ANGLE = math.radians(B.get('uv_angle', 50))
UV_MARGIN = B.get('uv_margin', 0.004)
AO_SAMPLES = int(B.get('ao_samples', 32))
AO_DIST = B.get('ao_distance', 0.4)
CAGE = B.get('cage', 0.012)
DIST = B.get('dist', 0.04)
PART = B.get('part', {})
BEVEL = B.get('bevel', 0.004)
CULL = B.get('cull_hidden', True)
GROUND = B.get('ground_y', None)
log = {'size': SIZE, 'steps': {}}


def step(name, t):
    log['steps'][name] = round(time.time() - t, 2)
    print(f'[bake] {name}: {log["steps"][name]} s', flush=True)


bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.render.engine = 'CYCLES'
sc.cycles.device = 'CPU'
sc.render.threads_mode = 'FIXED'
sc.render.threads = 2
sc.view_settings.view_transform = 'Standard'


def import_glb(path, prefix):
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=path)
    new = [o for o in bpy.data.objects if o not in before]
    for o in new:
        o.select_set(o.type == 'MESH')
    bpy.context.view_layer.objects.active = next((o for o in new if o.type == 'MESH'), None)
    bpy.ops.object.parent_clear(type='CLEAR_KEEP_TRANSFORM')
    bpy.ops.object.make_single_user(object=True, obdata=True)
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    parts = {}
    for o in new:
        if o.type != 'MESH':
            bpy.data.objects.remove(o)
            continue
        base = o.name.split('.')[0]
        o.name = prefix + base
        o.data.name = prefix + base
        parts[base] = o
    bpy.ops.object.select_all(action='DESELECT')
    return parts


t = time.time()
LO = import_glb(lo_path, 'lo_')
HI = import_glb(hi_path, 'hi_')
PAIR = B.get('pair', {})
missing = sorted(n for n in LO if PAIR.get(n, n) not in HI)
if missing:
    raise SystemExit(f'chybí detailní díly: {missing}')
step('import', t)


def prep_low(o, name):
    """Svaří vrcholy, ostré hrany podle úhlu (po dílech: PART[díl].smooth ve stupních), hladké stínování."""
    smooth = math.radians(PART.get(name, {}).get('smooth', math.degrees(SMOOTH)))
    bpy.context.view_layer.objects.active = o
    o.select_set(True)
    try:
        bpy.ops.mesh.customdata_custom_splitnormals_clear()
    except RuntimeError:
        pass
    o.select_set(False)
    bm = bmesh.new()
    bm.from_mesh(o.data)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
    bm.normal_update()
    for e in bm.edges:
        e.smooth = not (e.is_boundary or (e.is_manifold and e.calc_face_angle(0) > smooth))
    for f in bm.faces:
        f.smooth = True
    bm.to_mesh(o.data)
    bm.free()


def cull_hidden(objs, n_dirs=48):
    """Smaže plochy, na které není vidět z žádného směru (dno na zemi, styk dílů)."""
    verts, polys, owner = [], [], []
    for o in objs:
        base = len(verts)
        verts += [v.co.copy() for v in o.data.vertices]
        for p in o.data.polygons:
            polys.append([base + i for i in p.vertices])
            owner.append((o, p.index))
    tree = BVHTree.FromPolygons(verts, polys)
    rng = np.random.default_rng(7)
    removed = 0
    gold = math.pi * (3 - math.sqrt(5))
    for o in objs:
        me = o.data
        dead = []
        for p in me.polygons:
            n = p.normal
            if GROUND is not None and n.z < -0.9 and p.center.z < GROUND + 0.002:
                dead.append(p.index)
                continue
            vs = [me.vertices[i].co for i in p.vertices]
            pts = [p.center] + [p.center.lerp(v, 0.85) for v in vs] + \
                  [p.center.lerp((vs[i] + vs[(i + 1) % len(vs)]) * 0.5, 0.85) for i in range(len(vs))]
            a = Vector((1, 0, 0)) if abs(n.x) < 0.9 else Vector((0, 1, 0))
            u = n.cross(a).normalized()
            w = n.cross(u)
            seen = False
            off = rng.random()
            for c0 in pts:
                c = c0 + n * 0.002
                for k in range(n_dirs):
                    z = (k + off) / n_dirs
                    r = math.sqrt(max(0.0, 1 - z * z))
                    ph = k * gold
                    d = (u * (r * math.cos(ph)) + w * (r * math.sin(ph)) + n * z).normalized()
                    if tree.ray_cast(c, d, 50.0)[0] is None:
                        seen = True
                        break
                if seen:
                    break
            if not seen:
                dead.append(p.index)
        if dead:
            bm = bmesh.new()
            bm.from_mesh(me)
            bm.faces.ensure_lookup_table()
            bmesh.ops.delete(bm, geom=[bm.faces[i] for i in dead], context='FACES')
            bm.to_mesh(me)
            bm.free()
            removed += len(dead)
    return removed


t = time.time()
for name, o in LO.items():
    prep_low(o, name)
log['culled_faces'] = cull_hidden(list(LO.values())) if CULL else 0
step('lowpoly', t)

# UV všech úsporných dílů najednou: jedno sdílené pole, jedna textura, jedno volání kreslení.
# Švy: ostré hrany (stejné jako u stínování) a u rotačních dílů 4 poledníkové řezy; pak ABF
# rozvinutí do pásů, které se balí mnohem lépe než prstence z chytré projekce (pokrytí 48 % → víc).
def mark_seams(o, cuts=4):
    bm = bmesh.new()
    bm.from_mesh(o.data)
    az = {}
    for v in bm.verts:
        if math.hypot(v.co.x, v.co.y) > 1e-4:
            az[v.index] = math.degrees(math.atan2(v.co.y, v.co.x)) % 360
    uniq = sorted({round(a, 1) for a in az.values()})
    chosen = set()
    if len(uniq) >= 8:
        step_ = len(uniq) / cuts
        chosen = {uniq[int(i * step_)] for i in range(cuts)}
    for e in bm.edges:
        sharp = not e.smooth
        cut = False
        if chosen:
            a, b = e.verts
            if a.index in az and b.index in az and abs(az[a.index] - az[b.index]) < 0.05 and round(az[a.index], 1) in chosen:
                cut = True
        e.seam = sharp or cut or e.is_boundary
    bm.to_mesh(o.data)
    bm.free()


t = time.time()
for o in LO.values():
    if B.get('uv', 'abf') == 'abf':
        mark_seams(o)
    o.select_set(True)
bpy.context.view_layer.objects.active = next(iter(LO.values()))
bpy.ops.object.mode_set(mode='EDIT')
bpy.ops.mesh.select_all(action='SELECT')
if B.get('uv', 'abf') == 'abf':
    bpy.ops.uv.unwrap(method='ANGLE_BASED', margin=0.0)
else:
    bpy.ops.uv.smart_project(angle_limit=UV_ANGLE, island_margin=UV_MARGIN, area_weight=0.0,
                             correct_aspect=True, scale_to_bounds=False)
bpy.ops.uv.select_all(action='SELECT')
bpy.ops.uv.average_islands_scale()
bpy.ops.uv.pack_islands(rotate=True, margin=UV_MARGIN, shape_method='CONCAVE')
bpy.ops.object.mode_set(mode='OBJECT')
bpy.ops.object.select_all(action='DESELECT')
step('uv', t)


# materiály: úsporné díly cílová textura, detailní vyzařují vypouklost
img = {}
for nm, col in (('normal', (0.5, 0.5, 1.0, 1.0)), ('ao', (1, 1, 1, 1)), ('edge', (0, 0, 0, 1))):
    sz = SIZE * SS
    im = bpy.data.images.new(nm, sz, sz, alpha=False, float_buffer=True)
    im.colorspace_settings.name = 'Non-Color'
    im.pixels.foreach_set(np.tile(np.array(col, np.float32), sz * sz))
    img[nm] = im
mat_lo = bpy.data.materials.new('bake_target')
mat_lo.use_nodes = True
tex = mat_lo.node_tree.nodes.new('ShaderNodeTexImage')
mat_lo.node_tree.nodes.active = tex
for o in LO.values():
    o.data.materials.clear()
    o.data.materials.append(mat_lo)
    for a in ('visible_camera', 'visible_diffuse', 'visible_glossy', 'visible_transmission',
              'visible_volume_scatter', 'visible_shadow'):
        setattr(o, a, False)
def hi_material(kind):
    """Detailní díly: normála se zaoblenými hranami (uzel Bevel, ray tracing v Cycles);
    pro masku hran vyzařují 1 - n_bevel · n_geom."""
    m = bpy.data.materials.new('hi_' + kind)
    m.use_nodes = True
    nt = m.node_tree
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    out = nt.nodes.new('ShaderNodeOutputMaterial')
    bev = nt.nodes.new('ShaderNodeBevel')
    bev.samples = 8
    bev.inputs['Radius'].default_value = BEVEL
    if kind == 'plain':
        bs = nt.nodes.new('ShaderNodeBsdfDiffuse')
        nt.links.new(bs.outputs['BSDF'], out.inputs['Surface'])
    elif kind == 'normal':
        bs = nt.nodes.new('ShaderNodeBsdfDiffuse')
        nt.links.new(bev.outputs['Normal'], bs.inputs['Normal'])
        nt.links.new(bs.outputs['BSDF'], out.inputs['Surface'])
    else:
        geo = nt.nodes.new('ShaderNodeNewGeometry')
        dot = nt.nodes.new('ShaderNodeVectorMath')
        dot.operation = 'DOT_PRODUCT'
        nt.links.new(bev.outputs['Normal'], dot.inputs[0])
        nt.links.new(geo.outputs['True Normal'], dot.inputs[1])
        sub = nt.nodes.new('ShaderNodeMath')
        sub.operation = 'SUBTRACT'
        sub.inputs[0].default_value = 1.0
        nt.links.new(dot.outputs['Value'], sub.inputs[1])
        mul = nt.nodes.new('ShaderNodeMath')
        mul.operation = 'MULTIPLY'
        mul.use_clamp = True
        mul.inputs[1].default_value = 4.0
        nt.links.new(sub.outputs['Value'], mul.inputs[0])
        em = nt.nodes.new('ShaderNodeEmission')
        nt.links.new(mul.outputs['Value'], em.inputs['Color'])
        nt.links.new(em.outputs['Emission'], out.inputs['Surface'])
    return m


MAT_HI = {k: hi_material(k) for k in ('normal', 'edge', 'plain')}


def set_hi(kind):
    for o in HI.values():
        o.data.materials.clear()
        o.data.materials.append(MAT_HI[kind])


world = bpy.data.worlds.new('w')
sc.world = world
world.light_settings.distance = AO_DIST


def bake_all(kind, image, samples):
    tex.image = image
    sc.cycles.samples = samples
    for name, lo in LO.items():
        bpy.ops.object.select_all(action='DESELECT')
        HI[PAIR.get(name, name)].select_set(True)
        lo.select_set(True)
        bpy.context.view_layer.objects.active = lo
        pp = PART.get(name, {})
        bpy.ops.object.bake(type=kind, use_selected_to_active=True, cage_extrusion=pp.get('cage', CAGE),
                            max_ray_distance=pp.get('dist', DIST), margin=6 * SS, margin_type='EXTEND',
                            use_clear=False, normal_space='TANGENT', target='IMAGE_TEXTURES')


for kind, key, smp, mat in (('NORMAL', 'normal', 4, 'normal'), ('EMIT', 'edge', 4, 'edge'),
                             ('AO', 'ao', max(8, AO_SAMPLES // (SS * SS) * 2), 'plain')):
    t = time.time()
    set_hi(mat)
    bake_all(kind, img[key], smp)
    sz = img[key].size[0]
    arr = np.empty(sz * sz * 4, np.float32)
    img[key].pixels.foreach_get(arr)
    np.save(os.path.join(out_dir, f'{key}.npy'), arr.reshape(sz, sz, 4))
    step(f'bake_{key}', t)

t = time.time()
for o in HI.values():
    o.hide_set(True)
bpy.ops.object.select_all(action='DESELECT')
for name, o in LO.items():
    o.name = name
    o.data.materials.clear()
    o.select_set(True)
bpy.ops.export_scene.gltf(filepath=os.path.join(out_dir, 'lo_uv.glb'), export_format='GLB',
                          use_selection=True, export_texcoords=True, export_normals=True,
                          export_tangents=True, export_materials='NONE', export_yup=True)
step('export', t)
log['parts'] = {n: {'lo_faces': len(o.data.polygons)} for n, o in LO.items()}
log['total_s'] = round(time.time() - T0, 2)
json.dump(log, open(os.path.join(out_dir, 'bake.json'), 'w'), indent=1)
print('[bake] hotovo', log['total_s'], 's', flush=True)
