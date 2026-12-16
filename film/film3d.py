"""3D version of the film, rendered with Blender Cycles (bpy module).

Motion comes from render.py's functions so the picture stays on the same clock as sound.py.
Usage: python film3d.py OUTDIR [--frames a,b,c] [--samples N] [--scale PCT]
Writes OUTDIR/fNNNN.png.
"""
import math, os, sys, random
import bpy, bmesh
from mathutils import Vector, Euler, Matrix

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from timeline import *
import render as M  # crawl, bug_pos, shell_geom, camera, ease, look_target...

ease, smooth, lerp, clamp = M.ease, M.smooth, M.lerp, M.clamp

# ------------------------------------------------------------------ helpers

def P(x, y):
    """2D film px -> 3D (X, Z)."""
    return (x - 360) / 100.0, (GY - y) / 100.0


def mat(name, color, rough=0.5, sss=0.0, coat=0.0, spec=0.5, trans=0.0, alpha=1.0, emit=None, emit_str=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*color, 1)
    b.inputs["Roughness"].default_value = rough
    if sss:
        b.inputs["Subsurface Weight"].default_value = sss
        b.inputs["Subsurface Radius"].default_value = (0.3, 0.15, 0.08)
        b.inputs["Subsurface Scale"].default_value = 0.05
    if coat:
        b.inputs["Coat Weight"].default_value = coat
        b.inputs["Coat Roughness"].default_value = 0.05
    if trans:
        b.inputs["Transmission Weight"].default_value = trans
    if alpha < 1:
        b.inputs["Alpha"].default_value = alpha
    if emit:
        b.inputs["Emission Color"].default_value = (*emit, 1)
        b.inputs["Emission Strength"].default_value = emit_str
    return m


def nodes(m):
    return m.node_tree.nodes, m.node_tree.links, m.node_tree.nodes["Principled BSDF"]


def mesh_obj(name, verts, faces, material=None, smooth_shade=True, subsurf=0):
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    me.update()
    if smooth_shade:
        me.shade_smooth()
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    if material:
        me.materials.append(material)
    if subsurf:
        mod = ob.modifiers.new("ss", "SUBSURF")
        mod.levels = subsurf
        mod.render_levels = subsurf
    return ob


def grid_faces(nu, nv, wrap_v=False):
    f = []
    vv = nv if wrap_v else nv - 1
    for i in range(nu - 1):
        for j in range(vv):
            j2 = (j + 1) % nv
            f.append((i * nv + j, (i + 1) * nv + j, (i + 1) * nv + j2, i * nv + j2))
    return f


def tube(name, n_rings=10, n_sides=10, material=None):
    """unit tube along +Z from 0..1 with radius 1 (scale later)."""
    v = []
    for i in range(n_rings):
        z = i / (n_rings - 1)
        for j in range(n_sides):
            a = 2 * math.pi * j / n_sides
            v.append((math.cos(a), math.sin(a), z))
    f = grid_faces(n_rings, n_sides, True)
    v.append((0, 0, 1)); top = len(v) - 1
    for j in range(n_sides):
        f.append(((n_rings - 1) * n_sides + j, (n_rings - 1) * n_sides + (j + 1) % n_sides, top))
    return mesh_obj(name, v, f, material)


def look_rot(vec):
    return vec.to_track_quat("Z", "Y").to_euler()


# ------------------------------------------------------------------ scene

def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.device = "CPU"
    sc.render.resolution_x, sc.render.resolution_y = W, H
    sc.render.fps = FPS
    sc.cycles.use_denoising = True
    sc.cycles.denoiser = "OPENIMAGEDENOISE"
    sc.cycles.use_adaptive_sampling = True
    sc.cycles.max_bounces = 6
    sc.cycles.diffuse_bounces = 3
    sc.cycles.glossy_bounces = 3
    sc.cycles.transmission_bounces = 6
    sc.cycles.transparent_max_bounces = 12
    sc.cycles.caustics_reflective = False
    sc.cycles.caustics_refractive = False
    sc.cycles.blur_glossy = 1.0
    sc.render.use_persistent_data = True
    sc.render.image_settings.file_format = "PNG"
    try:
        sc.view_settings.view_transform = "AgX"
        sc.view_settings.look = "AgX - Medium High Contrast"
        sc.view_settings.exposure = -0.7
    except Exception:
        pass
    return sc


def build_world(sc):
    w = bpy.data.worlds.new("World")
    sc.world = w
    w.use_nodes = True
    nt = w.node_tree
    sky = nt.nodes.new("ShaderNodeTexSky")
    sky.sky_type = "MULTIPLE_SCATTERING"
    sky.sun_disc = True
    sky.sun_size = math.radians(2.0)
    sky.air_density = 1.4
    bg = nt.nodes["Background"]
    nt.links.new(sky.outputs[0], bg.inputs[0])
    bg.inputs[1].default_value = 0.35
    return sky, bg


SUN_ROT = math.radians(205)  # sun sits in the back-right of frame


def sun_elev(t):
    return math.radians(lerp(24, 0.6, smooth(t / 14.0)))


def build_ground():
    # ground with soil/moss
    m = mat("ground", (0.12, 0.09, 0.05), rough=0.9)
    N, L, b = nodes(m)
    tc = N.new("ShaderNodeTexCoord")
    noise = N.new("ShaderNodeTexNoise"); noise.inputs["Scale"].default_value = 5.0
    noise.inputs["Detail"].default_value = 8
    ramp = N.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].color = (0.045, 0.032, 0.02, 1)
    ramp.color_ramp.elements[1].color = (0.07, 0.10, 0.025, 1)
    ramp.color_ramp.elements[0].position = 0.42
    ramp.color_ramp.elements[1].position = 0.62
    L.new(tc.outputs["Object"], noise.inputs["Vector"])
    L.new(noise.outputs["Fac"], ramp.inputs["Fac"])
    L.new(ramp.outputs["Color"], b.inputs["Base Color"])
    n2 = N.new("ShaderNodeTexNoise"); n2.inputs["Scale"].default_value = 40; n2.inputs["Detail"].default_value = 6
    L.new(tc.outputs["Object"], n2.inputs["Vector"])
    bump = N.new("ShaderNodeBump"); bump.inputs["Strength"].default_value = 0.6
    L.new(n2.outputs["Fac"], bump.inputs["Height"])
    L.new(bump.outputs["Normal"], b.inputs["Normal"])
    # displaced grid
    n = 120
    S = 90.0
    v = []
    for i in range(n):
        for j in range(n):
            x = -S / 2 + S * i / (n - 1)
            y = -20 + S * j / (n - 1)
            v.append((x, y, 0.0))
    mesh_obj("ground", v, grid_faces(n, n), m)
    # (hills/meadow mesh covers from y=10 back)
    # far meadow hills, tall enough to hide the horizon
    mm = mat("meadow", (0.1, 0.16, 0.03), rough=0.8)
    N2, L2, b2 = nodes(mm)
    tc2 = N2.new("ShaderNodeTexCoord"); nz = N2.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 0.08
    nz.inputs["Detail"].default_value = 6
    L2.new(tc2.outputs["Object"], nz.inputs["Vector"])
    rp = N2.new("ShaderNodeValToRGB")
    rp.color_ramp.elements[0].color = (0.05, 0.10, 0.02, 1)
    rp.color_ramp.elements[1].color = (0.22, 0.24, 0.05, 1)
    L2.new(nz.outputs["Fac"], rp.inputs["Fac"]); L2.new(rp.outputs["Color"], b2.inputs["Base Color"])
    hv = []
    nh = 100
    for i in range(nh):
        for j in range(nh):
            x = -120 + 240 * i / (nh - 1)
            y = 14 + 160 * j / (nh - 1)
            z = (smooth((y - 55) / 50) * (3 + 1.5 * math.sin(x * 0.05 + 1.3) + 1 * math.sin(x * 0.13))
                 + smooth((y - 100) / 70) * 14 * (0.7 + 0.3 * math.sin(x * 0.03)))
            hv.append((x, y, z + 0.01))
    mesh_obj("hills", hv, grid_faces(nh, nh), mm)


def grass_material():
    m = mat("grass", (0.08, 0.22, 0.03), rough=0.45, spec=0.4)
    N, L, b = nodes(m)
    b.inputs["Transmission Weight"].default_value = 0.0
    b.inputs["Subsurface Weight"].default_value = 0.3
    b.inputs["Subsurface Radius"].default_value = (0.2, 0.5, 0.1)
    b.inputs["Subsurface Scale"].default_value = 0.02
    # per-blade colour variation from vertex attribute
    attr = N.new("ShaderNodeAttribute"); attr.attribute_name = "var"
    ramp = N.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].color = (0.04, 0.14, 0.02, 1)
    ramp.color_ramp.elements[1].color = (0.30, 0.34, 0.06, 1)
    L.new(attr.outputs["Fac"], ramp.inputs["Fac"])
    # darker at root
    attr2 = N.new("ShaderNodeAttribute"); attr2.attribute_name = "h"
    mix = N.new("ShaderNodeMix"); mix.data_type = "RGBA"; mix.blend_type = "MULTIPLY"
    mix.inputs["Factor"].default_value = 1.0
    gamma = N.new("ShaderNodeMath"); gamma.operation = "POWER"; gamma.inputs[1].default_value = 0.5
    L.new(attr2.outputs["Fac"], gamma.inputs[0])
    L.new(ramp.outputs["Color"], mix.inputs["A"])
    L.new(gamma.outputs[0], mix.inputs["B"])
    L.new(mix.outputs["Result"], b.inputs["Base Color"])
    tl = N.new("ShaderNodeBsdfTranslucent")
    L.new(mix.outputs["Result"], tl.inputs["Color"])
    mixs = N.new("ShaderNodeMixShader"); mixs.inputs[0].default_value = 0.35
    out = N["Material Output"]
    L.new(b.outputs[0], mixs.inputs[1]); L.new(tl.outputs[0], mixs.inputs[2])
    L.new(mixs.outputs[0], out.inputs["Surface"])
    return m


def build_grass():
    rnd = random.Random(4)
    v, f, var, hh = [], [], [], []

    def blade(x, y, h, w, lean_dir, lean):
        segs = 4
        base = len(v)
        c = rnd.random()
        side = Vector((math.cos(lean_dir + math.pi / 2), math.sin(lean_dir + math.pi / 2), 0))
        fwd = Vector((math.cos(lean_dir), math.sin(lean_dir), 0))
        for s in range(segs + 1):
            u = s / segs
            p = Vector((x, y, 0)) + fwd * (lean * u * u * h) + Vector((0, 0, h * u * (1 - 0.25 * lean * u)))
            ww = w * (1 - u) ** 0.8 + 0.002
            for k in (-1, 1):
                q = p + side * ww * k + fwd * (0.15 * ww * (1 - abs(k)))
                v.append(tuple(q)); var.append(c); hh.append(0.35 + 0.65 * u)
        for s in range(segs):
            a = base + 2 * s
            f.append((a, a + 1, a + 3, a + 2))

    for _ in range(34000):
        x = rnd.uniform(-10, 12)
        y = rnd.uniform(-3.0, 26)
        # keep a clear mossy path where the action happens
        if -3.2 < x < 4.6 and -0.9 < y < 0.9:
            if rnd.random() < 0.97:
                continue
        if y < -0.9 and rnd.random() < 0.6:
            continue  # sparse out-of-focus foreground
        dens_h = 0.35 + 0.9 * rnd.random() ** 1.5 + (0.6 if y > 3 else 0) + (0.5 if y > 12 else 0)
        blade(x, y, dens_h, rnd.uniform(0.012, 0.03), rnd.uniform(0, 2 * math.pi), rnd.uniform(0.1, 0.7))
    # short moss tufts on the path
    for _ in range(60000):
        x = rnd.uniform(-6, 7); y = rnd.uniform(-11.0, 0.9)
        blade(x, y, rnd.uniform(0.04, 0.16), rnd.uniform(0.008, 0.016), rnd.uniform(0, 6.28), 0.6)
    ob = mesh_obj("grass", v, f, grass_material(), smooth_shade=True)
    me = ob.data
    a1 = me.attributes.new("var", "FLOAT", "POINT"); a1.data.foreach_set("value", var)
    a2 = me.attributes.new("h", "FLOAT", "POINT"); a2.data.foreach_set("value", hh)


def build_trees():
    bark = mat("bark", (0.06, 0.04, 0.03), 0.8)
    leafs = [mat("foliage%d" % i, c, 0.95, sss=0.1) for i, c in
             enumerate([(0.035, 0.09, 0.02), (0.05, 0.12, 0.025), (0.07, 0.13, 0.03)])]
    for lm_ in leafs:
        N_, L_, b_ = nodes(lm_)
        b_.inputs["Specular IOR Level"].default_value = 0.15
        tc_ = N_.new("ShaderNodeTexCoord"); vo_ = N_.new("ShaderNodeTexVoronoi"); vo_.inputs["Scale"].default_value = 6
        L_.new(tc_.outputs["Object"], vo_.inputs["Vector"])
        bu_ = N_.new("ShaderNodeBump"); bu_.inputs["Strength"].default_value = 1.0
        L_.new(vo_.outputs["Distance"], bu_.inputs["Height"]); L_.new(bu_.outputs["Normal"], b_.inputs["Normal"])
    rnd = random.Random(9)
    for (x, y, s) in [(14, 75, 1.6), (-20, 90, 1.8), (34, 110, 2.2), (2, 130, 2.0), (-45, 120, 2.0)]:
        tr = tube("trunk", 4, 8, bark)
        tr.scale = (0.35 * s, 0.35 * s, 10 * s)
        tr.location = (x, y, 0.0)
        tex = bpy.data.textures.new("cl", "CLOUDS"); tex.noise_scale = 0.14; tex.noise_depth = 4
        for c in range(55):
            # points in an irregular crown, denser near the top
            u = rnd.random()
            a = rnd.uniform(0, 2 * math.pi)
            rr = 2.6 * s * math.sqrt(rnd.random()) * (1 - 0.35 * u)
            off = Vector((rr * math.cos(a), rr * 0.7 * math.sin(a), (u * 5.5 - 1.5) * s))
            bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=3, radius=rnd.uniform(0.8, 1.3) * s,
                                                  location=Vector((x, y, 6.5 * s + 4)) + off)
            fo = bpy.context.object
            fo.data.materials.append(rnd.choice(leafs))
            d = fo.modifiers.new("d", "DISPLACE")
            d.texture = tex; d.strength = 0.9 * s
            fo.data.shade_smooth()


def build_rocks():
    m = mat("pebble", (0.25, 0.23, 0.2), 0.7)
    rnd = random.Random(2)
    for i in range(14):
        bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=3, radius=1,
                                              location=(rnd.uniform(-3.5, 5), rnd.uniform(-0.8, 1.2), 0))
        o = bpy.context.object
        s = rnd.uniform(0.04, 0.12)
        o.scale = (s * rnd.uniform(1, 1.6), s, s * 0.6)
        o.data.materials.append(m)
        o.data.shade_smooth()


# ------------------------------------------------------------------ snail

SNAIL = {}


def snail_body_material():
    m = mat("snailbody", (0.55, 0.45, 0.32), rough=0.25, sss=0.6, coat=0.6)
    N, L, b = nodes(m)
    tc = N.new("ShaderNodeTexCoord")
    vor = N.new("ShaderNodeTexVoronoi"); vor.inputs["Scale"].default_value = 45
    noise = N.new("ShaderNodeTexNoise"); noise.inputs["Scale"].default_value = 6
    L.new(tc.outputs["Object"], vor.inputs["Vector"])
    L.new(tc.outputs["Object"], noise.inputs["Vector"])
    bump = N.new("ShaderNodeBump"); bump.inputs["Strength"].default_value = 0.35
    L.new(vor.outputs["Distance"], bump.inputs["Height"])
    L.new(bump.outputs["Normal"], b.inputs["Normal"])
    ramp = N.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].color = (0.13, 0.10, 0.07, 1)
    ramp.color_ramp.elements[1].color = (0.36, 0.29, 0.20, 1)
    L.new(noise.outputs["Fac"], ramp.inputs["Fac"])
    L.new(ramp.outputs["Color"], b.inputs["Base Color"])
    L.new(ramp.outputs["Color"], b.inputs["Subsurface Radius"])
    return m


def shell_material():
    m = mat("shell", (0.4, 0.25, 0.12), rough=0.3, coat=0.5)
    N, L, b = nodes(m)
    uv = N.new("ShaderNodeUVMap")
    sep = N.new("ShaderNodeSeparateXYZ")
    L.new(uv.outputs[0], sep.inputs[0])
    # spiral bands around the tube (v), growth lines along it (u)
    wave = N.new("ShaderNodeTexWave"); wave.wave_type = "BANDS"; wave.bands_direction = "Y"
    wave.inputs["Scale"].default_value = 3.0; wave.inputs["Distortion"].default_value = 2
    L.new(uv.outputs[0], wave.inputs["Vector"])
    ramp = N.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].color = (0.06, 0.03, 0.014, 1)
    ramp.color_ramp.elements[1].color = (0.24, 0.14, 0.055, 1)
    ramp.color_ramp.elements[0].position = 0.1
    ramp.color_ramp.elements[1].position = 0.9
    L.new(wave.outputs["Fac"], ramp.inputs["Fac"])
    noise = N.new("ShaderNodeTexNoise"); noise.inputs["Scale"].default_value = 8
    L.new(uv.outputs[0], noise.inputs["Vector"])
    mix = N.new("ShaderNodeMix"); mix.data_type = "RGBA"; mix.blend_type = "OVERLAY"
    mix.inputs["Factor"].default_value = 0.5
    L.new(ramp.outputs["Color"], mix.inputs["A"]); L.new(noise.outputs["Color"], mix.inputs["B"])
    L.new(mix.outputs["Result"], b.inputs["Base Color"])
    growth = N.new("ShaderNodeTexWave"); growth.bands_direction = "X"
    growth.inputs["Scale"].default_value = 110; growth.inputs["Distortion"].default_value = 4
    L.new(uv.outputs[0], growth.inputs["Vector"])
    bump = N.new("ShaderNodeBump"); bump.inputs["Strength"].default_value = 0.3
    L.new(growth.outputs["Fac"], bump.inputs["Height"])
    L.new(bump.outputs["Normal"], b.inputs["Normal"])
    return m


def build_shell():
    """Planispiral-ish shell with a low spire toward camera. Axis = -Y (toward camera)."""
    turns = 3.2
    g = 2.2  # growth per turn
    bgr = math.log(g) / (2 * math.pi)
    k = (g - 1) / (g + 1)  # tube radius / spiral radius so whorls touch
    th1 = turns * 2 * math.pi
    Rend = 0.72 / (1 + k)
    a = Rend / math.exp(bgr * th1)
    NU, NV = 260, 28
    v, uvs = [], []
    phi0 = -math.pi / 2 - th1 + 0.35  # aperture ends at bottom-front
    for i in range(NU):
        th = th1 * (i / (NU - 1)) ** 0.8 + 0.001
        R = a * math.exp(bgr * th)
        r = k * R * 1.02
        ang = th + phi0
        c = Vector((R * math.cos(ang), -0.32 * max(0.0, 1 - th / th1) ** 1.3, R * math.sin(ang)))
        radial = Vector((math.cos(ang), 0, math.sin(ang)))
        ax = Vector((0, 1, 0))
        for j in range(NV):
            b = 2 * math.pi * j / NV
            p = c + radial * (r * math.cos(b)) + ax * (r * 0.9 * math.sin(b))
            v.append(tuple(p))
            uvs.append((th / (2 * math.pi), j / NV))
    f = grid_faces(NU, NV, True)
    ob = mesh_obj("shell", v, f, shell_material())
    me = ob.data
    uvl = me.uv_layers.new(name="UVMap")
    for poly in me.polygons:
        for li in poly.loop_indices:
            vi = me.loops[li].vertex_index
            uvl.data[li].uv = uvs[vi]
    return ob


NU_B, NV_B = 56, 24


def body_verts(tail, head, hz):
    """tail/head in 3D X; hz = extra head lift."""
    v = []
    for i in range(NU_B):
        u = i / (NU_B - 1)
        x = lerp(tail - 0.14, head + 0.1, u)
        rz = 0.07 + 0.15 * u ** 1.1
        ry = 0.13 + 0.11 * u ** 0.7
        rise = (0.30 + hz) * smooth((u - 0.68) / 0.32)
        zc = rz + rise
        cap = 1.0
        if u > 0.9:
            cap = math.sqrt(max(0.0, 1 - ((u - 0.9) / 0.1) ** 2))
        if u < 0.07:
            cap = math.sqrt(max(0.0, 1 - ((0.07 - u) / 0.07) ** 2))
        cap = max(cap, 0.02)
        x += 0.06 * smooth((u - 0.9) / 0.1)
        for j in range(NV_B):
            b = 2 * math.pi * j / NV_B
            y = ry * cap * math.cos(b)
            z = zc + rz * cap * math.sin(b)
            # foot skirt: flatten and widen at the ground
            if z < 0.012:
                z = 0.004
                y *= 1.12
            v.append((x, y, z))
    return v


def build_snail():
    bm = snail_body_material()
    body = mesh_obj("snailbody", body_verts(0, 1.9, 0), grid_faces(NU_B, NV_B, True), bm, subsurf=1)
    shell = build_shell()
    eyem = mat("eye", (0.01, 0.01, 0.012), rough=0.08, coat=1.0)
    stalks, eyes = [], []
    for k in range(2):
        s = tube("stalk%d" % k, 8, 10, bm)
        stalks.append(s)
        bpy.ops.mesh.primitive_uv_sphere_add(radius=1, segments=24, ring_count=12)
        e = bpy.context.object; e.data.materials.append(eyem); e.data.shade_smooth()
        eyes.append(e)
    lower = []
    for k in range(2):
        s = tube("lower%d" % k, 6, 8, bm)
        lower.append(s)
    # slime trail
    sl = mat("slime", (0.5, 0.5, 0.5), rough=0.02, coat=1.0)
    nb = sl.node_tree.nodes["Principled BSDF"]
    nb.inputs["Transmission Weight"].default_value = 0.95
    nb.inputs["IOR"].default_value = 1.35
    bpy.ops.mesh.primitive_plane_add(size=1)
    trail = bpy.context.object; trail.data.materials.append(sl)
    SNAIL.update(body=body, shell=shell, stalks=stalks, eyes=eyes, lower=lower, trail=trail)


def place_tube(ob, a, b, r0, r1):
    d = Vector(b) - Vector(a)
    ob.location = a
    ob.rotation_euler = look_rot(d)
    ob.scale = (r0, r0, d.length)
    # taper by shrinking top ring via shape: approximate with scale (uniform); fine at this size


def update_snail(t):
    tail_px, head_px = M.crawl(t)
    lean = 10 * ease(t, T_MOUTH, T_MOUTH + 0.4) * (1 - ease(t, T_RECOIL, T_RECOIL + 0.2))
    recoil = 22 * ease(t, T_RECOIL, T_RECOIL + 0.15) * (1 - ease(t, 11.6, 12.4))
    tail = (tail_px - 360) / 100
    head = (head_px + lean - recoil - 360) / 100
    bob = 0.03 * math.sin(max(0, t - CRAWL_START) / CYCLE * 2 * math.pi) * (t < CRAWL_END)
    hz = bob - 0.08 * ease(t, T_RECOIL, T_RECOIL + 0.15) * (1 - ease(t, 11.6, 12.4))
    me = SNAIL["body"].data
    vs = body_verts(tail, head, hz)
    for i, co in enumerate(vs):
        me.vertices[i].co = co
    me.update()
    # head tip / top of head
    hx = head + 0.12
    hzc = 0.18 + 0.30 + hz
    # shell
    sx_px, sy_px, r = M.shell_geom(t)
    droop = 6 * ease(t, 11.2, 11.8) * (1 - ease(t, T_LAND - 0.2, T_LAND))
    squash = 0.0
    if t >= T_LAND:
        squash = 6 * math.exp(-(t - T_LAND) * 6) * math.cos((t - T_LAND) * 30)
    X, Z = P(sx_px, sy_px + droop + squash)
    sh = SNAIL["shell"]
    sh.location = (X, 0.02, Z)
    sh.rotation_euler = (0, math.radians(-4 + 3 * math.sin(t * 2.6)), 0)
    sh.scale = (1, 1, 1 - squash * 0.006)
    # eye stalks
    tx, ty = M.look_target(t)
    TX, TZ = P(tx, ty)
    shock = ease(t, T_RECOIL, T_RECOIL + 0.12) * (1 - ease(t, 11.0, 11.8))
    longing = ease(t, 2.5, 3.0) * (1 - ease(t, 4.0, 4.5))
    for k, side in enumerate((-1, 1)):
        base = Vector((hx - 0.06, side * 0.07, hzc + 0.08))
        to = Vector((TX, 0, TZ + 0.2)) - base
        to.normalize()
        up = Vector((0.15, side * 0.28, 1)).normalized()
        d = (up * 0.62 + to * 0.38).normalized()
        d = Euler((0, 0, 0.12 * math.sin(t * 2.2 + k)), "XYZ").to_matrix() @ d
        L = (0.55 * (1 - 0.8 * shock) + 0.12 * longing) * (1 + 0.04 * math.sin(t * 3 + k))
        tip = base + d * max(L, 0.06)
        place_tube(SNAIL["stalks"][k], base, tip, 0.034, 0.03)
        e = SNAIL["eyes"][k]
        e.location = tip
        er = 0.05 * (1 - 0.3 * shock)
        e.scale = (er, er, er)
        lb = Vector((hx + 0.02, side * 0.07, hzc - 0.02))
        lt = lb + Vector((0.16, side * 0.05, -0.08)) * (1 - 0.7 * shock)
        place_tube(SNAIL["lower"][k], lb, lt, 0.018, 0.012)
    # trail
    t0x = (TAIL_X0 - 360) / 100 - 0.2
    tr = SNAIL["trail"]
    ln = max(0.01, tail - t0x)
    tr.location = (t0x + ln / 2, 0, 0.003)
    tr.scale = (ln, 0.22, 1)


# ------------------------------------------------------------------ ladybug

BUG = {}
RX, RY, RZ = 0.58, 0.47, 0.5
BUG_OFF = -0.28  # 2D height -> base height offset


def elytra_material():
    m = mat("elytra", (0.6, 0.02, 0.02), rough=0.3, coat=0.25)
    N, L, b = nodes(m)
    tc = N.new("ShaderNodeTexCoord")
    vor = N.new("ShaderNodeTexVoronoi"); vor.inputs["Scale"].default_value = 11.0
    vor.inputs["Randomness"].default_value = 0.8
    L.new(tc.outputs["Object"], vor.inputs["Vector"])
    ramp = N.new("ShaderNodeValToRGB")
    ramp.color_ramp.interpolation = "CONSTANT"
    ramp.color_ramp.elements[0].color = (0.85, 0.62, 0.12, 1)  # seed / spot
    ramp.color_ramp.elements[1].color = (0.55, 0.004, 0.006, 1)
    ramp.color_ramp.elements[1].position = 0.11
    L.new(vor.outputs["Distance"], ramp.inputs["Fac"])
    L.new(ramp.outputs["Color"], b.inputs["Base Color"])
    inv = N.new("ShaderNodeMath"); inv.operation = "LESS_THAN"; inv.inputs[1].default_value = 0.11
    L.new(vor.outputs["Distance"], inv.inputs[0])
    bump = N.new("ShaderNodeBump"); bump.inputs["Strength"].default_value = 0.4; bump.invert = True
    L.new(inv.outputs[0], bump.inputs["Height"])
    L.new(bump.outputs["Normal"], b.inputs["Normal"])
    sss_n = b.inputs["Subsurface Weight"]; sss_n.default_value = 0.0
    b.inputs["Coat Roughness"].default_value = 0.12
    return m


def elytron_mesh(name, side, m):
    NA, NB = 40, 20
    v = []
    for i in range(NA):
        al = math.pi * i / (NA - 1)
        for j in range(NB):
            be = (math.pi / 2) * j / (NB - 1) * 1.08
            x = RX * math.cos(al)
            y = side * RY * math.sin(al) * math.sin(be)
            z = RZ * math.sin(al) ** 0.9 * math.cos(be)
            v.append((x, y, z))
    f = grid_faces(NA, NB)
    if side < 0:
        f = [tuple(reversed(q)) for q in f]
    # move origin to hinge (front-top-centre)
    hinge = Vector((RX * 0.62, 0, RZ * 0.62))
    v = [tuple(Vector(p) - hinge) for p in v]
    ob = mesh_obj(name, v, f, m)
    so = ob.modifiers.new("solid", "SOLIDIFY"); so.thickness = 0.02
    return ob, hinge


def build_bug():
    root = bpy.data.objects.new("bug", None)
    bpy.context.scene.collection.objects.link(root)
    em = elytra_material()
    els = []
    for side in (1, -1):
        e, hinge = elytron_mesh("ely%d" % side, side, em)
        e.parent = root
        e.location = hinge
        els.append(e)
    black = mat("black", (0.008, 0.008, 0.01), rough=0.2, coat=0.8)
    # belly
    bpy.ops.mesh.primitive_uv_sphere_add(radius=1, segments=32, ring_count=16)
    belly = bpy.context.object; belly.parent = root
    belly.scale = (RX * 0.92, RY * 0.85, 0.12); belly.location = (0, 0, 0.1)
    belly.data.materials.append(black); belly.data.shade_smooth()
    # head + pronotum (black with white patches)
    headm = mat("head", (0.01, 0.01, 0.01), rough=0.2, coat=0.8)
    N, L, b = nodes(headm)
    tc = N.new("ShaderNodeTexCoord"); sep = N.new("ShaderNodeSeparateXYZ")
    L.new(tc.outputs["Generated"], sep.inputs[0])
    ab = N.new("ShaderNodeMath"); ab.operation = "SUBTRACT"; ab.inputs[1].default_value = 0.5
    L.new(sep.outputs["Y"], ab.inputs[0])
    ab2 = N.new("ShaderNodeMath"); ab2.operation = "ABSOLUTE"; L.new(ab.outputs[0], ab2.inputs[0])
    ramp = N.new("ShaderNodeValToRGB"); ramp.color_ramp.interpolation = "CONSTANT"
    ramp.color_ramp.elements[0].color = (0.01, 0.01, 0.01, 1)
    ramp.color_ramp.elements[1].color = (0.8, 0.78, 0.7, 1)
    ramp.color_ramp.elements[1].position = 0.46
    L.new(ab2.outputs[0], ramp.inputs["Fac"]); L.new(ramp.outputs["Color"], b.inputs["Base Color"])
    head = bpy.data.objects.new("headpivot", None); bpy.context.scene.collection.objects.link(head)
    head.parent = root
    bpy.ops.mesh.primitive_uv_sphere_add(radius=1, segments=32, ring_count=16)
    pron = bpy.context.object; pron.parent = head; pron.scale = (0.16, 0.30, 0.17)
    pron.data.materials.append(headm); pron.data.shade_smooth()
    bpy.ops.mesh.primitive_uv_sphere_add(radius=1, segments=24, ring_count=12)
    hd = bpy.context.object; hd.parent = head; hd.location = (0.14, 0, -0.03); hd.scale = (0.11, 0.17, 0.1)
    hd.data.materials.append(black); hd.data.shade_smooth()
    eyem = mat("bugeye", (0.02, 0.02, 0.02), rough=0.05, coat=1)
    for sgn in (1, -1):
        bpy.ops.mesh.primitive_uv_sphere_add(radius=0.045, segments=16, ring_count=8,
                                             location=(0.2, sgn * 0.1, 0.0))
        e = bpy.context.object; e.parent = head; e.data.materials.append(eyem); e.data.shade_smooth()
        bpy.ops.mesh.primitive_uv_sphere_add(radius=0.022, segments=12, ring_count=6,
                                             location=(0.18, sgn * 0.1, 0.06))
        p = bpy.context.object; p.parent = head; p.data.materials.append(headm)
        an = tube("ant", 4, 6, black); an.parent = head
        a = Vector((0.2, sgn * 0.06, 0.05)); bb = Vector((0.36, sgn * 0.17, 0.2))
        place_tube(an, a, bb, 0.008, 0.008)
    # legs
    legs = []
    for i, lx in enumerate((-0.25, 0.0, 0.25)):
        for sgn in (1, -1):
            l1 = tube("leg", 3, 6, black); l1.parent = root
            l2 = tube("leg", 3, 6, black); l2.parent = root
            legs.append((l1, l2, lx, sgn))
    # wings: fan of translucent copies for motion blur
    wm = mat("wing", (0.85, 0.85, 0.8), rough=0.15)
    nb = wm.node_tree.nodes["Principled BSDF"]
    nb.inputs["Alpha"].default_value = 0.09
    nb.inputs["Thin Film Thickness"].default_value = 450
    nb.inputs["Base Color"].default_value = (0.18, 0.14, 0.10, 1)
    nb.inputs["Alpha"].default_value = 1.0
    wn = wm.node_tree
    tr_ = wn.nodes.new("ShaderNodeBsdfTransparent")
    mx_ = wn.nodes.new("ShaderNodeMixShader"); mx_.inputs[0].default_value = 0.035
    wn.links.new(tr_.outputs[0], mx_.inputs[1]); wn.links.new(nb.outputs[0], mx_.inputs[2])
    wn.links.new(mx_.outputs[0], wn.nodes["Material Output"].inputs["Surface"])
    v = []; f = []
    for i in range(24):
        a = 2 * math.pi * i / 24
        v.append((0.5 * 0.55 * (math.cos(a) + 1), 0.16 * math.sin(a), 0))
    v.append((0.275, 0, 0)); c = len(v) - 1
    for i in range(24):
        f.append((i, (i + 1) % 24, c))
    wings = []
    for sgn in (1, -1):
        for k in range(4):
            me = bpy.data.meshes.new("wing")
            me.from_pydata(v, [], f)
            w = bpy.data.objects.new("wing", me); bpy.context.scene.collection.objects.link(w)
            me.materials.append(wm); w.parent = root
            wings.append((w, sgn, k))
    # leaf calyx
    lm = mat("leaf", (0.06, 0.2, 0.03), rough=0.45, sss=0.3)
    lv, lf = [], []
    for k in range(6):
        a0 = 2 * math.pi * k / 6
        base = len(lv)
        for s in range(6):
            u = s / 5
            r = 0.34 * u
            w = 0.07 * math.sin(math.pi * min(u * 1.1, 1)) + 0.005
            droop = -0.18 * u * u
            for sd in (-1, 1):
                aa = a0 + sd * w / max(r, 0.05)
                lv.append((r * math.cos(aa), r * math.sin(aa), droop + 0.02 * (1 - u)))
        for s in range(5):
            q = base + 2 * s
            lf.append((q, q + 1, q + 3, q + 2))
    leaf = mesh_obj("leaf", lv, lf, lm)
    so = leaf.modifiers.new("solid", "SOLIDIFY"); so.thickness = 0.008
    stem = tube("stem", 4, 8, lm); stem.parent = leaf
    place_tube(stem, Vector((0, 0, 0)), Vector((-0.03, 0.0, 0.16)), 0.018, 0.018)
    BUG.update(root=root, els=els, head=head, legs=legs, wings=wings, leaf=leaf)


def bug_world(t):
    x, y = M.bug_pos(t)
    X, Z = P(x, y)
    Z += BUG_OFF
    depth = 0.0
    if T_LIFT < t < T_LAND:
        u = (t - T_LIFT) / (T_LAND - T_LIFT)
        depth = -0.9 * math.sin(math.pi * u)
    return Vector((X, depth, Z))


def update_bug(t):
    R = BUG["root"]
    pos = bug_world(t)
    twitch = 0.04 * math.sin((t - T_TWITCH) * 50) * math.exp(-(t - T_TWITCH) * 8) if t > T_TWITCH else 0.0
    R.location = pos + Vector((twitch, 0, 0))
    flying = T_LIFT <= t < T_LAND
    yaw = 0.0
    pitch = 0.0
    if flying:
        a, b = bug_world(t - 0.05), bug_world(t + 0.05)
        d = b - a
        yaw = math.atan2(d.y, d.x)
        pitch = -0.4 * math.atan2(d.z, math.hypot(d.x, d.y))
    elif t >= T_LAND:
        yaw = 0.0
    # smooth into and out of flight
    w_in = ease(t, T_LIFT, T_LIFT + 0.25) * (1 - ease(t, T_LAND - 0.25, T_LAND))
    yaw *= w_in; pitch *= w_in
    # bank a little in turns
    R.rotation_euler = Euler((0.25 * math.sin(yaw) * w_in, pitch + math.radians(4) * (t >= T_LAND), yaw), "XYZ")
    op = ease(t, T_OPEN, T_OPEN + 0.3) * (1 - ease(t, T_LAND + 0.1, T_LAND + 0.5))
    for e, side in zip(BUG["els"], (1, -1)):
        e.rotation_euler = Euler((-side * math.radians(65) * op, math.radians(-38) * op, side * math.radians(-12) * op), "XYZ")
    hv = ease(t, T_OPEN + 0.05, T_OPEN + 0.3)
    BUG["head"].location = (lerp(RX - 0.32, RX + 0.05, hv), 0, lerp(0.22, 0.24, hv))
    BUG["head"].scale = [lerp(0.6, 1, hv)] * 3
    # legs: hidden under body at rest, dangling in flight, gripping after landing
    dang = 0.08 * w_in
    for (l1, l2, lx, sgn) in BUG["legs"]:
        a = Vector((lx, sgn * 0.2, 0.12))
        k = Vector((lx + 0.05, sgn * 0.42, 0.06 + dang * 0.3))
        f = Vector((lx + 0.02 - dang * 0.5, sgn * 0.48, -0.06 - dang))
        place_tube(l1, a, k, 0.014, 0.014)
        place_tube(l2, k, f, 0.011, 0.011)
    # wings
    wa = ease(t, T_BUZZ, T_BUZZ + 0.2) * (1 - ease(t, T_LAND, T_LAND + 0.25))
    for (w, sgn, k) in BUG["wings"]:
        w.hide_render = wa < 0.02
        ang = math.radians(5 + 42 * k) * wa
        w.location = (RX * 0.25, sgn * 0.12, RZ * 0.7)
        w.rotation_euler = Euler((-sgn * ang, math.radians(-160), sgn * math.radians(25)), "XYZ")
        w.scale = (2.0 * wa, 2.0 * wa, 1)
    # leaf: on top-front, slides off and tumbles to the ground
    L = BUG["leaf"]
    rest = Vector((BERRY_X / 100 - 3.6 + RX * 0.45, 0, 0.06 + RZ * 0.95))
    lt = ease(t, T_OPEN, T_OPEN + 1.0)
    p = rest + Vector((0.7 * lt + twitch * (1 - lt), -0.35 * lt, -(rest.z - 0.05) * lt ** 1.6))
    L.location = p
    L.rotation_euler = Euler((0.6 * lt, math.radians(-12) + 2.4 * lt, 1.5 * lt), "XYZ")


# ------------------------------------------------------------------ fireflies, camera, lights

FF = []


def build_fireflies():
    m = mat("ff", (0.1, 0.1, 0.0), emit=(1.0, 0.85, 0.3), emit_str=0)
    rnd = random.Random(5)
    for i in range(14):
        bpy.ops.mesh.primitive_uv_sphere_add(radius=0.025, segments=8, ring_count=4)
        o = bpy.context.object
        mm = m.copy(); o.data.materials.append(mm)
        FF.append((o, mm, rnd.uniform(-2.5, 4.5), rnd.uniform(-1.5, 4), rnd.uniform(0.3, 2.5), i))


def update_fireflies(t):
    a = ease(t, 12.6, 14.0)
    for o, mm, x, y, z, i in FF:
        o.hide_render = a <= 0.01
        o.location = (x + 0.3 * math.sin(t * 0.7 + i), y, z + 0.2 * math.cos(t * 0.9 + i * 2))
        b = a * (0.5 + 0.5 * math.sin(t * 4 + i * 1.7))
        mm.node_tree.nodes["Principled BSDF"].inputs["Emission Strength"].default_value = 60 * b


LENS = 70.0


def build_camera(sc):
    cd = bpy.data.cameras.new("cam")
    cd.lens = LENS
    cd.sensor_fit = "VERTICAL"
    cd.sensor_height = 36
    cd.dof.use_dof = True
    cd.dof.aperture_fstop = 0.22
    cam = bpy.data.objects.new("cam", cd)
    sc.collection.objects.link(cam)
    sc.camera = cam
    return cam


def update_camera(cam, t):
    cx, cy, z = M.camera(t)
    vw, vh = W / z, H / z
    cx = clamp(cx, vw / 2, W - vw / 2); cy = clamp(cy, vh / 2, H - vh / 2)
    X, Z = P(cx, cy)
    view_h = (H / z) / 100.0
    D = view_h * LENS / 36.0
    tilt = math.radians(3.5)
    target = Vector((X, 0, Z))
    loc = target + Vector((0, -D * math.cos(tilt), D * math.sin(tilt)))
    cam.location = loc
    cam.rotation_euler = look_rot(loc - target)
    cam.rotation_euler = (target - loc).to_track_quat("-Z", "Y").to_euler()
    # focus: the snail's head until the twist, then the ladybug
    tail, head = M.crawl(t)
    snail_head = Vector(((head - 360) / 100, 0, 0.5))
    bugp = bug_world(t) + Vector((0, 0, 0.3))
    w = ease(t, T_TWITCH - 0.2, T_TWITCH + 0.3) * (1 - ease(t, T_LAND + 0.2, T_LAND + 0.8))
    focus = snail_head.lerp(bugp, w)
    if t > T_LAND:
        focus = focus.lerp(Vector(((M.shell_geom(t)[0] - 360) / 100 + 0.4, 0, 1.0)), ease(t, T_LAND + 0.2, T_LAND + 0.8))
    cam.data.dof.focus_distance = (focus - loc).length


def build_lights(sc):
    sd = bpy.data.lights.new("sun", "SUN")
    sd.angle = math.radians(1.5)
    sun = bpy.data.objects.new("sun", sd)
    sc.collection.objects.link(sun)
    # soft front fill so faces aren't lost in silhouette
    fd = bpy.data.lights.new("fill", "AREA"); fd.size = 8; fd.energy = 400
    fill = bpy.data.objects.new("fill", fd); sc.collection.objects.link(fill)
    return sun, fill


def update_lights(t, sky, bg, sun, fill, cam):
    e = sun_elev(t)
    sky.sun_elevation = e
    sky.sun_rotation = SUN_ROT
    # direction from scene toward sun (Blender sky: rotation measured from +Y? compute both ways consistently)
    d = Vector((math.sin(SUN_ROT) * math.cos(e), math.cos(SUN_ROT) * math.cos(e), math.sin(e)))
    sun.rotation_euler = d.to_track_quat("Z", "Y").to_euler()
    u = smooth(t / 14.0)
    sun.data.energy = lerp(3.2, 1.6, u)
    sun.data.color = (1.0, lerp(0.92, 0.55, u), lerp(0.82, 0.3, u))
    bg.inputs[1].default_value = lerp(0.30, 0.55, u)
    fill.location = cam.location + Vector((1.5, 3, 1.5))
    fill.rotation_euler = (Vector((0, 0, 0.6)) - fill.location).to_track_quat("-Z", "Y").to_euler()
    fill.data.energy = lerp(300, 180, u)
    fill.data.color = (lerp(0.85, 0.75, u), lerp(0.9, 0.75, u), 1.0)


# ------------------------------------------------------------------ main

def main():
    out = sys.argv[1]
    args = sys.argv[2:]
    frames = list(range(int(DUR * FPS)))
    samples, pct = 48, 100
    if "--frames" in args:
        frames = [int(x) for x in args[args.index("--frames") + 1].split(",")]
    if "--samples" in args:
        samples = int(args[args.index("--samples") + 1])
    if "--scale" in args:
        pct = int(args[args.index("--scale") + 1])
    os.makedirs(out, exist_ok=True)
    sc = reset()
    sc.cycles.samples = samples
    sc.cycles.adaptive_threshold = 0.05
    sc.render.resolution_percentage = pct
    sky, bg = build_world(sc)
    build_ground(); build_grass(); build_trees(); build_rocks()
    build_snail(); build_bug(); build_fireflies()
    cam = build_camera(sc)
    sun, fill = build_lights(sc)
    for n in frames:
        path = f"{out}/f{n:04d}.png"
        if os.path.exists(path) and "--force" not in args:
            continue
        t = n / FPS
        update_snail(t); update_bug(t); update_fireflies(t)
        update_camera(cam, t); update_lights(t, sky, bg, sun, fill, cam)
        sc.render.filepath = path
        bpy.ops.render.render(write_still=True)
        print("frame", n, flush=True)


if __name__ == "__main__":
    main()
