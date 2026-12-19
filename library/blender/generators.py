"""Generadores reutilizables de componentes, ejecutados dentro de Blender."""
import math
import json
import random
import re
import bpy
from mathutils import Vector, Matrix, Quaternion
from mathutils.bvhtree import BVHTree
from geometry import box, rounded_box, cylinder, cone, sphere, torus, extruded_polygon, material
from assembly import anchor, parent_keep_world
from materials import hex_to_linear_rgba


def terrain_grid(name, width=32.0, depth=32.0, segments_x=64, segments_y=64,
                height=4.0, frequency=2.5, octaves=4, persistence=0.5,
                lacunarity=2.0, seed=0, material=None, location=(0, 0, 0)):
    """Genera una superficie de terreno conectada mediante ruido fractal 2D.

    `segments_x/y` son divisiones por eje; la cuadrícula contiene
    `(segments_x + 1) * (segments_y + 1)` vértices. `height` limita la
    amplitud vertical alrededor de Z=0. Semilla y parámetros producen la misma
    malla con la misma versión de Python. Devuelve (objeto terreno, [objeto]).
    """
    if not isinstance(name, str) or not name:
        raise ValueError('name debe ser texto no vacío')
    if any(isinstance(v, bool) or not isinstance(v, (int, float)) or
           not math.isfinite(v) or v <= 0 for v in (width, depth, height, frequency)):
        raise ValueError('width, depth, height y frequency deben ser positivos y finitos')
    for value, low, high, label in ((segments_x, 1, 256, 'segments_x'),
                                    (segments_y, 1, 256, 'segments_y'),
                                    (octaves, 1, 8, 'octaves')):
        if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= high:
            raise ValueError('{} debe ser un entero entre {} y {}'.format(label, low, high))
    for value, low, high, label in ((persistence, 0.0, 1.0, 'persistence'),
                                    (lacunarity, 1.0, 4.0, 'lacunarity')):
        if (isinstance(value, bool) or not isinstance(value, (int, float)) or
                not math.isfinite(value) or not low <= value <= high):
            raise ValueError('{} debe estar entre {} y {}'.format(label, low, high))
    if isinstance(seed, bool) or not isinstance(seed, int) or not -(1 << 63) <= seed < (1 << 63):
        raise ValueError('seed debe ser un entero firmado de 64 bits')
    if (not isinstance(location, (tuple, list)) or len(location) != 3 or
            any(isinstance(v, bool) or not isinstance(v, (int, float)) or
                not math.isfinite(v) for v in location)):
        raise ValueError('location debe contener tres números finitos')
    if material is not None and not isinstance(material, bpy.types.Material):
        raise ValueError('material debe ser bpy.types.Material')
    if bpy.data.objects.get(name) is not None or bpy.data.meshes.get(name) is not None:
        raise ValueError('Ya existe un objeto o malla con ese nombre')

    rng = random.Random(seed)
    permutation = list(range(256))
    rng.shuffle(permutation)
    permutation += permutation

    def smooth(t):
        return t * t * t * (t * (t * 6.0 - 15.0) + 10.0)

    def lattice(ix, iy):
        return permutation[(permutation[ix & 255] + iy) & 255] / 127.5 - 1.0

    def value_noise(x, y):
        x0, y0 = math.floor(x), math.floor(y)
        tx, ty = smooth(x - x0), smooth(y - y0)
        a = lattice(x0, y0) * (1.0 - tx) + lattice(x0 + 1, y0) * tx
        b = lattice(x0, y0 + 1) * (1.0 - tx) + lattice(x0 + 1, y0 + 1) * tx
        return a * (1.0 - ty) + b * ty

    vertices = []
    for iy in range(segments_y + 1):
        y = iy / segments_y - 0.5
        for ix in range(segments_x + 1):
            x = ix / segments_x - 0.5
            amplitude, octave_frequency, total, weight = 1.0, frequency, 0.0, 0.0
            for _ in range(octaves):
                total += value_noise(x * octave_frequency, y * octave_frequency) * amplitude
                weight += amplitude
                amplitude *= persistence
                octave_frequency *= lacunarity
            vertices.append((x * width, y * depth, height * total / weight))
    faces = []
    row = segments_x + 1
    for iy in range(segments_y):
        for ix in range(segments_x):
            a = iy * row + ix
            faces.append((a, a + 1, a + row + 1, a + row))

    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(vertices, [], faces)
    mesh.update()
    terrain = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(terrain)
    terrain.location = location
    if material is not None:
        mesh.materials.append(material)
    terrain['seed'] = seed
    terrain['segments_x'] = segments_x
    terrain['segments_y'] = segments_y
    terrain['height_amplitude'] = height
    terrain['frequency'] = frequency
    terrain['octaves'] = octaves
    terrain['persistence'] = persistence
    terrain['lacunarity'] = lacunarity
    return terrain, [terrain]


def tree(name, height=4.0, trunk_radius=0.18, canopy_radius=1.2,
         branch_radius=0.07, branch_levels=3, branches_per_level=5,
         leaf_clusters=18, seed=0, trunk_material=None,
         foliage_material=None, location=(0, 0, 0),
         foliage_shape='broadleaf', canopy_tiers=4):
    """Genera un árbol estilizado frondoso o una conífera por capas.

    Las ramas siguen un patrón radial con variación determinista de `seed`;
    `random` local evita alterar el estado aleatorio de la fuente que lo llama.
    `foliage_shape='broadleaf'` crea racimos esféricos; `conifer` crea conos
    bajos superpuestos desde la copa inferior hacia la punta. Devuelve (raíz
    Empty, mallas separadas). Igual semilla/entorno reproduce la geometría.
    """
    if not isinstance(name, str) or not name:
        raise ValueError('name debe ser texto no vacío')
    dimensions = (height, trunk_radius, canopy_radius, branch_radius)
    if any(isinstance(v, bool) or not isinstance(v, (int, float)) or
           not math.isfinite(v) or v <= 0 for v in dimensions):
        raise ValueError('height y radios deben ser positivos y finitos')
    if height <= canopy_radius or trunk_radius >= min(height, canopy_radius):
        raise ValueError('las proporciones deben dejar tronco y copa distinguibles')
    if branch_radius >= trunk_radius:
        raise ValueError('branch_radius debe ser menor que trunk_radius')
    if foliage_shape not in ('broadleaf', 'conifer'):
        raise ValueError("foliage_shape debe ser 'broadleaf' o 'conifer'")
    if (isinstance(canopy_tiers, bool) or not isinstance(canopy_tiers, int) or
            not 2 <= canopy_tiers <= 8):
        raise ValueError('canopy_tiers debe ser un entero entre 2 y 8')
    counts = ((branch_levels, 1, 5, 'branch_levels'),
              (branches_per_level, 3, 12, 'branches_per_level'),
              (leaf_clusters, 4, 64, 'leaf_clusters'))
    for value, low, high, label in counts:
        if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= high:
            raise ValueError('{} debe ser un entero entre {} y {}'.format(label, low, high))
    if isinstance(seed, bool) or not isinstance(seed, int):
        raise ValueError('seed debe ser un entero')
    if not -(1 << 63) <= seed < (1 << 63):
        raise ValueError('seed debe caber en un entero firmado de 64 bits')
    if (not isinstance(location, (tuple, list)) or len(location) != 3 or
            any(isinstance(v, bool) or not isinstance(v, (int, float)) or
                not math.isfinite(v) for v in location)):
        raise ValueError('location debe contener tres números finitos')
    materials = (trunk_material, foliage_material)
    if any(item is not None and not isinstance(item, bpy.types.Material) for item in materials):
        raise ValueError('los materiales deben ser bpy.types.Material')

    branch_count = branch_levels * branches_per_level
    names = [name, name + '_trunk']
    names += ['{}_branch_{:03d}'.format(name, index) for index in range(branch_count)]
    if foliage_shape == 'broadleaf':
        names += ['{}_canopy_{:03d}'.format(name, index) for index in range(leaf_clusters)]
    else:
        names += ['{}_canopy_tier_{:02d}'.format(name, index) for index in range(canopy_tiers)]
    if any(bpy.data.objects.get(item) is not None for item in names):
        raise ValueError('Ya existe un objeto con nombre del árbol')

    rng = random.Random(seed)
    root = bpy.data.objects.new(name, None)
    bpy.context.collection.objects.link(root)
    parts = []

    def attach(obj, material):
        obj.parent = root
        if material is not None:
            obj.data.materials.append(material)
        parts.append(obj)
        return obj

    trunk = cone(name + '_trunk', radius=trunk_radius, radius_top=branch_radius * 1.6,
                 depth=height, vertices=10, location=(0, 0, height / 2))
    attach(trunk, trunk_material)

    branch_index = 0
    for level in range(branch_levels):
        z = height * (0.42 + 0.38 * (level + 1) / (branch_levels + 1))
        phase = rng.uniform(0, 2 * math.pi)
        for branch in range(branches_per_level):
            angle = phase + 2 * math.pi * branch / branches_per_level
            elevation = rng.uniform(0.28, 0.58)
            direction = Vector((math.cos(angle), math.sin(angle), elevation)).normalized()
            length = canopy_radius * rng.uniform(0.52, 0.82)
            start = Vector((0, 0, z))
            end = start + direction * length
            radius = branch_radius * (1 - 0.24 * level / max(branch_levels, 1))
            limb = cone('{}_branch_{:03d}'.format(name, branch_index),
                        radius=radius, radius_top=radius * 0.58, depth=length,
                        vertices=8, location=(start + end) / 2)
            limb.rotation_euler = direction.to_track_quat('Z', 'Y').to_euler()
            branch_material = (foliage_material if foliage_shape == 'conifer' and
                               foliage_material is not None else trunk_material)
            attach(limb, branch_material)
            branch_index += 1

    if foliage_shape == 'broadleaf':
        cluster_radius = canopy_radius * 0.31
        for index in range(leaf_clusters):
            if index == 0:
                position = Vector((0, 0, height + canopy_radius * 0.22))
            else:
                angle = 2 * math.pi * index / (leaf_clusters - 1) + rng.uniform(-0.18, 0.18)
                radial = canopy_radius * rng.uniform(0.24, 0.72)
                z = height * rng.uniform(0.72, 0.92) + canopy_radius * rng.uniform(0.0, 0.24)
                position = Vector((radial * math.cos(angle), radial * math.sin(angle), z))
            radius = cluster_radius * rng.uniform(0.82, 1.16)
            foliage = sphere('{}_canopy_{:03d}'.format(name, index), radius=radius,
                             segments=10, rings=6, location=position)
            attach(foliage, foliage_material)
    else:
        crown_bottom = height * 0.54
        crown_height = height * 0.46 + canopy_radius * 0.3
        tier_step = crown_height / canopy_tiers
        tier_height = tier_step * 1.35
        for index in range(canopy_tiers):
            taper = index / max(canopy_tiers - 1, 1)
            radius = canopy_radius * (1.0 - 0.78 * taper)
            bottom = crown_bottom + index * tier_step
            foliage = cone('{}_canopy_tier_{:02d}'.format(name, index),
                           radius=radius, radius_top=radius * 0.18,
                           depth=tier_height, vertices=10,
                           location=(0, 0, bottom + tier_height / 2))
            attach(foliage, foliage_material)

    root.location = location
    root['seed'] = seed
    root['branch_levels'] = branch_levels
    root['branches_per_level'] = branches_per_level
    root['leaf_clusters'] = leaf_clusters
    root['foliage_shape'] = foliage_shape
    root['canopy_tiers'] = canopy_tiers if foliage_shape == 'conifer' else 0
    bpy.context.view_layer.update()
    return root, parts


def shrub(name, width=1.6, depth=1.3, height=0.95, clusters=13,
          seed=0, foliage_material=None, palette=None, location=(0, 0, 0)):
    """Genera un arbusto compacto de racimos low-poly independientes.

    La copa se distribuye de forma determinista dentro de una envolvente
    elíptica y se ancla al suelo local Z=0. Si no se entrega un material,
    toma un verde de `palette` o usa un verde natural; la variación tonal es
    derivada de ese color. Devuelve (raíz Empty, racimos). No simula botánica.
    """
    if not isinstance(name, str) or not name:
        raise ValueError('name debe ser texto no vacío')
    if any(isinstance(value, bool) or not isinstance(value, (int, float)) or
           not math.isfinite(value) or value <= 0
           for value in (width, depth, height)):
        raise ValueError('width, depth y height deben ser positivos y finitos')
    if isinstance(clusters, bool) or not isinstance(clusters, int) or not 4 <= clusters <= 64:
        raise ValueError('clusters debe ser un entero entre 4 y 64')
    if isinstance(seed, bool) or not isinstance(seed, int) or not -(1 << 63) <= seed < (1 << 63):
        raise ValueError('seed debe ser un entero signed de 64 bits')
    if (not isinstance(location, (tuple, list)) or len(location) != 3 or
            any(isinstance(value, bool) or not isinstance(value, (int, float)) or
                not math.isfinite(value) for value in location)):
        raise ValueError('location debe contener tres números finitos')
    if foliage_material is not None and not isinstance(foliage_material, bpy.types.Material):
        raise ValueError('foliage_material debe ser bpy.types.Material')
    if palette is not None and not isinstance(palette, dict):
        raise ValueError('palette debe ser un objeto de colores')
    names = [name, name + '_foliage_core'] + [
        '{}_foliage_{:02d}'.format(name, index) for index in range(clusters)]
    if any(bpy.data.objects.get(item) is not None for item in names):
        raise ValueError('Ya existe un objeto con nombre del arbusto')

    if foliage_material is None:
        color_hex = '#438C45'
        if palette:
            candidates = sorted(palette, key=lambda key: (
                0 if any(word in key.lower() for word in ('foliage', 'leaf', 'leaves', 'green', 'jade')) else 1,
                key))
            if candidates:
                color_hex = palette[candidates[0]]
        base = hex_to_linear_rgba(color_hex)
        material_names = ['{}_foliage_material_{:02d}'.format(name, index)
                          for index in range(3)]
        if any(bpy.data.materials.get(item) is not None for item in material_names):
            raise ValueError('Ya existen materiales con nombre del arbusto')
        foliage_materials = []
        for index, factor in enumerate((0.78, 1.0, 1.18)):
            color = tuple(min(1.0, channel * factor) for channel in base[:3]) + (1.0,)
            foliage_materials.append(material('{}_foliage_material_{:02d}'.format(name, index), color))
    else:
        foliage_materials = [foliage_material]

    rng = random.Random(seed)
    root = bpy.data.objects.new(name, None)
    bpy.context.collection.objects.link(root)
    parts = []
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2, radius=1.0,
                                         location=(0, 0, height * 0.36))
    core = bpy.context.object
    core.name = name + '_foliage_core'
    core.scale = (width * 0.34, depth * 0.34, height * 0.32)
    core.parent = root
    core.data.materials.append(foliage_materials[1 if len(foliage_materials) > 1 else 0])
    parts.append(core)
    cluster_radius = min(width, depth, height) * 0.25
    for index in range(clusters):
        angle = 2.0 * math.pi * index / clusters + rng.uniform(-0.24, 0.24)
        radial = rng.uniform(0.1, 0.31)
        x = math.cos(angle) * width * radial
        y = math.sin(angle) * depth * radial
        z = height * rng.uniform(0.08, 0.63)
        radius = cluster_radius * rng.uniform(0.72, 1.12)
        foliage = sphere('{}_foliage_{:02d}'.format(name, index), radius=radius,
                         segments=10, rings=6, location=(x, y, z))
        foliage.scale = (rng.uniform(0.85, 1.22), rng.uniform(0.85, 1.22),
                         rng.uniform(0.72, 1.05))
        foliage.parent = root
        foliage.data.materials.append(foliage_materials[index % len(foliage_materials)])
        foliage['seed'] = seed
        parts.append(foliage)
    root.location = location
    root['seed'] = seed
    root['clusters'] = clusters
    root['dimensions'] = (width, depth, height)
    bpy.context.view_layer.update()
    return root, parts


def quadruped(name, species='dog', length=2.2, width=0.9, height=1.4,
              seed=0, fur_color=None, muzzle_color=None,
              dark_color=None, palette=None, location=(0, 0, 0)):
    """Build an editable low-poly quadruped creature from semantic parts.

    Local forward is -Y and paws rest near Z=0. `species` selects dog, cat,
    or fox proportions/features; the seed adds small repeatable silhouette
    variation without changing Python's global random state. Body, head,
    muzzle, ears, legs, paws and tail are separate meshes under a root Empty.
    This is an art blockout, not a skinned or animated production rig.
    """
    if not isinstance(name, str) or not name:
        raise ValueError('name debe ser texto no vacío')
    if species not in ('dog', 'cat', 'fox'):
        raise ValueError("species debe ser 'dog', 'cat' o 'fox'")
    if any(isinstance(value, bool) or not isinstance(value, (int, float)) or
           not math.isfinite(value) or value <= 0
           for value in (length, width, height)):
        raise ValueError('length, width y height deben ser positivos y finitos')
    if length < width * 1.25 or height >= length:
        raise ValueError('las proporciones deben dejar un cuerpo cuadrúpedo distinguible')
    if isinstance(seed, bool) or not isinstance(seed, int) or not -(1 << 63) <= seed < (1 << 63):
        raise ValueError('seed debe ser un entero signed de 64 bits')
    if palette is not None and not isinstance(palette, dict):
        raise ValueError('palette debe ser un objeto de colores')
    if (not isinstance(location, (tuple, list)) or len(location) != 3 or
            any(isinstance(value, bool) or not isinstance(value, (int, float)) or
                not math.isfinite(value) for value in location)):
        raise ValueError('location debe contener tres números finitos')

    def palette_choice(explicit, words, fallback):
        if explicit is not None:
            return explicit
        if palette:
            matches = sorted(key for key in palette
                             if any(word in key.lower() for word in words))
            if matches:
                return palette[matches[0]]
        return fallback

    colors = [palette_choice(fur_color, ('fur', 'coat', 'body'), '#B77B45'),
              palette_choice(muzzle_color, ('muzzle', 'cream', 'light'), '#E5C49B'),
              palette_choice(dark_color, ('dark', 'nose', 'charcoal'), '#332820')]
    rgba = [hex_to_linear_rgba(color) for color in colors]
    object_names = [name, name + '_body', name + '_neck', name + '_head',
                    name + '_muzzle', name + '_nose', name + '_eye_left',
                    name + '_eye_right', name + '_ear_left', name + '_ear_right',
                    name + '_tail_base', name + '_tail_mid', name + '_tail_tip']
    object_names += ['{}_{}_leg'.format(name, side)
                     for side in ('front_left', 'front_right', 'rear_left', 'rear_right')]
    object_names += ['{}_{}_paw'.format(name, side)
                     for side in ('front_left', 'front_right', 'rear_left', 'rear_right')]
    if any(bpy.data.objects.get(item) is not None for item in object_names):
        raise ValueError('Ya existe un objeto con nombre del cuadrúpedo')
    material_names = [name + suffix for suffix in ('_fur', '_muzzle', '_dark')]
    if any(bpy.data.materials.get(item) is not None for item in material_names):
        raise ValueError('Ya existen materiales con nombre del cuadrúpedo')

    rng = random.Random(seed)
    fur = material(material_names[0], rgba[0], roughness=0.82)
    muzzle_mat = material(material_names[1], rgba[1], roughness=0.82)
    dark = material(material_names[2], rgba[2], roughness=0.48)
    root = bpy.data.objects.new(name, None)
    bpy.context.collection.objects.link(root)
    parts = []

    def attach(obj, component, side=None, mat=fur):
        obj.parent = root
        obj.data.materials.append(mat)
        obj['component'] = component
        if side:
            obj['side'] = side
        obj['species'] = species
        parts.append(obj)
        return obj

    front_y = -length * 0.22
    rear_y = length * 0.22
    body_z = height * 0.57
    torso_variation = rng.uniform(0.97, 1.03)
    body = sphere(name + '_body', radius=1, segments=16, rings=10,
                  location=(0, 0, body_z))
    body.scale = (width * 0.42, length * 0.30 * torso_variation, height * 0.22)
    attach(body, 'body')

    neck = sphere(name + '_neck', radius=1, segments=12, rings=8,
                  location=(0, -length * 0.23, height * 0.68))
    neck.scale = (width * 0.25, length * 0.12, height * 0.19)
    neck.rotation_euler.x = math.radians(-13)
    attach(neck, 'neck')

    head_width = width * (0.34 if species == 'cat' else 0.30 if species == 'fox' else 0.32)
    head = sphere(name + '_head', radius=1, segments=14, rings=10,
                  location=(0, -length * 0.34, height * 0.77))
    head.scale = (head_width, length * 0.145, height * 0.205)
    attach(head, 'head')

    snout_factor = 0.13 if species == 'cat' else 0.18 if species == 'fox' else 0.15
    muzzle = sphere(name + '_muzzle', radius=1, segments=12, rings=8,
                    location=(0, -length * (0.44 if species == 'cat' else 0.46), height * 0.70))
    muzzle.scale = (width * snout_factor, length * 0.105, height * 0.085)
    attach(muzzle, 'muzzle', mat=muzzle_mat)

    nose = sphere(name + '_nose', radius=1, segments=10, rings=6,
                  location=(0, -length * 0.55, height * 0.715))
    nose.scale = (width * 0.065, length * 0.035, height * 0.05)
    attach(nose, 'nose', mat=dark)

    for side, sign in (('left', -1), ('right', 1)):
        eye = sphere(name + '_eye_' + side, radius=1, segments=10, rings=6,
                     location=(sign * width * 0.18, -length * 0.43, height * 0.805))
        eye.scale = (width * 0.05, length * 0.028, height * 0.05)
        attach(eye, 'eye', side, dark)

        ear_x = sign * width * (0.22 if species != 'cat' else 0.24)
        if species == 'dog':
            ear = sphere(name + '_ear_' + side, radius=1, segments=10, rings=6,
                         location=(ear_x, -length * 0.34, height * 0.70))
            ear.scale = (width * 0.095, length * 0.075, height * 0.16)
            ear.rotation_euler.y = math.radians(sign * 16)
        else:
            ear = cone(name + '_ear_' + side, radius=width * 0.105,
                       radius_top=width * 0.008, depth=height * 0.23,
                       vertices=7, location=(ear_x, -length * 0.34, height * 0.94))
            ear.rotation_euler.y = math.radians(-sign * 7)
        attach(ear, 'ear', side)

    for side, x_sign in (('left', -1), ('right', 1)):
        for leg, y in (('front', front_y), ('rear', rear_y)):
            key = leg + '_' + side
            x = x_sign * width * 0.27
            limb = cone(name + '_' + key + '_leg', radius=height * 0.055,
                        radius_top=height * 0.085, depth=height * 0.39,
                        vertices=9, location=(x, y, height * 0.285))
            attach(limb, 'leg', key)
            paw = sphere(name + '_' + key + '_paw', radius=1, segments=10, rings=6,
                         location=(x, y - length * 0.018, height * 0.075))
            paw.scale = (width * 0.105, length * 0.075, height * 0.055)
            attach(paw, 'paw', key, muzzle_mat)

    tail_base_y = length * 0.27
    tail_base = sphere(name + '_tail_base', radius=1, segments=10, rings=6,
                       location=(0, tail_base_y, body_z + height * 0.03))
    tail_base.scale = (width * 0.12, length * 0.15,
                       height * (0.18 if species == 'fox' else 0.09))
    if species == 'cat':
        tail_base.rotation_euler.x = math.radians(-35)
    elif species == 'dog':
        tail_base.rotation_euler.x = math.radians(22)
    attach(tail_base, 'tail_base')
    tail_start = Vector((0, length * 0.29, body_z + height * 0.025))
    tail_end = Vector((0, length * 0.44,
                       body_z + height * (0.14 if species == 'cat' else 0.025)))
    tail_vector = tail_end - tail_start
    tail_mid = cone(name + '_tail_mid', radius=height * 0.075,
                    radius_top=height * 0.045, depth=tail_vector.length,
                    vertices=9, location=(tail_start + tail_end) / 2)
    tail_mid.rotation_euler = tail_vector.to_track_quat('Z', 'Y').to_euler()
    attach(tail_mid, 'tail_mid')
    tail_tip = sphere(name + '_tail_tip', radius=1, segments=10, rings=6,
                      location=(0, length * 0.47, body_z + height * (0.16 if species == 'cat' else 0.02)))
    tail_tip.scale = (width * (0.11 if species == 'fox' else 0.07),
                      length * 0.105, height * (0.13 if species == 'fox' else 0.07))
    if species == 'cat':
        tail_tip.rotation_euler.x = math.radians(-42)
    attach(tail_tip, 'tail_tip')

    root.location = location
    root['species'] = species
    root['seed'] = seed
    root['forward_axis'] = '-Y'
    bpy.context.view_layer.update()
    return root, parts


def _point_in_polygon(x, y, polygon):
    inside = False
    for index, first in enumerate(polygon):
        second = polygon[(index + 1) % len(polygon)]
        if (first[1] > y) != (second[1] > y):
            crossing_x = ((second[0] - first[0]) * (y - first[1]) /
                          (second[1] - first[1]) + first[0])
            if x < crossing_x:
                inside = not inside
    return inside


def _point_segment_distance(x, y, first, second):
    dx, dy = second[0] - first[0], second[1] - first[1]
    length_squared = dx * dx + dy * dy
    if length_squared <= 0:
        return math.hypot(x - first[0], y - first[1])
    factor = max(0.0, min(1.0, ((x - first[0]) * dx +
                               (y - first[1]) * dy) / length_squared))
    return math.hypot(x - (first[0] + factor * dx),
                      y - (first[1] + factor * dy))


def _segments_intersect(a, b, c, d, epsilon):
    def cross(first, second, third):
        return ((second[0] - first[0]) * (third[1] - first[1]) -
                (second[1] - first[1]) * (third[0] - first[0]))

    def on_segment(first, second, point):
        return (min(first[0], second[0]) - epsilon <= point[0] <=
                max(first[0], second[0]) + epsilon and
                min(first[1], second[1]) - epsilon <= point[1] <=
                max(first[1], second[1]) + epsilon)

    values = (cross(a, b, c), cross(a, b, d), cross(c, d, a), cross(c, d, b))
    area_epsilon = epsilon * max(1.0, *(abs(value) for point in (a, b, c, d)
                                     for value in point))
    if (values[0] * values[1] < -area_epsilon * area_epsilon and
            values[2] * values[3] < -area_epsilon * area_epsilon):
        return True
    return ((abs(values[0]) <= area_epsilon and on_segment(a, b, c)) or
            (abs(values[1]) <= area_epsilon and on_segment(a, b, d)) or
            (abs(values[2]) <= area_epsilon and on_segment(c, d, a)) or
            (abs(values[3]) <= area_epsilon and on_segment(c, d, b)))


def scatter_assets(name, prototypes, count, width, depth, spacing=0.0,
                  scale_range=(1.0, 1.0), rotation_range=(0.0, 2 * math.pi),
                  seed=0, location=(0, 0, 0), surface=None,
                  align_to_surface=False, max_slope_degrees=90.0, boundary=None):
    """Coloca copias enlazadas con semilla en un rectángulo o polígono XY.

    Cada prototipo es una raíz Blender y se copia junto con todos sus hijos;
    las mallas y materiales se comparten para mantener bajo el coste de escena.
    Devuelve (raíz de distribución, Empty por instancia). El origen y bounding
    box horizontal del prototipo controlan el espaciado; las posiciones quedan
    dentro de la región y las copias no solapan sus círculos envolventes.
    Con `surface`, proyecta cada punto sobre la malla evaluada; `max_slope_degrees`
    descarta pendientes mayores y `align_to_surface` orienta el eje Z al normal.
    `boundary`, opcional, es un polígono simple de puntos XY locales dentro de
    width/depth. Puede ser cóncavo; conserva cada prototipo dentro del polígono
    dejando libre hasta el borde su radio envolvente horizontal.
    Solo copia geometría estática: restricciones externas, drivers y referencias
    fuera de la jerarquía siguen apuntando al prototipo.
    """
    if not isinstance(name, str) or not name:
        raise ValueError('name debe ser texto no vacío')
    if isinstance(prototypes, bpy.types.Object):
        prototype_roots = [prototypes]
    else:
        try:
            prototype_roots = list(prototypes)
        except TypeError:
            raise ValueError('prototypes debe ser un objeto o una secuencia de objetos')
    if not prototype_roots or any(not isinstance(obj, bpy.types.Object) for obj in prototype_roots):
        raise ValueError('prototypes requiere objetos Blender')
    if len(set(prototype_roots)) != len(prototype_roots):
        raise ValueError('prototypes no puede repetir raíces')
    if isinstance(count, bool) or not isinstance(count, int) or not 1 <= count <= 500:
        raise ValueError('count debe ser un entero entre 1 y 500')
    if any(isinstance(v, bool) or not isinstance(v, (int, float)) or
           not math.isfinite(v) or v <= 0 for v in (width, depth)):
        raise ValueError('width y depth deben ser positivos y finitos')
    polygon = None
    if boundary is not None:
        if not isinstance(boundary, (list, tuple)) or len(boundary) < 3:
            raise ValueError('boundary debe ser una secuencia de al menos tres puntos XY')
        polygon = []
        for point in boundary:
            if (not isinstance(point, (list, tuple)) or len(point) != 2 or
                    any(isinstance(value, bool) or not isinstance(value, (int, float)) or
                        not math.isfinite(value) for value in point)):
                raise ValueError('Cada punto de boundary requiere dos coordenadas finitas')
            polygon.append((float(point[0]), float(point[1])))
        if polygon[0] == polygon[-1]:
            polygon.pop()
        if len(polygon) < 3:
            raise ValueError('boundary requiere al menos tres vértices distintos')
        epsilon = max(width, depth, 1.0) * 1e-9
        if any(math.hypot(point[0] - polygon[(index + 1) % len(polygon)][0],
                          point[1] - polygon[(index + 1) % len(polygon)][1]) <= epsilon
               for index, point in enumerate(polygon)):
            raise ValueError('boundary no puede tener aristas de longitud cero')
        signed_area = sum(point[0] * polygon[(index + 1) % len(polygon)][1] -
                          polygon[(index + 1) % len(polygon)][0] * point[1]
                          for index, point in enumerate(polygon)) / 2.0
        if abs(signed_area) <= epsilon * epsilon:
            raise ValueError('boundary debe encerrar un área positiva')
        if any(point[0] < -width / 2 - epsilon or point[0] > width / 2 + epsilon or
               point[1] < -depth / 2 - epsilon or point[1] > depth / 2 + epsilon
               for point in polygon):
            raise ValueError('Los vértices de boundary deben quedar dentro de width/depth')
        edge_count = len(polygon)
        for index, point in enumerate(polygon):
            previous = polygon[index - 1]
            following = polygon[(index + 1) % edge_count]
            first_vector = (point[0] - previous[0], point[1] - previous[1])
            second_vector = (following[0] - point[0], following[1] - point[1])
            turn = first_vector[0] * second_vector[1] - first_vector[1] * second_vector[0]
            direction = first_vector[0] * second_vector[0] + first_vector[1] * second_vector[1]
            if abs(turn) <= epsilon * max(width, depth, 1.0) and direction < 0:
                raise ValueError('boundary no puede retroceder sobre la misma arista')
        for first_index in range(edge_count):
            first_a = polygon[first_index]
            first_b = polygon[(first_index + 1) % edge_count]
            for second_index in range(first_index + 1, edge_count):
                if (second_index == first_index + 1 or
                        (first_index == 0 and second_index == edge_count - 1)):
                    continue
                second_a = polygon[second_index]
                second_b = polygon[(second_index + 1) % edge_count]
                if _segments_intersect(first_a, first_b, second_a, second_b, epsilon):
                    raise ValueError('boundary no puede auto-intersectarse')
    if isinstance(spacing, bool) or not isinstance(spacing, (int, float)) or not math.isfinite(spacing) or spacing < 0:
        raise ValueError('spacing debe ser finito y no negativo')
    if (not isinstance(scale_range, (tuple, list)) or len(scale_range) != 2 or
            any(isinstance(v, bool) or not isinstance(v, (int, float)) or
                not math.isfinite(v) or v <= 0 for v in scale_range) or
            scale_range[0] > scale_range[1]):
        raise ValueError('scale_range requiere dos escalas positivas ordenadas')
    if (not isinstance(rotation_range, (tuple, list)) or len(rotation_range) != 2 or
            any(isinstance(v, bool) or not isinstance(v, (int, float)) or
                not math.isfinite(v) for v in rotation_range) or
            rotation_range[0] > rotation_range[1]):
        raise ValueError('rotation_range requiere dos ángulos finitos ordenados')
    if isinstance(seed, bool) or not isinstance(seed, int) or not -(1 << 63) <= seed < (1 << 63):
        raise ValueError('seed debe ser un entero firmado de 64 bits')
    if (not isinstance(location, (tuple, list)) or len(location) != 3 or
            any(isinstance(v, bool) or not isinstance(v, (int, float)) or
                not math.isfinite(v) for v in location)):
        raise ValueError('location debe contener tres números finitos')
    if surface is not None and (not isinstance(surface, bpy.types.Object) or surface.type != 'MESH'):
        raise ValueError('surface debe ser un objeto de malla')
    if not isinstance(align_to_surface, bool):
        raise ValueError('align_to_surface debe ser booleano')
    if align_to_surface and surface is None:
        raise ValueError('align_to_surface requiere surface')
    if (isinstance(max_slope_degrees, bool) or
            not isinstance(max_slope_degrees, (int, float)) or
            not math.isfinite(max_slope_degrees) or not 0 <= max_slope_degrees <= 90):
        raise ValueError('max_slope_degrees debe estar entre 0 y 90')

    bpy.context.view_layer.update()
    surface_tree = None
    ray_start_z = 0.0
    if surface is not None:
        evaluated_surface = surface.evaluated_get(bpy.context.evaluated_depsgraph_get())
        mesh = evaluated_surface.to_mesh()
        try:
            mesh.calc_loop_triangles()
            world_vertices = [evaluated_surface.matrix_world @ vertex.co for vertex in mesh.vertices]
            triangles = [tuple(triangle.vertices) for triangle in mesh.loop_triangles]
            if not world_vertices or not triangles:
                raise ValueError('surface debe contener caras evaluadas')
            surface_tree = BVHTree.FromPolygons(world_vertices, triangles, all_triangles=True)
            ray_start_z = max(vertex.z for vertex in world_vertices) + max(width, depth, 10.0)
        finally:
            evaluated_surface.to_mesh_clear()
    prototype_data = []
    seen_objects = set()
    for prototype in prototype_roots:
        objects = [prototype]
        objects.extend(sorted((obj for obj in bpy.context.scene.objects
                               if obj != prototype and _object_descends_from(obj, prototype)),
                              key=lambda obj: obj.name))
        overlap = seen_objects.intersection(objects)
        if overlap:
            raise ValueError('Las jerarquías prototipo no deben solaparse')
        seen_objects.update(objects)
        try:
            inverse = prototype.matrix_world.inverted()
        except ValueError:
            raise ValueError('La transformación de cada prototipo debe ser invertible')
        local_matrices = {obj: inverse @ obj.matrix_world for obj in objects}
        radius = 0.0
        mesh_count = 0
        depsgraph = bpy.context.evaluated_depsgraph_get()
        for obj in objects:
            if obj.type != 'MESH':
                continue
            mesh_count += 1
            evaluated = obj.evaluated_get(depsgraph)
            for corner in evaluated.bound_box:
                point = inverse @ (evaluated.matrix_world @ Vector(corner))
                if not all(math.isfinite(value) for value in point):
                    raise ValueError('El prototipo contiene límites no finitos')
                corner_radius = point.length if align_to_surface else math.hypot(point.x, point.y)
                radius = max(radius, corner_radius)
        if not mesh_count or radius <= 0:
            raise ValueError('Cada prototipo debe contener malla con extensión horizontal')
        prototype_data.append((prototype, objects, local_matrices, radius))

    rng = random.Random(seed)
    placements = []
    max_radius = max(entry[3] for entry in prototype_data) * scale_range[1]
    if width <= 2 * max_radius or depth <= 2 * max_radius:
        raise ValueError('La región debe ser más ancha que el diámetro envolvente máximo')
    attempts = max(1000, count * 500)
    for index in range(count):
        prototype_index = rng.randrange(len(prototype_data))
        prototype, objects, local_matrices, prototype_radius = prototype_data[prototype_index]
        scale = rng.uniform(scale_range[0], scale_range[1])
        radius = prototype_radius * scale
        placed = None
        for _ in range(attempts):
            x = rng.uniform(-width / 2 + radius, width / 2 - radius)
            y = rng.uniform(-depth / 2 + radius, depth / 2 - radius)
            if polygon is not None:
                if not _point_in_polygon(x, y, polygon):
                    continue
                clearance = min(_point_segment_distance(
                    x, y, polygon[edge], polygon[(edge + 1) % len(polygon)])
                                for edge in range(len(polygon)))
                if clearance + 1e-9 < radius:
                    continue
            if all(math.hypot(x - other[0], y - other[1]) >= radius + other[2] + spacing
                   for other in placements):
                angle = rng.uniform(rotation_range[0], rotation_range[1])
                hit_z, normal, slope = (0.0, Vector((0, 0, 1)), 0.0)
                if surface_tree is not None:
                    hit, normal, _, _ = surface_tree.ray_cast(
                        Vector((location[0] + x, location[1] + y, ray_start_z)),
                        Vector((0, 0, -1)), ray_start_z - min(location[2] - 1000.0, -1000.0))
                    if hit is None:
                        continue
                    if normal.z < 0:
                        normal.negate()
                    slope = math.degrees(math.acos(max(-1.0, min(1.0, normal.z))))
                    if slope > max_slope_degrees:
                        continue
                    hit_z = hit.z - location[2]
                placed = (x, y, radius, prototype_index, scale, angle,
                          hit_z, normal.copy(), slope)
                break
        if placed is None:
            raise ValueError('No caben las instancias con spacing y bounds solicitados')
        placements.append(placed)

    generated_names = [name]
    for index, placement in enumerate(placements):
        prototype, objects, _, _ = prototype_data[placement[3]]
        group_name = '{}_{:03d}'.format(name, index)
        generated_names.append(group_name)
        generated_names.extend(group_name + '_' + obj.name for obj in objects)
    if any(bpy.data.objects.get(item) is not None for item in generated_names):
        raise ValueError('Ya existe un objeto con nombre de la distribución')

    root = bpy.data.objects.new(name, None)
    bpy.context.collection.objects.link(root)
    root.location = location
    root['seed'] = seed
    root['requested_count'] = count
    instances = []
    for index, (x, y, _, prototype_index, scale, angle, hit_z, normal, slope) in enumerate(placements):
        prototype, objects, local_matrices, _ = prototype_data[prototype_index]
        group = bpy.data.objects.new('{}_{}'.format(name, str(index).zfill(3)), None)
        bpy.context.collection.objects.link(group)
        group.parent = root
        group.location = (x, y, hit_z)
        group['prototype'] = prototype.name
        group['scale'] = scale
        group['rotation_z'] = angle
        group['surface_slope_degrees'] = slope
        group['surface_normal'] = tuple(normal)
        instances.append(group)
        bpy.context.view_layer.update()

        copies = {}
        for source in objects:
            copy = source.copy()
            copy.name = '{}_{}'.format(group.name, source.name)
            bpy.context.collection.objects.link(copy)
            copies[source] = copy
        orient = normal.to_track_quat('Z', 'Y') if align_to_surface else Quaternion()
        orientation = orient.to_matrix().to_4x4() @ Matrix.Rotation(angle, 4, 'Z') @ Matrix.Diagonal((scale, scale, scale, 1.0))
        desired_root_matrix = group.matrix_world @ orientation
        for source in objects:
            copy = copies[source]
            copy.parent = group if source == prototype else copies[source.parent]
            copy.matrix_world = desired_root_matrix @ local_matrices[source]

    bpy.context.view_layer.update()
    return root, instances


def _object_descends_from(obj, ancestor):
    parent = obj.parent
    while parent is not None:
        if parent == ancestor:
            return True
        parent = parent.parent
    return False


def structural_frame(name, width=4.0, depth=2.0, height=3.0, bays=2,
                     levels=1, thickness=0.12, material=None):
    """Crea un armazón paramétrico centrado en XY y apoyado en Z=0.

    Devuelve (raíz Empty, lista de vigas). Un vano es una división en X;
    los niveles definen intervalos verticales, incluyendo vigas arriba y abajo.
    Las vigas se solapan en los nudos intencionalmente y permanecen separadas.
    """
    if not isinstance(name, str) or not name:
        raise ValueError('name debe ser texto no vacío')
    numbers = (width, depth, height, thickness)
    if any(isinstance(n, bool) or not isinstance(n, (int, float)) or
           not math.isfinite(n) or n <= 0 for n in numbers):
        raise ValueError('dimensiones y thickness deben ser números positivos finitos')
    if thickness >= min(width, depth, height) / 2:
        raise ValueError('thickness debe ser menor que la mitad de cada dimensión')
    if any(isinstance(n, bool) or not isinstance(n, int) or not 1 <= n <= 20
           for n in (bays, levels)):
        raise ValueError('bays y levels deben ser enteros entre 1 y 20')
    names = [name]
    names += ['{}_post_{}_{}'.format(name, side, col)
              for side in range(2) for col in range(bays + 1)]
    names += ['{}_rail_{}_{}'.format(name, axis, index)
              for axis in ('x0', 'x1', 'y0', 'y1') for index in range(levels + 1)]
    if any(bpy.data.objects.get(n) is not None for n in names):
        raise ValueError('Ya existe un objeto con nombre del armazón')
    root = bpy.data.objects.new(name, None)
    bpy.context.collection.objects.link(root)
    pieces = []

    def add(piece_name, dimensions, position):
        obj = box(piece_name, dimensions, location=position)
        obj.parent = root
        if material is not None:
            if isinstance(material, bpy.types.Material):
                obj.data.materials.append(material)
            elif isinstance(material, str):
                registered_material = bpy.data.materials.get(material)
                if registered_material is None:
                    raise ValueError('No existe el material registrado: ' + material)
                obj.data.materials.append(registered_material)
            else:
                raise ValueError('material debe ser un Material o nombre registrado')
        pieces.append(obj)

    for side in range(2):
        y = (-1 if side == 0 else 1) * (depth - thickness) / 2
        for col in range(bays + 1):
            x = -(width - thickness) / 2 + col * (width - thickness) / bays
            add('{}_post_{}_{}'.format(name, side, col),
                (thickness, thickness, height), (x, y, height / 2))
    for level in range(levels + 1):
        z = thickness / 2 + level * (height - thickness) / levels
        for side in range(2):
            y = (-1 if side == 0 else 1) * (depth - thickness) / 2
            x = (-1 if side == 0 else 1) * (width - thickness) / 2
            add('{}_rail_x{}_{}'.format(name, side, level),
                (width, thickness, thickness), (0, y, z))
            add('{}_rail_y{}_{}'.format(name, side, level),
                (thickness, depth, thickness), (x, 0, z))
    return root, pieces


def staircase(name, width=1.2, run=2.4, rise=1.5, steps=8,
              thickness=0.08, material=None, location=(0, 0, 0)):
    """Crea una escalera modular con huellas y contrahuellas separadas.

    La subida va sobre +Z y el recorrido sobre +X; el ancho está centrado
    sobre Y. El origen marca la esquina inferior del primer escalón. Devuelve
    (raíz Empty, piezas), con dos objetos editables por escalón.
    """
    if not isinstance(name, str) or not name:
        raise ValueError('name debe ser texto no vacío')
    dimensions = (width, run, rise, thickness)
    if any(isinstance(v, bool) or not isinstance(v, (int, float)) or
           not math.isfinite(v) or v <= 0 for v in dimensions):
        raise ValueError('width, run, rise y thickness deben ser positivos y finitos')
    if isinstance(steps, bool) or not isinstance(steps, int) or not 1 <= steps <= 128:
        raise ValueError('steps debe ser un entero entre 1 y 128')
    if thickness >= min(run / steps, rise / steps):
        raise ValueError('thickness debe ser menor que run/steps y rise/steps')
    if (not isinstance(location, (tuple, list)) or len(location) != 3 or
            any(isinstance(v, bool) or not isinstance(v, (int, float)) or
                not math.isfinite(v) for v in location)):
        raise ValueError('location debe contener tres números finitos')
    if material is not None and not isinstance(material, bpy.types.Material):
        raise ValueError('material debe ser bpy.types.Material')
    names = [name, name + '_bottom', name + '_top']
    for index in range(steps):
        names.extend(('{}_tread_{:03d}'.format(name, index),
                      '{}_riser_{:03d}'.format(name, index)))
    if any(bpy.data.objects.get(item) is not None for item in names):
        raise ValueError('Ya existe un objeto con nombre de la escalera')

    root = bpy.data.objects.new(name, None)
    bpy.context.collection.objects.link(root)
    pieces = []
    step_run = run / steps
    step_rise = rise / steps
    for index in range(steps):
        x0 = index * step_run
        elevation = (index + 1) * step_rise
        tread = box('{}_tread_{:03d}'.format(name, index),
                    (step_run, width, thickness),
                    location=(x0 + step_run / 2, 0, elevation - thickness / 2))
        riser = box('{}_riser_{:03d}'.format(name, index),
                    (thickness, width, step_rise),
                    location=(x0 + thickness / 2, 0, elevation - step_rise / 2))
        for piece in (tread, riser):
            piece.parent = root
            if material is not None:
                piece.data.materials.append(material)
            pieces.append(piece)
    bottom = anchor(root, name + '_bottom', (0, 0, 0))
    top = anchor(root, name + '_top', (run, 0, rise))
    root['bottom_anchor'] = bottom.name
    root['top_anchor'] = top.name
    root.location = location
    bpy.context.view_layer.update()
    return root, pieces


def wall_opening(name, width=4.0, height=3.0, thickness=0.2,
                 opening_width=1.0, opening_height=2.0, sill=0.0,
                 material=None, location=(0, 0, 0)):
    """Crea un tramo de muro con una abertura rectangular pasante.

    El muro se centra en XY, su base está en Z=0 y la abertura se centra en X.
    `sill=0` produce un vano de puerta; un sill positivo deja un panel inferior
    como en una ventana. Devuelve la raíz Empty y paneles independientes.
    La función no añade marco, vidrio ni detalles de acabado.
    """
    if not isinstance(name, str) or not name:
        raise ValueError('name debe ser texto no vacío')
    dimensions = (width, height, thickness, opening_width, opening_height)
    if any(isinstance(v, bool) or not isinstance(v, (int, float)) or
           not math.isfinite(v) or v <= 0 for v in dimensions):
        raise ValueError('dimensiones del muro y abertura deben ser positivas y finitas')
    if isinstance(sill, bool) or not isinstance(sill, (int, float)) or not math.isfinite(sill) or sill < 0:
        raise ValueError('sill debe ser un número finito no negativo')
    if opening_width >= width:
        raise ValueError('opening_width debe ser menor que width')
    if sill + opening_height >= height:
        raise ValueError('la abertura debe dejar material sobre el dintel')
    if (not isinstance(location, (tuple, list)) or len(location) != 3 or
            any(isinstance(v, bool) or not isinstance(v, (int, float)) or
                not math.isfinite(v) for v in location)):
        raise ValueError('location debe contener tres números finitos')
    if material is not None and not isinstance(material, bpy.types.Material):
        raise ValueError('material debe ser bpy.types.Material')

    side_width = (width - opening_width) / 2
    top_height = height - sill - opening_height
    piece_names = [name + '_left', name + '_right', name + '_lintel']
    if sill > 0:
        piece_names.append(name + '_sill')
    if any(bpy.data.objects.get(item) is not None for item in [name] + piece_names):
        raise ValueError('Ya existe un objeto con nombre del muro')

    root = bpy.data.objects.new(name, None)
    bpy.context.collection.objects.link(root)
    panels = []
    specs = [
        (piece_names[0], (side_width, thickness, height),
         (-(opening_width + side_width) / 2, 0, height / 2)),
        (piece_names[1], (side_width, thickness, height),
         ((opening_width + side_width) / 2, 0, height / 2)),
        (piece_names[2], (opening_width, thickness, top_height),
         (0, 0, sill + opening_height + top_height / 2)),
    ]
    if sill > 0:
        specs.append((name + '_sill', (opening_width, thickness, sill),
                      (0, 0, sill / 2)))
    for panel_name, panel_dimensions, panel_location in specs:
        panel = box(panel_name, panel_dimensions, location=panel_location)
        panel.parent = root
        if material is not None:
            panel.data.materials.append(material)
        panels.append(panel)
    root.location = location
    bpy.context.view_layer.update()
    return root, panels


def gable_roof(name, width=4.0, depth=3.0, wall_height=3.0, rise=1.2,
               thickness=0.12, overhang_side=0.2, overhang_end=0.2,
               material=None, location=(0, 0, 0)):
    """Crea dos faldones editables para un techo a dos aguas.

    El caballete va sobre Y; las paredes de referencia ocupan `width` por
    `depth` y llegan a `wall_height`. Los faldones dejan alero configurable.
    Devuelve una raíz Empty y los dos paneles como cajas inclinadas; no incluye
    hastiales, vigas ni cubiertas solapadas por tejas.
    """
    if not isinstance(name, str) or not name:
        raise ValueError('name debe ser texto no vacío')
    positive = (width, depth, wall_height, rise, thickness)
    if any(isinstance(v, bool) or not isinstance(v, (int, float)) or
           not math.isfinite(v) or v <= 0 for v in positive):
        raise ValueError('width, depth, wall_height, rise y thickness deben ser positivos y finitos')
    overhangs = (overhang_side, overhang_end)
    if any(isinstance(v, bool) or not isinstance(v, (int, float)) or
           not math.isfinite(v) or v < 0 for v in overhangs):
        raise ValueError('los aleros deben ser números finitos no negativos')
    if (not isinstance(location, (tuple, list)) or len(location) != 3 or
            any(isinstance(v, bool) or not isinstance(v, (int, float)) or
                not math.isfinite(v) for v in location)):
        raise ValueError('location debe contener tres números finitos')
    if material is not None and not isinstance(material, bpy.types.Material):
        raise ValueError('material debe ser bpy.types.Material')
    names = [name, name + '_left', name + '_right']
    if any(bpy.data.objects.get(item) is not None for item in names):
        raise ValueError('Ya existe un objeto con nombre del techo')

    half_span = width / 2 + overhang_side
    slope_length = math.hypot(half_span, rise)
    pitch = math.atan2(rise, half_span)
    center_z = wall_height + rise / 2
    root = bpy.data.objects.new(name, None)
    bpy.context.collection.objects.link(root)
    panels = []
    for side, sign in (('left', -1), ('right', 1)):
        panel = box(name + '_' + side,
                    (slope_length, depth + 2 * overhang_end, thickness),
                    location=(sign * half_span / 2, 0, center_z))
        panel.rotation_euler.y = sign * pitch
        panel.parent = root
        if material is not None:
            panel.data.materials.append(material)
        panels.append(panel)
    root.location = location
    bpy.context.view_layer.update()
    return root, panels


def architectural_module(name, width=4.0, depth=3.2, wall_height=2.6,
                         wall_thickness=0.16, floor_thickness=0.12,
                         door_width=0.9, door_height=2.1,
                         window_width=0.8, window_height=1.0, window_sill=1.0,
                         roof_rise=1.1, roof_thickness=0.12, roof_overhang=0.2,
                         frame_width=0.06, frame_depth=0.08,
                         wall_material=None, roof_material=None, floor_material=None,
                         frame_material=None,
                         location=(0, 0, 0)):
    """Ensambla un módulo pequeño con puerta, ventana, piso y techo a dos aguas.

    El origen está al centro de la huella y al nivel superior del piso. Devuelve
    (raíz, componentes) con diez grupos/partes semánticos editables. La ventana
    está en el lateral +X; la puerta, en el frente -Y. Es una carcasa modular:
    incluye jambas, dinteles y antepecho de marco como piezas separadas. No
    incluye vidrio ni validación estructural.
    """
    if not isinstance(name, str) or not name:
        raise ValueError('name debe ser texto no vacío')
    positive = (width, depth, wall_height, wall_thickness, floor_thickness,
                door_width, door_height, window_width, window_height,
                roof_rise, roof_thickness, frame_width, frame_depth)
    if any(isinstance(v, bool) or not isinstance(v, (int, float)) or
           not math.isfinite(v) or v <= 0 for v in positive):
        raise ValueError('dimensiones del módulo deben ser positivas y finitas')
    if isinstance(window_sill, bool) or not isinstance(window_sill, (int, float)) or not math.isfinite(window_sill) or window_sill < 0:
        raise ValueError('window_sill debe ser finito y no negativo')
    if isinstance(roof_overhang, bool) or not isinstance(roof_overhang, (int, float)) or not math.isfinite(roof_overhang) or roof_overhang < 0:
        raise ValueError('roof_overhang debe ser finito y no negativo')
    if width <= 2 * wall_thickness or depth <= 2 * wall_thickness:
        raise ValueError('wall_thickness debe dejar espacio interior positivo')
    if door_width >= width or door_height >= wall_height:
        raise ValueError('la puerta debe caber y dejar dintel')
    side_length = depth - 2 * wall_thickness
    if window_width >= side_length or window_sill + window_height >= wall_height:
        raise ValueError('la ventana debe caber en el lateral y dejar dintel')
    if frame_width >= min(door_width, window_width) / 2:
        raise ValueError('frame_width debe dejar libre el centro de ambas aberturas')
    if (door_height + frame_width >= wall_height or
            window_sill < frame_width / 2 or
            window_sill + window_height + frame_width / 2 >= wall_height):
        raise ValueError('los marcos deben caber entre el piso y el dintel')
    if (not isinstance(location, (tuple, list)) or len(location) != 3 or
            any(isinstance(v, bool) or not isinstance(v, (int, float)) or
                not math.isfinite(v) for v in location)):
        raise ValueError('location debe contener tres números finitos')
    materials = (wall_material, roof_material, floor_material, frame_material)
    if any(item is not None and not isinstance(item, bpy.types.Material) for item in materials):
        raise ValueError('los materiales deben ser bpy.types.Material')

    front_name = name + '_front_wall'
    window_name = name + '_window_wall'
    roof_name = name + '_roof'
    door_frame_name = name + '_door_frame'
    window_frame_name = name + '_window_frame'
    names = [name, name + '_floor', front_name, front_name + '_left',
             front_name + '_right', front_name + '_lintel',
             name + '_back_wall', name + '_left_wall', window_name,
             window_name + '_left', window_name + '_right',
             window_name + '_lintel', window_name + '_sill',
             name + '_front_gable', name + '_back_gable',
             door_frame_name, door_frame_name + '_left',
             door_frame_name + '_right', door_frame_name + '_lintel',
             window_frame_name, window_frame_name + '_left',
             window_frame_name + '_right', window_frame_name + '_lintel',
             window_frame_name + '_sill',
             roof_name, roof_name + '_left', roof_name + '_right']
    if any(bpy.data.objects.get(item) is not None for item in names):
        raise ValueError('Ya existe un objeto con nombre del módulo')

    root = bpy.data.objects.new(name, None)
    bpy.context.collection.objects.link(root)
    components = []

    floor = box(name + '_floor', (width, depth, floor_thickness),
                location=(0, 0, -floor_thickness / 2))
    floor.parent = root
    if floor_material is not None:
        floor.data.materials.append(floor_material)
    components.append(floor)

    front, _ = wall_opening(front_name, width, wall_height, wall_thickness,
                            door_width, door_height, sill=0,
                            material=wall_material,
                            location=(0, -depth / 2 + wall_thickness / 2, 0))
    front.parent = root
    components.append(front)

    back = box(name + '_back_wall', (width, wall_thickness, wall_height),
               location=(0, depth / 2 - wall_thickness / 2, wall_height / 2))
    back.parent = root
    if wall_material is not None:
        back.data.materials.append(wall_material)
    components.append(back)

    left = box(name + '_left_wall', (wall_thickness, side_length, wall_height),
               location=(-width / 2 + wall_thickness / 2, 0, wall_height / 2))
    left.parent = root
    if wall_material is not None:
        left.data.materials.append(wall_material)
    components.append(left)

    window, _ = wall_opening(window_name, side_length, wall_height, wall_thickness,
                             window_width, window_height, sill=window_sill,
                             material=wall_material)
    window.location = (width / 2 - wall_thickness / 2, 0, 0)
    window.rotation_euler.z = math.pi / 2
    window.parent = root
    components.append(window)

    gable_outline = [(wall_height, -width / 2),
                     (wall_height, width / 2),
                     (wall_height + roof_rise, 0)]
    for side, y in (('front', -depth / 2), ('back', depth / 2 - wall_thickness)):
        gable = extruded_polygon(name + '_' + side + '_gable', gable_outline,
                                 wall_thickness, axis='Y', location=(0, y, 0))
        gable.parent = root
        if wall_material is not None:
            gable.data.materials.append(wall_material)
        components.append(gable)

    door_frame = bpy.data.objects.new(door_frame_name, None)
    bpy.context.collection.objects.link(door_frame)
    door_frame.location = (0, -depth / 2 + wall_thickness / 2, 0)
    door_frame.parent = root
    door_frame_pieces = [
        box(door_frame_name + '_left', (frame_width, frame_depth, door_height),
            location=(-(door_width + frame_width) / 2,
                      -wall_thickness / 2 - frame_depth / 2, door_height / 2)),
        box(door_frame_name + '_right', (frame_width, frame_depth, door_height),
            location=((door_width + frame_width) / 2,
                      -wall_thickness / 2 - frame_depth / 2, door_height / 2)),
        box(door_frame_name + '_lintel',
            (door_width + 2 * frame_width, frame_depth, frame_width),
            location=(0, -wall_thickness / 2 - frame_depth / 2,
                      door_height + frame_width / 2)),
    ]
    for piece in door_frame_pieces:
        piece.parent = door_frame
        if frame_material is not None:
            piece.data.materials.append(frame_material)
    components.append(door_frame)

    window_frame = bpy.data.objects.new(window_frame_name, None)
    bpy.context.collection.objects.link(window_frame)
    window_frame.location = (width / 2 - wall_thickness / 2, 0, 0)
    window_frame.rotation_euler.z = math.pi / 2
    window_frame.parent = root
    window_frame_pieces = [
        box(window_frame_name + '_left', (frame_width, frame_depth, window_height),
            location=(-(window_width + frame_width) / 2,
                      -wall_thickness / 2 - frame_depth / 2,
                      window_sill + window_height / 2)),
        box(window_frame_name + '_right', (frame_width, frame_depth, window_height),
            location=((window_width + frame_width) / 2,
                      -wall_thickness / 2 - frame_depth / 2,
                      window_sill + window_height / 2)),
        box(window_frame_name + '_lintel',
            (window_width + 2 * frame_width, frame_depth, frame_width),
            location=(0, -wall_thickness / 2 - frame_depth / 2,
                      window_sill + window_height + frame_width / 2)),
        box(window_frame_name + '_sill',
            (window_width + 2 * frame_width, frame_depth, frame_width),
            location=(0, -wall_thickness / 2 - frame_depth / 2,
                      window_sill - frame_width / 2)),
    ]
    for piece in window_frame_pieces:
        piece.parent = window_frame
        if frame_material is not None:
            piece.data.materials.append(frame_material)
    components.append(window_frame)

    roof, _ = gable_roof(roof_name, width, depth, wall_height, roof_rise,
                         roof_thickness, roof_overhang, roof_overhang,
                         material=roof_material)
    roof.parent = root
    components.append(roof)

    root.location = location
    bpy.context.view_layer.update()
    return root, components


def tool_cabinet(name, width=1.0, depth=0.45, height=1.7, thickness=0.045,
                 shelf_count=3, doors=True, body_material=None,
                 door_material=None, hardware_material=None, location=(0, 0, 0)):
    """Genera un gabinete editable con repisas y puertas con pivotes separados.

    X es el ancho, Y la profundidad y Z la altura; el frente mira a -Y y la
    base está en Z=0. Las puertas son Empty independientes que pueden rotarse
    alrededor de sus bisagras. Devuelve (raíz, componentes); no simula herrajes
    ni comprueba espacio de apertura en un escenario.
    """
    if not isinstance(name, str) or not name:
        raise ValueError('name debe ser texto no vacío')
    if any(isinstance(value, bool) or not isinstance(value, (int, float)) or
           not math.isfinite(value) or value <= 0
           for value in (width, depth, height, thickness)):
        raise ValueError('width, depth, height y thickness deben ser positivos y finitos')
    if width <= 4 * thickness or depth <= 2 * thickness or height <= 3 * thickness:
        raise ValueError('thickness es demasiado grande para las dimensiones del gabinete')
    if isinstance(shelf_count, bool) or not isinstance(shelf_count, int) or not 0 <= shelf_count <= 12:
        raise ValueError('shelf_count debe ser un entero entre 0 y 12')
    if not isinstance(doors, bool):
        raise ValueError('doors debe ser booleano')
    if (not isinstance(location, (tuple, list)) or len(location) != 3 or
            any(isinstance(value, bool) or not isinstance(value, (int, float)) or
                not math.isfinite(value) for value in location)):
        raise ValueError('location debe contener tres números finitos')
    materials = (body_material, door_material, hardware_material)
    if any(item is not None and not isinstance(item, bpy.types.Material) for item in materials):
        raise ValueError('los materiales deben ser bpy.types.Material')

    names = [name, name + '_back', name + '_left', name + '_right',
             name + '_top', name + '_bottom']
    names.extend('{}_shelf_{:02d}'.format(name, index) for index in range(shelf_count))
    if doors:
        for side in ('left', 'right'):
            names.extend((name + '_door_' + side + '_pivot',
                          name + '_door_' + side,
                          name + '_handle_' + side))
            names.extend('{}_hinge_{}_{}'.format(name, side, index) for index in range(3))
    if any(bpy.data.objects.get(item) is not None for item in names):
        raise ValueError('Ya existe un objeto con nombre del gabinete')

    root = bpy.data.objects.new(name, None)
    bpy.context.collection.objects.link(root)
    components = []

    def add_box(part_name, dimensions, position, parent=root, material=None, bevel=None):
        edge = min(thickness * 0.16, min(dimensions) * 0.15) if bevel is None else bevel
        part = box(part_name, dimensions, location=position, bevel=edge)
        part.parent = parent
        if material is not None:
            part.data.materials.append(material)
        components.append(part)
        return part

    inner_width = width - 2 * thickness
    front_y = -depth / 2 - thickness / 2
    add_box(name + '_back', (width, thickness, height),
            (0, depth / 2 - thickness / 2, height / 2), material=body_material)
    add_box(name + '_left', (thickness, depth, height),
            (-width / 2 + thickness / 2, 0, height / 2), material=body_material)
    add_box(name + '_right', (thickness, depth, height),
            (width / 2 - thickness / 2, 0, height / 2), material=body_material)
    add_box(name + '_top', (width, depth, thickness),
            (0, 0, height - thickness / 2), material=body_material)
    add_box(name + '_bottom', (width, depth, thickness),
            (0, 0, thickness / 2), material=body_material)

    shelf_depth = depth - thickness
    if shelf_count:
        for index in range(shelf_count):
            z = thickness + (height - 2 * thickness) * (index + 1) / (shelf_count + 1)
            add_box('{}_shelf_{:02d}'.format(name, index),
                    (inner_width, shelf_depth, thickness * 0.72),
                    (0, thickness / 2, z), material=body_material)

    if doors:
        gap = thickness * 0.2
        leaf_width = (inner_width - gap) / 2
        leaf_height = height - 2 * thickness
        for side, sign in (('left', -1), ('right', 1)):
            pivot = bpy.data.objects.new(name + '_door_' + side + '_pivot', None)
            bpy.context.collection.objects.link(pivot)
            pivot.location = (sign * inner_width / 2, front_y, height / 2)
            pivot.parent = root
            pivot.empty_display_type = 'CUBE'
            pivot.empty_display_size = thickness * 1.5
            components.append(pivot)
            leaf = add_box(name + '_door_' + side,
                           (leaf_width, thickness, leaf_height),
                           (-sign * leaf_width / 2, 0, 0), parent=pivot,
                           material=door_material)
            # Al crear la pieza en coordenadas locales, se aplica aquí su offset
            # respecto al Empty que define el eje de giro.
            leaf.location = (-sign * leaf_width / 2, 0, 0)
            handle_x = -sign * (leaf_width * 0.82)
            handle = add_box(name + '_handle_' + side,
                             (thickness * 0.42, thickness * 0.55, height * 0.09),
                             (handle_x, -thickness * 0.52, 0), parent=pivot,
                             material=hardware_material, bevel=thickness * 0.12)
            for index, z_offset in enumerate((-leaf_height * 0.32, 0, leaf_height * 0.32)):
                hinge = cylinder('{}_hinge_{}_{}'.format(name, side, index),
                                 radius=thickness * 0.14, depth=thickness * 1.6,
                                 vertices=8, location=(0, -thickness * 0.52, z_offset))
                hinge.parent = pivot
                if hardware_material is not None:
                    hinge.data.materials.append(hardware_material)
                components.append(hinge)

    root.location = location
    bpy.context.view_layer.update()
    return root, components


def wheel_assembly(name, radius=0.5, width=0.32, lug_count=8,
                   tire_material=None, metal_material=None, location=(0, 0, 0)):
    """Rueda modular orientada sobre X; el origen Empty marca el eje.

    Devuelve (root, parts). Incluye neumático toroidal, aro, buje y pernos
    separados. El radio externo es `radius`; la rueda se extiende sobre el
    eje X local +/- width/2. Es un componente visual, no una simulación.
    """
    if not isinstance(name, str) or not name:
        raise ValueError('name debe ser texto no vacío')
    if any(isinstance(value, bool) or not isinstance(value, (int, float)) or
           not math.isfinite(value) or value <= 0 for value in (radius, width)):
        raise ValueError('radius y width deben ser números positivos finitos')
    if width >= radius:
        raise ValueError('width debe ser menor que radius para conservar el aro')
    if isinstance(lug_count, bool) or not isinstance(lug_count, int) or not 0 <= lug_count <= 32:
        raise ValueError('lug_count debe ser un entero entre 0 y 32')
    if len(location) != 3 or any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) for v in location):
        raise ValueError('location debe contener tres números finitos')
    if any(material is not None and not isinstance(material, bpy.types.Material)
           for material in (tire_material, metal_material)):
        raise ValueError('los materiales deben ser bpy.types.Material')

    names = [name, name + '_tire', name + '_rim', name + '_hub']
    names += ['{}_lug_{:02d}'.format(name, i) for i in range(lug_count)]
    if any(bpy.data.objects.get(item) is not None for item in names):
        raise ValueError('Ya existe un objeto con nombre del ensamblaje')

    root = bpy.data.objects.new(name, None)
    bpy.context.collection.objects.link(root)
    pieces = []

    def attach(obj, material):
        obj.parent = root
        if material is not None:
            obj.data.materials.append(material)
        pieces.append(obj)
        return obj

    # El toro yace por defecto en XY; rotarlo 90° en Y coloca su eje en X.
    tire = torus(name + '_tire', radius - width / 2, width / 2,
                 major_segments=32, minor_segments=12, location=(0, 0, 0))
    tire.rotation_euler.y = math.pi / 2
    attach(tire, tire_material)
    rim_minor = min(width * 0.14, radius * 0.09)
    rim = torus(name + '_rim', radius * 0.57, rim_minor,
                major_segments=32, minor_segments=8, location=(width * 0.25, 0, 0))
    rim.rotation_euler.y = math.pi / 2
    attach(rim, metal_material)
    attach(cylinder(name + '_hub', radius=radius * 0.27, depth=width * 0.45,
                    vertices=16, location=(width * 0.18, 0, 0),
                    rotation=(0, math.pi / 2, 0)), metal_material)
    for index in range(lug_count):
        angle = 2 * math.pi * index / lug_count
        bolt_circle = radius * 0.39
        attach(cylinder('{}_lug_{:02d}'.format(name, index), radius=radius * 0.035,
                        depth=width * 0.07, vertices=8,
                        location=(width * 0.46, math.sin(angle) * bolt_circle,
                                  math.cos(angle) * bolt_circle),
                        rotation=(0, math.pi / 2, 0)), metal_material)
    root.location = location
    bpy.context.view_layer.update()
    return root, pieces


def rolling_platform(name, wheelbase=2.4, track=1.6, wheel_radius=0.45,
                     wheel_width=0.28, axle_count=2, deck_width=1.25,
                     deck_length=3.0, deck_thickness=0.12, frame_height=0.16,
                     lug_count=6, tire_material=None, metal_material=None,
                     frame_material=None, location=(0, 0, 0)):
    """Construye una plataforma rodante modular de dos a cuatro ejes.

    El largo sigue el eje local Y, el ancho/ejes el eje X y Z es vertical. El
    origen queda en el centro de la plataforma, con los neumáticos apoyados
    sobre Z=0 antes de aplicar `location`. Devuelve una raíz Empty y todos los
    componentes editables. Es una base visual para carritos/remolques, no una
    suspensión ni un vehículo con física.
    """
    if not isinstance(name, str) or not name:
        raise ValueError('name debe ser texto no vacío')
    positive = (wheelbase, track, wheel_radius, wheel_width, deck_width,
                deck_length, deck_thickness, frame_height)
    if any(isinstance(value, bool) or not isinstance(value, (int, float)) or
           not math.isfinite(value) or value <= 0 for value in positive):
        raise ValueError('las dimensiones deben ser números positivos y finitos')
    if isinstance(axle_count, bool) or not isinstance(axle_count, int) or not 2 <= axle_count <= 4:
        raise ValueError('axle_count debe ser un entero entre 2 y 4')
    if isinstance(lug_count, bool) or not isinstance(lug_count, int) or not 0 <= lug_count <= 32:
        raise ValueError('lug_count debe ser un entero entre 0 y 32')
    if not isinstance(location, (tuple, list)) or len(location) != 3 or any(
            isinstance(value, bool) or not isinstance(value, (int, float)) or
            not math.isfinite(value) for value in location):
        raise ValueError('location debe contener tres números finitos')
    if any(material is not None and not isinstance(material, bpy.types.Material)
           for material in (tire_material, metal_material, frame_material)):
        raise ValueError('los materiales deben ser bpy.types.Material')
    if wheel_width >= wheel_radius:
        raise ValueError('wheel_width debe ser menor que wheel_radius')
    if track <= wheel_width * 2.0:
        raise ValueError('track debe dejar espacio interior entre las ruedas')
    axle_spacing = wheelbase / (axle_count - 1)
    if axle_spacing <= wheel_radius * 2.05:
        raise ValueError('wheelbase no deja separación suficiente entre ejes')
    if deck_width > track + wheel_width or deck_length < wheelbase:
        raise ValueError('la plataforma debe cubrir el wheelbase y caber sobre la vía')

    frame_width = track - wheel_width * 2.2
    rail_width = min(frame_height, (track - frame_width - wheel_width) * 0.8)
    if frame_width <= 0 or rail_width <= 0:
        raise ValueError('track no deja espacio para las ruedas y el bastidor')
    names = [name, name + '_deck']
    names += ['{}_frame_rail_{}'.format(name, side) for side in ('left', 'right')]
    names += ['{}_crossmember_{:02d}'.format(name, index) for index in range(axle_count)]
    names += ['{}_axle_{:02d}'.format(name, index) for index in range(axle_count)]
    for index in range(axle_count):
        for side in ('left', 'right'):
            wheel_name = '{}_wheel_{:02d}_{}'.format(name, index, side)
            names += [wheel_name, wheel_name + '_tire', wheel_name + '_rim', wheel_name + '_hub']
            names += ['{}_lug_{:02d}'.format(wheel_name, lug) for lug in range(lug_count)]
    if any(bpy.data.objects.get(item) is not None for item in names):
        raise ValueError('Ya existe un objeto con nombre de la plataforma')

    root = bpy.data.objects.new(name, None)
    bpy.context.collection.objects.link(root)
    root.location = location
    components = []

    def attach(obj, offset):
        obj.parent = root
        obj.location = offset
        components.append(obj)
        return obj

    deck_z = wheel_radius * 2 + frame_height + deck_thickness / 2
    deck = attach(box(name + '_deck', (deck_width, deck_length, deck_thickness),
                      (0, 0, deck_z)), (0, 0, deck_z))
    if frame_material is not None:
        deck.data.materials.append(frame_material)
    rail_z = wheel_radius * 2 + frame_height / 2
    for side, sign in (('left', -1), ('right', 1)):
        rail = box('{}_frame_rail_{}'.format(name, side),
                   (rail_width, wheelbase + frame_height, frame_height),
                   (sign * frame_width / 2, 0, rail_z))
        attach(rail, (sign * frame_width / 2, 0, rail_z))
        if frame_material is not None:
            rail.data.materials.append(frame_material)

    axle_positions = [(-wheelbase / 2 + index * axle_spacing)
                      for index in range(axle_count)]
    for index, y in enumerate(axle_positions):
        crossmember = box('{}_crossmember_{:02d}'.format(name, index),
                          (frame_width, rail_width, frame_height),
                          (0, y, rail_z))
        attach(crossmember, (0, y, rail_z))
        if frame_material is not None:
            crossmember.data.materials.append(frame_material)
        axle_name = '{}_axle_{:02d}'.format(name, index)
        axle = cylinder(axle_name, radius=wheel_radius * 0.11,
                        depth=track - wheel_width, vertices=12,
                        location=(0, y, wheel_radius), rotation=(0, math.pi / 2, 0))
        attach(axle, (0, y, wheel_radius))
        if metal_material is not None:
            axle.data.materials.append(metal_material)
        for side, sign in (('left', -1), ('right', 1)):
            wheel_name = '{}_wheel_{:02d}_{}'.format(name, index, side)
            wheel_root, wheel_parts = wheel_assembly(
                wheel_name, radius=wheel_radius, width=wheel_width,
                lug_count=lug_count, tire_material=tire_material,
                metal_material=metal_material,
                location=(location[0] + sign * track / 2,
                          location[1] + y, location[2] + wheel_radius))
            wheel_root.parent = root
            wheel_root.location = (sign * track / 2, y, wheel_radius)
            components.append(wheel_root)
            components.extend(wheel_parts)

    root['vehicle_component'] = 'rolling_platform'
    root['axle_count'] = axle_count
    root['wheelbase'] = wheelbase
    root['track'] = track
    root['wheel_radius'] = wheel_radius
    root['deck_dimensions'] = json.dumps([deck_width, deck_length, deck_thickness])
    bpy.context.view_layer.update()
    return root, components


def wheelbarrow(name, width=0.72, length=1.55, height=0.68,
                wheel_radius=0.2, wheel_width=0.14, tray_length=0.7,
                tray_depth=0.25, tray_wall=0.025, tray_width=None,
                frame_section=0.04, lug_count=6, palette=None,
                location=(0, 0, 0)):
    """Genera una carretilla de una rueda, editable y escalable.

    El largo sigue Y: rueda en -Y/frente y agarres en +Y/parte trasera; Z=0
    es el suelo. La caja trapezoidal queda abierta arriba. Rueda, caja, tubos,
    patas y mangos son piezas semánticas separadas. El pivote del wheel root
    está en el eje local X de la rueda. Es blockout visual; no simula carga,
    equilibrio, colisiones ni juntas físicas.
    """
    if not isinstance(name, str) or not name:
        raise ValueError('name debe ser texto no vacío')
    dimensions = (width, length, height, wheel_radius, wheel_width,
                  tray_length, tray_depth, tray_wall, frame_section)
    if any(isinstance(value, bool) or not isinstance(value, (int, float)) or
           not math.isfinite(value) or value <= 0 for value in dimensions):
        raise ValueError('Las dimensiones deben ser positivas y finitas')
    if isinstance(lug_count, bool) or not isinstance(lug_count, int) or not 0 <= lug_count <= 32:
        raise ValueError('lug_count debe ser un entero entre 0 y 32')
    if (not isinstance(location, (tuple, list)) or len(location) != 3 or
            any(isinstance(value, bool) or not isinstance(value, (int, float)) or
                not math.isfinite(value) for value in location)):
        raise ValueError('location debe contener tres números finitos')
    if palette is None:
        palette = {}
    if not isinstance(palette, dict):
        raise ValueError('palette debe ser un diccionario de colores')
    palette_values = {
        'charcoal': palette.get('charcoal', '#29313A'),
        'steel_blue': palette.get('steel_blue', '#6B8CA8'),
        'industrial_yellow': palette.get('industrial_yellow', '#FFBE32'),
    }
    linear_colors = {key: hex_to_linear_rgba(value)
                     for key, value in palette_values.items()}

    if tray_width is None:
        tray_width = width - tray_wall * 2
    if (isinstance(tray_width, bool) or not isinstance(tray_width, (int, float)) or
            not math.isfinite(tray_width) or tray_width <= 0):
        raise ValueError('tray_width debe ser positivo y finito')
    if wheel_width >= wheel_radius:
        raise ValueError('wheel_width debe ser menor que wheel_radius')
    if wheel_radius * 2 >= height - tray_depth:
        raise ValueError('La rueda no deja espacio vertical para el fondo de la caja')
    if tray_width + 2 * tray_wall > width + 1e-9:
        raise ValueError('tray_width y paredes exceden el ancho total')
    if tray_depth >= height * 0.65 or tray_wall >= min(tray_width, tray_depth) * 0.2:
        raise ValueError('La profundidad o pared de la caja es desproporcionada')
    if frame_section >= min(width, height) * 0.15:
        raise ValueError('frame_section es demasiado grande para la carretilla')
    if wheel_radius * 2 >= length * 0.45:
        raise ValueError('La rueda ocupa demasiado largo')

    wheel_y = -length / 2 + wheel_radius
    wheel_rear = wheel_y + wheel_radius
    tray_front = wheel_rear + max(0.05, frame_section * 1.5)
    tray_back = tray_front + tray_length
    grip_length = max(0.12, frame_section * 3)
    grip_start = length / 2 - grip_length
    if tray_length >= length * 0.7 or tray_back > grip_start - 0.08:
        raise ValueError('La caja debe dejar espacio para la rueda y mangos traseros')
    tray_bottom = height - tray_depth
    tray_center_y = (tray_front + tray_back) / 2
    bottom_width = tray_width * 0.58
    top_z = height
    floor_thickness = min(tray_wall, frame_section * 0.75)
    frame_z = max(wheel_radius + frame_section * 0.75,
                  tray_bottom - tray_depth * 0.65)
    grip_z = max(wheel_radius + frame_section, tray_bottom - frame_section * 1.5)
    leg_y = tray_center_y + tray_length * 0.22
    handle_spacing = min(width * 0.68, tray_width * 0.78)
    frame_spacing = min(width * 0.66, tray_width * 0.76)

    wheel_name = name + '_wheel'
    names = [name, wheel_name, wheel_name + '_tire', wheel_name + '_rim',
             wheel_name + '_hub', name + '_wheel_pivot', name + '_axle',
             name + '_tray_floor', name + '_tray_side_left',
             name + '_tray_side_right', name + '_tray_front',
             name + '_tray_rear', name + '_tray_rim_left',
             name + '_tray_rim_right', name + '_tray_rim_front',
             name + '_tray_rim_rear', name + '_frame_crossbar',
             name + '_tray_riser_left', name + '_tray_riser_right',
             name + '_support_leg_left', name + '_support_leg_right',
             name + '_support_foot_left', name + '_support_foot_right',
             name + '_handle_left', name + '_handle_right',
             name + '_handle_grip_left', name + '_handle_grip_right',
             name + '_load_center', name + '_grip_anchor_left',
             name + '_grip_anchor_right']
    names += ['{}_frame_rail_{}'.format(name, side) for side in ('left', 'right')]
    names += ['{}_tray_riser_{}'.format(name, side) for side in ('left', 'right')]
    names += ['{}_wheel_lug_{:02d}'.format(wheel_name, index) for index in range(lug_count)]
    if any(bpy.data.objects.get(item) is not None for item in names):
        raise ValueError('Ya existe un objeto con nombre de la carretilla')
    material_names = [name + '_mat_' + role for role in
                      ('tire', 'steel', 'tray', 'grip')]
    if any(bpy.data.materials.get(item) is not None for item in material_names):
        raise ValueError('Ya existe un material con nombre de la carretilla')

    materials = {
        'tire': material(material_names[0], linear_colors['charcoal'], 0.94),
        'steel': material(material_names[1], linear_colors['steel_blue'], 0.42, 0.55),
        'tray': material(material_names[2], linear_colors['industrial_yellow'], 0.58),
        'grip': material(material_names[3], linear_colors['charcoal'], 0.82),
    }
    root = bpy.data.objects.new(name, None)
    bpy.context.collection.objects.link(root)
    root.location = location
    root['vehicle_component'] = 'wheelbarrow'
    root['front_direction'] = '-Y'
    root['vehicle_front'] = '-Y'
    root['wheel_radius'] = wheel_radius
    root['wheel_axis_local'] = '+X'
    root['load_tray_open_top'] = True
    root['dimensions_m'] = json.dumps([width, length, height])
    components = []

    def attach(obj, parent=root):
        parent_keep_world(obj, parent)
        components.append(obj)
        return obj

    origin = Vector(location)

    def world(local):
        return origin + Vector(local)

    def add_box(identifier, dims, local, mat, bevel=0.0):
        obj = (rounded_box(identifier, dims, radius=bevel, segments=2,
                           location=world(local)) if bevel else
               box(identifier, dims, location=world(local)))
        obj.data.materials.append(mat)
        return attach(obj)

    def add_beam(identifier, start, end, section, mat):
        first, last = world(start), world(end)
        vector = last - first
        if vector.length <= 1e-8:
            raise ValueError('Una viga de la carretilla tiene longitud cero')
        obj = box(identifier, (section, vector.length, section),
                  location=(first + last) / 2, bevel=section * 0.16)
        obj.rotation_mode = 'QUATERNION'
        obj.rotation_quaternion = Vector((0, 1, 0)).rotation_difference(vector.normalized())
        obj.data.materials.append(mat)
        return attach(obj)

    wheel_root, wheel_parts = wheel_assembly(
        wheel_name, radius=wheel_radius, width=wheel_width,
        lug_count=lug_count, tire_material=materials['tire'],
        metal_material=materials['steel'],
        location=world((0, wheel_y, wheel_radius)))
    attach(wheel_root)
    components.extend(wheel_parts)
    wheel_root['component_role'] = 'wheel'
    wheel_pivot = anchor(wheel_root, name + '_wheel_pivot')
    wheel_pivot.rotation_euler.y = math.pi / 2
    components.append(wheel_pivot)

    axle = cylinder(name + '_axle', radius=frame_section * 0.2,
                    depth=width * 0.72, vertices=12,
                    location=world((0, wheel_y, wheel_radius)),
                    rotation=(0, math.pi / 2, 0))
    axle.data.materials.append(materials['steel'])
    attach(axle)

    floor = add_box(name + '_tray_floor',
                    (bottom_width, tray_length, floor_thickness),
                    (0, tray_center_y, tray_bottom + floor_thickness / 2),
                    materials['tray'], bevel=floor_thickness * 0.12)
    floor['component_role'] = 'load_tray_floor'
    side_outline_right = [
        (tray_bottom, bottom_width / 2 - tray_wall),
        (tray_bottom, bottom_width / 2),
        (top_z, tray_width / 2 + tray_wall),
        (top_z, tray_width / 2),
    ]
    side_outline_left = [
        (tray_bottom, -bottom_width / 2),
        (tray_bottom, -bottom_width / 2 + tray_wall),
        (top_z, -tray_width / 2 + tray_wall),
        (top_z, -tray_width / 2 - tray_wall),
    ]
    for side, outline in (('left', side_outline_left), ('right', side_outline_right)):
        panel = extruded_polygon(name + '_tray_side_' + side, outline,
                                 tray_length, axis='Y',
                                 location=world((0, tray_front, 0)))
        panel.data.materials.append(materials['tray'])
        panel['component_role'] = 'load_tray_side'
        attach(panel)

    panel_height = tray_depth - floor_thickness
    panel_center_z = tray_bottom + floor_thickness + panel_height / 2
    panel_width = tray_width + tray_wall * 2
    add_box(name + '_tray_front', (panel_width, tray_wall, panel_height),
            (0, tray_front + tray_wall / 2, panel_center_z),
            materials['tray'], bevel=tray_wall * 0.12)
    add_box(name + '_tray_rear', (panel_width, tray_wall, panel_height),
            (0, tray_back - tray_wall / 2, panel_center_z),
            materials['tray'], bevel=tray_wall * 0.12)
    rim_height = frame_section * 0.55
    rim_z = top_z - rim_height / 2
    for side, sign in (('left', -1), ('right', 1)):
        add_box(name + '_tray_rim_' + side,
                (tray_wall, tray_length, rim_height),
                (sign * (tray_width / 2 + tray_wall / 2), tray_center_y, rim_z),
                materials['steel'], bevel=rim_height * 0.16)
    add_box(name + '_tray_rim_front', (panel_width, tray_wall, rim_height),
            (0, tray_front + tray_wall / 2, rim_z),
            materials['steel'], bevel=rim_height * 0.16)
    add_box(name + '_tray_rim_rear', (panel_width, tray_wall, rim_height),
            (0, tray_back - tray_wall / 2, rim_z),
            materials['steel'], bevel=rim_height * 0.16)

    for side, sign in (('left', -1), ('right', 1)):
        x = sign * frame_spacing / 2
        add_beam(name + '_frame_rail_' + side,
                 (x, wheel_y, wheel_radius * 0.92),
                 (x, grip_start - grip_length * 0.25, grip_z),
                 frame_section, materials['steel'])
        riser_height = max(frame_section, tray_bottom - frame_z)
        riser = add_box(name + '_tray_riser_' + side,
                        (frame_section, frame_section * 1.5, riser_height),
                        (x, tray_center_y, frame_z + riser_height / 2),
                        materials['steel'], bevel=frame_section * 0.12)
        riser['component_role'] = 'tray_support'
        leg_top = (sign * handle_spacing / 2, leg_y - 0.1, frame_z)
        leg_bottom = (sign * min(width * 0.34, tray_width * 0.42),
                      leg_y + 0.08, frame_section * 0.65)
        add_beam(name + '_support_leg_' + side, leg_top, leg_bottom,
                 frame_section, materials['steel'])
        add_box(name + '_support_foot_' + side,
                (frame_section * 2.8, frame_section * 3.6, frame_section * 0.7),
                (leg_bottom[0], leg_bottom[1], frame_section * 0.35),
                materials['grip'], bevel=frame_section * 0.12)
        handle_start = (sign * handle_spacing / 2, tray_back - tray_wall,
                        max(frame_z, tray_bottom - frame_section * 2))
        handle_end = (sign * handle_spacing / 2,
                      grip_start + grip_length * 0.15, grip_z)
        handle = add_beam(name + '_handle_' + side, handle_start, handle_end,
                          frame_section * 0.78, materials['steel'])
        handle['component_role'] = 'handle'
        grip = add_box(name + '_handle_grip_' + side,
                       (frame_section * 1.7, grip_length, frame_section * 1.7),
                       (sign * handle_spacing / 2, length / 2 - grip_length / 2, grip_z),
                       materials['grip'], bevel=frame_section * 0.45)
        grip['component_role'] = 'hand_grip'

    add_box(name + '_frame_crossbar',
            (frame_spacing, frame_section, frame_section),
            (0, wheel_y + (tray_front - wheel_y) * 0.55, wheel_radius),
            materials['steel'], bevel=frame_section * 0.16)
    components.append(anchor(root, name + '_load_center',
                             (0, tray_center_y, tray_bottom + tray_depth * 0.55)))
    components.append(anchor(root, name + '_grip_anchor_left',
                             (-handle_spacing / 2, length / 2, grip_z)))
    components.append(anchor(root, name + '_grip_anchor_right',
                             (handle_spacing / 2, length / 2, grip_z)))
    root['tray_length'] = tray_length
    root['tray_width'] = tray_width
    root['tray_depth'] = tray_depth
    root['frame_section'] = frame_section
    root['lug_count'] = lug_count
    bpy.context.view_layer.update()
    return root, components


def road_junction(name, arms, thickness=0.2, material=None, location=(0, 0, 0)):
    """Construye una plataforma vial convexa que conecta tres o más carreteras.

    Cada brazo declara `direction` XY desde el centro, `width` y `reach`. El
    centro del extremo de cada carretera está a `reach` sobre su dirección;
    sus dos esquinas de boca quedan sobre el contorno de la plataforma. Todos
    los accesos deben estar a la misma elevación (Z de `location`). El resultado
    es un shell cerrado; no crea señalización ni una colisión de Roblox.
    """
    if not isinstance(name, str) or not name:
        raise ValueError('name debe ser texto no vacío')
    if not isinstance(arms, (list, tuple)) or not 3 <= len(arms) <= 8:
        raise ValueError('arms debe contener entre 3 y 8 accesos')
    if isinstance(thickness, bool) or not isinstance(thickness, (int, float)) or not math.isfinite(thickness) or thickness <= 0:
        raise ValueError('thickness debe ser positivo y finito')
    if (not isinstance(location, (list, tuple)) or len(location) != 3 or
            any(isinstance(value, bool) or not isinstance(value, (int, float)) or
                not math.isfinite(value) for value in location)):
        raise ValueError('location debe contener tres números finitos')
    if material is not None and not isinstance(material, bpy.types.Material):
        raise ValueError('material debe ser bpy.types.Material')
    if bpy.data.objects.get(name) is not None or bpy.data.meshes.get(name) is not None:
        raise ValueError('Ya existe un objeto o malla con ese nombre')

    normalized = []
    mouths = []
    for index, arm in enumerate(arms):
        if not isinstance(arm, dict):
            raise ValueError('Cada acceso debe declarar direction, width y reach')
        direction = arm.get('direction')
        width, reach = arm.get('width'), arm.get('reach')
        if (not isinstance(direction, (list, tuple)) or len(direction) != 2 or
                any(isinstance(value, bool) or not isinstance(value, (int, float)) or
                    not math.isfinite(value) for value in direction)):
            raise ValueError('direction de cada acceso debe contener dos números finitos')
        if any(isinstance(value, bool) or not isinstance(value, (int, float)) or
               not math.isfinite(value) or value <= 0 for value in (width, reach)):
            raise ValueError('width y reach de cada acceso deben ser positivos y finitos')
        length = math.hypot(direction[0], direction[1])
        if length <= 1e-9:
            raise ValueError('direction no puede ser cero')
        unit = (direction[0] / length, direction[1] / length)
        normalized.append((unit, float(width), float(reach)))
        center = (unit[0] * reach, unit[1] * reach)
        normal = (-unit[1], unit[0])
        half = width / 2
        mouths.append(((center[0] + normal[0] * half, center[1] + normal[1] * half),
                       (center[0] - normal[0] * half, center[1] - normal[1] * half)))

    for first in range(len(normalized)):
        for second in range(first + 1, len(normalized)):
            dot = (normalized[first][0][0] * normalized[second][0][0] +
                   normalized[first][0][1] * normalized[second][0][1])
            if dot > math.cos(math.radians(12)):
                raise ValueError('Los accesos deben tener direcciones distintas, separadas al menos 12°')

    points = sorted(set(point for mouth in mouths for point in mouth))
    scale = max([1.0] + [abs(value) for point in points for value in point])
    epsilon = scale * 1e-10

    def cross(origin, first, second):
        return ((first[0] - origin[0]) * (second[1] - origin[1]) -
                (first[1] - origin[1]) * (second[0] - origin[0]))

    lower, upper = [], []
    for point in points:
        while len(lower) >= 2 and cross(lower[-2], lower[-1], point) <= epsilon:
            lower.pop()
        lower.append(point)
    for point in reversed(points):
        while len(upper) >= 2 and cross(upper[-2], upper[-1], point) <= epsilon:
            upper.pop()
        upper.append(point)
    outline = lower[:-1] + upper[:-1]
    if len(outline) < 3:
        raise ValueError('Los accesos no encierran una plataforma vial')
    for mouth in mouths:
        for point in mouth:
            clearance = min(_point_segment_distance(point[0], point[1],
                              outline[index], outline[(index + 1) % len(outline)])
                            for index in range(len(outline)))
            if clearance > epsilon * 10:
                raise ValueError('La boca de un acceso queda dentro del contorno y no conectaría con la plataforma')

    junction = extruded_polygon(name, outline, thickness, axis='Z',
                                location=(location[0], location[1], location[2] - thickness))
    if material is not None:
        junction.data.materials.append(material)
    junction['arm_count'] = len(normalized)
    junction['junction_thickness'] = thickness
    junction['junction_outline'] = json.dumps(outline, separators=(',', ':'))
    junction['arm_contract'] = json.dumps([
        {'direction': list(direction), 'width': width, 'reach': reach}
        for direction, width, reach in normalized], separators=(',', ':'))
    return junction, [junction]


def road_ribbon(name, points, width=6.0, thickness=0.2, max_slope_degrees=35.0,
                miter_limit=4.0, material=None, centerline_material=None,
                centerline_width=0.12, marking_lift=0.005, location=(0, 0, 0)):
    """Construye una carretera sólida de ancho constante sobre una polilínea 3D.

    Los puntos describen el centro del pavimento y aceptan XY o XYZ. El mesh
    tiene superficie, laterales, base y tapas; los giros usan un miter limitado.
    Rechaza segmentos verticales, pendientes excesivas y cruces en planta que
    necesitarían una intersección/junction explícita. Devuelve la carretera y
    sus piezas; `centerline_material` agrega una línea continua como mesh hijo.
    No genera bermas, marcas discontinuas ni colisión del motor.
    """
    if not isinstance(name, str) or not name:
        raise ValueError('name debe ser texto no vacío')
    for value, label in ((width, 'width'), (thickness, 'thickness')):
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value <= 0:
            raise ValueError(label + ' debe ser positivo y finito')
    if (isinstance(max_slope_degrees, bool) or
            not isinstance(max_slope_degrees, (int, float)) or
            not math.isfinite(max_slope_degrees) or not 0 <= max_slope_degrees < 89):
        raise ValueError('max_slope_degrees debe estar entre 0 y 89 grados')
    if (isinstance(miter_limit, bool) or not isinstance(miter_limit, (int, float)) or
            not math.isfinite(miter_limit) or miter_limit < 1 or miter_limit > 10):
        raise ValueError('miter_limit debe estar entre 1 y 10')
    if (isinstance(centerline_width, bool) or not isinstance(centerline_width, (int, float)) or
            not math.isfinite(centerline_width) or centerline_width <= 0 or
            (centerline_material is not None and centerline_width >= width * 0.25)):
        raise ValueError('centerline_width debe ser positivo y, con material, menor que una cuarta parte de width')
    if (isinstance(marking_lift, bool) or not isinstance(marking_lift, (int, float)) or
            not math.isfinite(marking_lift) or marking_lift <= 0 or marking_lift > thickness * 0.1):
        raise ValueError('marking_lift debe ser positivo y no superar 10% del grosor de carretera')
    if (not isinstance(location, (tuple, list)) or len(location) != 3 or
            any(isinstance(value, bool) or not isinstance(value, (int, float)) or
                not math.isfinite(value) for value in location)):
        raise ValueError('location debe contener tres números finitos')
    if any(item is not None and not isinstance(item, bpy.types.Material)
           for item in (material, centerline_material)):
        raise ValueError('materiales de carretera deben ser bpy.types.Material')
    try:
        path = [tuple(point) for point in points]
    except (TypeError, ValueError):
        raise ValueError('points debe contener entre 2 y 256 puntos XY o XYZ')
    if not 2 <= len(path) <= 256:
        raise ValueError('points debe contener entre 2 y 256 puntos')
    normalized = []
    for point in path:
        if (len(point) not in (2, 3) or
                any(isinstance(value, bool) or not isinstance(value, (int, float)) or
                    not math.isfinite(value) for value in point)):
            raise ValueError('Cada punto debe tener dos o tres coordenadas finitas')
        normalized.append((float(point[0]), float(point[1]),
                           float(point[2]) if len(point) == 3 else 0.0))
    if (bpy.data.objects.get(name) is not None or
            bpy.data.meshes.get(name) is not None or
            bpy.data.objects.get(name + '_surface') is not None or
            (centerline_material is not None and
             (bpy.data.objects.get(name + '_centerline_marking') is not None or
              bpy.data.meshes.get(name + '_centerline_marking') is not None))):
        raise ValueError('Ya existe un objeto o malla con ese nombre')

    epsilon = max(width, 1.0) * 1e-8
    directions = []
    centerline_length = 0.0
    max_slope = 0.0
    for first, second in zip(normalized, normalized[1:]):
        dx, dy, dz = (second[axis] - first[axis] for axis in range(3))
        horizontal = math.hypot(dx, dy)
        if horizontal <= epsilon:
            raise ValueError('Los segmentos deben tener longitud horizontal positiva')
        slope = math.degrees(math.atan2(abs(dz), horizontal))
        if slope > max_slope_degrees + 1e-9:
            raise ValueError('La pendiente de ruta excede max_slope_degrees: {:.4g}°'.format(slope))
        max_slope = max(max_slope, slope)
        centerline_length += math.sqrt(horizontal * horizontal + dz * dz)
        directions.append((dx / horizontal, dy / horizontal))

    for first_index in range(len(normalized) - 1):
        for second_index in range(first_index + 2, len(normalized) - 1):
            a, b = normalized[first_index], normalized[first_index + 1]
            c, d = normalized[second_index], normalized[second_index + 1]
            if _segments_intersect(a[:2], b[:2], c[:2], d[:2], epsilon):
                raise ValueError('La ruta se cruza en planta; modela el cruce como junction separado')

    half_width = width / 2
    stations = []
    for index, point in enumerate(normalized):
        if index == 0:
            normal = (-directions[0][1], directions[0][0])
            scale = half_width
        elif index == len(normalized) - 1:
            normal = (-directions[-1][1], directions[-1][0])
            scale = half_width
        else:
            incoming = (-directions[index - 1][1], directions[index - 1][0])
            outgoing = (-directions[index][1], directions[index][0])
            miter = (incoming[0] + outgoing[0], incoming[1] + outgoing[1])
            magnitude = math.hypot(*miter)
            if magnitude <= 1e-8:
                raise ValueError('La ruta no puede invertir dirección en una estación')
            normal = (miter[0] / magnitude, miter[1] / magnitude)
            projection = normal[0] * outgoing[0] + normal[1] * outgoing[1]
            if projection <= 1e-8:
                raise ValueError('Giro inválido para una carretera con miter')
            scale = half_width / projection
            if scale > half_width * miter_limit:
                raise ValueError('Giro demasiado cerrado para miter_limit; añade puntos de transición')
        stations.append((point, normal, scale))

    vertices = []
    for point, normal, scale in stations:
        ox, oy = normal[0] * scale, normal[1] * scale
        left = (point[0] + ox, point[1] + oy, point[2])
        right = (point[0] - ox, point[1] - oy, point[2])
        vertices.extend((left, right,
                         (left[0], left[1], left[2] - thickness),
                         (right[0], right[1], right[2] - thickness)))
    faces = []
    for index in range(len(stations) - 1):
        current, following = index * 4, (index + 1) * 4
        faces.extend(((current, current + 1, following + 1, following),
                      (current + 2, following + 2, following + 3, current + 3),
                      (current, following, following + 2, current + 2),
                      (current + 1, current + 3, following + 3, following + 1)))
    faces.extend(((0, 2, 3, 1),
                  ((len(stations) - 1) * 4,
                   (len(stations) - 1) * 4 + 1,
                   (len(stations) - 1) * 4 + 3,
                   (len(stations) - 1) * 4 + 2)))
    area_epsilon = max(width, thickness, 1.0) ** 2 * 1e-12
    for face in faces:
        origin = Vector(vertices[face[0]])
        for index in range(1, len(face) - 1):
            first = Vector(vertices[face[index]]) - origin
            second = Vector(vertices[face[index + 1]]) - origin
            if first.cross(second).length <= area_epsilon:
                raise ValueError('La ruta produce una cara degenerada; aumenta el radio del giro o acorta el ancho')
    marking_vertices, marking_faces = [], []
    if centerline_material is not None:
        for point, normal, scale in stations:
            marking_scale = scale * centerline_width / width
            ox, oy = normal[0] * marking_scale, normal[1] * marking_scale
            left = (point[0] + ox, point[1] + oy, point[2])
            right = (point[0] - ox, point[1] - oy, point[2])
            marking_vertices.extend(((left[0], left[1], left[2] + marking_lift),
                                     (right[0], right[1], right[2] + marking_lift),
                                     left, right))
        for index in range(len(stations) - 1):
            current, following = index * 4, (index + 1) * 4
            marking_faces.extend(((current, current + 1, following + 1, following),
                                  (current + 2, following + 2, following + 3, current + 3),
                                  (current, following, following + 2, current + 2),
                                  (current + 1, current + 3, following + 3, following + 1)))
        marking_faces.extend(((0, 2, 3, 1),
                              ((len(stations) - 1) * 4,
                               (len(stations) - 1) * 4 + 1,
                               (len(stations) - 1) * 4 + 3,
                               (len(stations) - 1) * 4 + 2)))
        for face in marking_faces:
            origin = Vector(marking_vertices[face[0]])
            for index in range(1, len(face) - 1):
                first = Vector(marking_vertices[face[index]]) - origin
                second = Vector(marking_vertices[face[index + 1]]) - origin
                if first.cross(second).length <= area_epsilon:
                    raise ValueError('La línea central produce una cara degenerada')
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(vertices, [], faces)
    mesh.update()
    road = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(road)
    road.location = location
    if material is not None:
        mesh.materials.append(material)
    road['road_width'] = width
    road['road_thickness'] = thickness
    road['centerline_length'] = centerline_length
    road['max_slope_degrees'] = max_slope
    road['station_count'] = len(normalized)
    road['has_centerline_marking'] = centerline_material is not None
    components = [road]
    if centerline_material is not None:
        marking_mesh = bpy.data.meshes.new(name + '_centerline_marking')
        marking_mesh.from_pydata(marking_vertices, [], marking_faces)
        marking_mesh.update()
        marking = bpy.data.objects.new(name + '_centerline_marking', marking_mesh)
        bpy.context.collection.objects.link(marking)
        marking.parent = road
        marking_mesh.materials.append(centerline_material)
        marking['marking_width'] = centerline_width
        marking['marking_lift'] = marking_lift
        road['has_centerline_marking'] = True
        components.append(marking)
    else:
        road['has_centerline_marking'] = False
    return road, components


def pipe_run(name, points=None, radius=0.08, vertices=12, joint_spheres=True,
             material=None, location=(0, 0, 0)):
    """Genera un conducto por tramos rectos entre puntos 3D consecutivos.

    Cada tramo queda como cilindro independiente orientado entre sus puntos;
    las uniones internas opcionales son esferas del mismo radio. El origen de
    la raíz corresponde al primer punto y toda la ruta se expresa localmente.
    Útil para tuberías, conductos, cableado rígido y barandales segmentados.
    """
    if not isinstance(name, str) or not name:
        raise ValueError('name debe ser texto no vacío')
    if isinstance(radius, bool) or not isinstance(radius, (int, float)) or not math.isfinite(radius) or radius <= 0:
        raise ValueError('radius debe ser positivo y finito')
    if isinstance(vertices, bool) or not isinstance(vertices, int) or not 6 <= vertices <= 128:
        raise ValueError('vertices debe ser un entero entre 6 y 128')
    if not isinstance(joint_spheres, bool):
        raise ValueError('joint_spheres debe ser booleano')
    if len(location) != 3 or any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) for v in location):
        raise ValueError('location debe contener tres números finitos')
    if material is not None and not isinstance(material, bpy.types.Material):
        raise ValueError('material debe ser bpy.types.Material')
    try:
        coordinates = [tuple(point) for point in points]
    except (TypeError, ValueError):
        raise ValueError('points debe contener al menos dos puntos 3D')
    if len(coordinates) < 2 or any(len(point) != 3 for point in coordinates):
        raise ValueError('points debe contener al menos dos puntos 3D')
    if len(coordinates) > 256:
        raise ValueError('points admite hasta 256 puntos por ruta')
    if any(isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value)
           for point in coordinates for value in point):
        raise ValueError('points requiere coordenadas finitas')
    vectors = [Vector(point) for point in coordinates]
    if any((vectors[i + 1] - vectors[i]).length <= 1e-10 for i in range(len(vectors) - 1)):
        raise ValueError('points contiene segmentos de longitud nula')

    segment_names = ['{}_segment_{:03d}'.format(name, i) for i in range(len(vectors) - 1)]
    joint_names = (['{}_joint_{:03d}'.format(name, i) for i in range(1, len(vectors) - 1)]
                   if joint_spheres else [])
    names = [name] + segment_names + joint_names
    if any(bpy.data.objects.get(item) is not None for item in names):
        raise ValueError('Ya existe un objeto con nombre del conducto')

    root = bpy.data.objects.new(name, None)
    bpy.context.collection.objects.link(root)
    pieces = []

    def attach(obj):
        obj.parent = root
        if material is not None:
            obj.data.materials.append(material)
        pieces.append(obj)

    for index, (start, end) in enumerate(zip(vectors, vectors[1:])):
        direction = end - start
        center = (start + end) * 0.5
        segment = cylinder(segment_names[index], radius=radius, depth=direction.length,
                           vertices=vertices, location=center,
                           rotation=direction.to_track_quat('Z', 'Y').to_euler())
        attach(segment)
    if joint_spheres:
        for index, point in enumerate(vectors[1:-1], start=1):
            attach(sphere('{}_joint_{:03d}'.format(name, index), radius=radius,
                          segments=vertices, rings=max(4, vertices // 2), location=point))
    root.location = location
    bpy.context.view_layer.update()
    return root, pieces


def humanoid_rig(name, height=1.8, shoulder_width=None, hip_width=None,
                 head_radius=None, limb_radius=None, skin_material=None,
                 clothing_material=None, accent_material=None,
                 location=(0, 0, 0)):
    """Genera un blockout humanoide editable con armature poseable.

    Las dimensiones usan las unidades del proyecto; anchos y radios omitidos
    escalan según `height`. X es izquierda/derecha, la figura mira a -Y y los
    pies parten de Z=0. Torso y extremidades son mallas separadas con pesos
    rígidos a huesos semánticos. Es una base NPC, no una topología de producción,
    rig Roblox R6/R15 ni rig de retargeting listo para animación. Devuelve
    (objeto armature, piezas mesh).
    """
    if not isinstance(name, str) or not name:
        raise ValueError('name debe ser texto no vacío')
    if isinstance(height, bool) or not isinstance(height, (int, float)) or not math.isfinite(height) or height <= 0:
        raise ValueError('height debe ser positivo y finito')
    shoulder_width = height * 0.255 if shoulder_width is None else shoulder_width
    hip_width = height * 0.17 if hip_width is None else hip_width
    head_radius = height * 0.072 if head_radius is None else head_radius
    limb_radius = height * 0.035 if limb_radius is None else limb_radius
    dimensions = (shoulder_width, hip_width, head_radius, limb_radius)
    if any(isinstance(value, bool) or not isinstance(value, (int, float)) or
           not math.isfinite(value) or value <= 0 for value in dimensions):
        raise ValueError('anchos y radios deben ser positivos y finitos')
    if shoulder_width > height * 0.4 or hip_width > shoulder_width * 0.8:
        raise ValueError('proporciones de hombros/cadera fuera del rango humanoide')
    if not height * 0.04 <= head_radius <= height * 0.14:
        raise ValueError('head_radius debe estar entre 4% y 14% de height')
    if limb_radius >= min(head_radius * 0.75, hip_width * 0.28):
        raise ValueError('limb_radius es demasiado grande para cabeza o cadera')
    if (not isinstance(location, (tuple, list)) or len(location) != 3 or
            any(isinstance(value, bool) or not isinstance(value, (int, float)) or
                not math.isfinite(value) for value in location)):
        raise ValueError('location debe contener tres números finitos')
    materials = (skin_material, clothing_material, accent_material)
    if any(item is not None and not isinstance(item, bpy.types.Material)
           for item in materials):
        raise ValueError('los materiales deben ser bpy.types.Material')
    if bpy.context.mode != 'OBJECT':
        raise ValueError('humanoid_rig requiere Object Mode')

    part_names = [name + suffix for suffix in (
        '_head', '_neck', '_torso', '_pelvis', '_upper_arm_l', '_lower_arm_l',
        '_upper_arm_r', '_lower_arm_r', '_thigh_l', '_shin_l', '_foot_l',
        '_thigh_r', '_shin_r', '_foot_r')]
    armature_data_name = name + '_skeleton'
    if (bpy.data.objects.get(name) is not None or
            bpy.data.armatures.get(armature_data_name) is not None or
            any(bpy.data.objects.get(part_name) is not None for part_name in part_names)):
        raise ValueError('Ya existe un objeto del personaje con ese nombre')

    armature_data = bpy.data.armatures.new(armature_data_name)
    rig = bpy.data.objects.new(name, armature_data)
    bpy.context.collection.objects.link(rig)
    rig.location = location
    rig.show_in_front = True
    bpy.ops.object.select_all(action='DESELECT')
    rig.select_set(True)
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode='EDIT')

    shoulder_z, elbow_z, wrist_z = height * 0.77, height * 0.59, height * 0.41
    shoulder_x = shoulder_width / 2
    elbow_x, wrist_x = shoulder_x + height * 0.025, shoulder_x + height * 0.01
    hip_z, knee_z, ankle_z = height * 0.48, height * 0.265, height * 0.065
    hip_x = hip_width * 0.23
    bone_specs = {
        'root': ((0, 0, 0), (0, 0, height * 0.12), None),
        'pelvis': ((0, 0, height * 0.34), (0, 0, height * 0.51), 'root'),
        'spine': ((0, 0, height * 0.50), (0, 0, height * 0.80), 'pelvis'),
        'head': ((0, 0, height * 0.79), (0, 0, height), 'spine'),
    }
    for side, sign in (('l', -1), ('r', 1)):
        bone_specs.update({
            'upper_arm_' + side: ((sign * shoulder_x, 0, shoulder_z),
                                  (sign * elbow_x, 0, elbow_z), 'spine'),
            'lower_arm_' + side: ((sign * elbow_x, 0, elbow_z),
                                  (sign * wrist_x, 0, wrist_z), 'upper_arm_' + side),
            'thigh_' + side: ((sign * hip_x, 0, hip_z),
                              (sign * hip_x, -height * 0.005, knee_z), 'pelvis'),
            'shin_' + side: ((sign * hip_x, -height * 0.005, knee_z),
                             (sign * hip_x, -height * 0.015, ankle_z), 'thigh_' + side),
            'foot_' + side: ((sign * hip_x, -height * 0.015, ankle_z),
                             (sign * hip_x, -height * 0.16, height * 0.035), 'shin_' + side),
        })
    edit_bones = {}
    for bone_name, (head, tail, parent_name) in bone_specs.items():
        bone = armature_data.edit_bones.new(bone_name)
        bone.head = head
        bone.tail = tail
        if parent_name:
            bone.parent = edit_bones[parent_name]
        edit_bones[bone_name] = bone
    bpy.ops.object.mode_set(mode='OBJECT')

    origin = Vector(location)
    parts = []

    def attach(obj, bone_name, material):
        if material is not None:
            obj.data.materials.append(material)
        parent_keep_world(obj, rig)
        group = obj.vertex_groups.new(name=bone_name)
        if obj.data.vertices:
            group.add([vertex.index for vertex in obj.data.vertices], 1.0, 'REPLACE')
        modifier = obj.modifiers.new('CharacterArmature', 'ARMATURE')
        modifier.object = rig
        obj['rig_bone'] = bone_name
        parts.append(obj)
        return obj

    torso = rounded_box(name + '_torso',
                        (shoulder_width, height * 0.25, height * 0.30),
                        radius=height * 0.025, segments=2,
                        location=origin + Vector((0, 0, height * 0.65)))
    attach(torso, 'spine', clothing_material)
    pelvis = rounded_box(name + '_pelvis',
                         (hip_width, height * 0.22, height * 0.15),
                         radius=height * 0.018, segments=2,
                         location=origin + Vector((0, 0, height * 0.43)))
    attach(pelvis, 'pelvis', clothing_material)
    neck_bottom = height * 0.77
    neck_top = height - head_radius * 0.70
    neck = cylinder(name + '_neck', radius=head_radius * 0.42,
                    depth=neck_top - neck_bottom, vertices=12,
                    location=origin + Vector((0, 0, (neck_bottom + neck_top) / 2)))
    attach(neck, 'head', skin_material)
    head = sphere(name + '_head', radius=head_radius, segments=16, rings=10,
                  location=origin + Vector((0, 0, height - head_radius)))
    attach(head, 'head', skin_material)

    def limb(part_name, bone_name, start, end, radius, material):
        start, end = origin + Vector(start), origin + Vector(end)
        direction = end - start
        obj = cylinder(part_name, radius=radius, depth=direction.length,
                       vertices=10, location=(start + end) * 0.5,
                       rotation=direction.to_track_quat('Z', 'Y').to_euler())
        return attach(obj, bone_name, material)

    for side, sign in (('l', -1), ('r', 1)):
        shoulder = (sign * shoulder_x, 0, shoulder_z)
        elbow = (sign * elbow_x, 0, elbow_z)
        wrist = (sign * wrist_x, 0, wrist_z)
        hip = (sign * hip_x, 0, hip_z)
        knee = (sign * hip_x, -height * 0.005, knee_z)
        ankle = (sign * hip_x, -height * 0.015, ankle_z)
        toe = (sign * hip_x, -height * 0.16, height * 0.035)
        limb(name + '_upper_arm_' + side, 'upper_arm_' + side,
             shoulder, elbow, limb_radius * 1.05, clothing_material)
        limb(name + '_lower_arm_' + side, 'lower_arm_' + side,
             elbow, wrist, limb_radius * 0.82, skin_material)
        limb(name + '_thigh_' + side, 'thigh_' + side,
             hip, knee, limb_radius * 1.4, clothing_material)
        limb(name + '_shin_' + side, 'shin_' + side,
             knee, ankle, limb_radius, clothing_material)
        foot = rounded_box(name + '_foot_' + side,
                           (hip_width * 0.5, height * 0.16, height * 0.055),
                           radius=height * 0.012, segments=2,
                           location=origin + Vector((sign * hip_x,
                                                    -height * 0.075,
                                                    height * 0.035)))
        attach(foot, 'foot_' + side, accent_material or clothing_material)

    rig['character_rig'] = 'stylized_humanoid_v1'
    rig['character_height'] = height
    rig['facing'] = '-Y'
    rig['semantic_bones'] = json.dumps(list(bone_specs), separators=(',', ':'))
    bpy.context.view_layer.update()
    return rig, parts


def conveyor_module(name, length=6.0, width=1.2, belt_height=0.9, rise=0.0,
                    belt_thickness=0.1, roller_radius=0.07, roller_count=7,
                    support_count=3, rail_height=0.16, rail_width=0.08,
                    belt_material=None, frame_material=None,
                    roller_material=None, location=(0, 0, 0)):
    """Create a modular static conveyor segment with endpoints and supports.

    Length follows local Y, width X, and +Y rises by `rise`; the input belt
    endpoint is at Y=-length/2 and Z=`belt_height`. Rollers, rails, and support
    frames remain separately editable under one Empty. `input`/`output`
    anchors lie at the top belt ends. This is a visual assembly, not a moving
    belt or a physical material-handling simulation.
    """
    if not isinstance(name, str) or not name:
        raise ValueError('name debe ser texto no vacío')
    dimensions = (length, width, belt_height, belt_thickness, roller_radius,
                  rail_height, rail_width)
    if any(isinstance(value, bool) or not isinstance(value, (int, float)) or
           not math.isfinite(value) or value <= 0 for value in dimensions):
        raise ValueError('las dimensiones deben ser positivas y finitas')
    if isinstance(rise, bool) or not isinstance(rise, (int, float)) or not math.isfinite(rise):
        raise ValueError('rise debe ser finito')
    if isinstance(roller_count, bool) or not isinstance(roller_count, int) or not 3 <= roller_count <= 40:
        raise ValueError('roller_count debe ser un entero entre 3 y 40')
    if isinstance(support_count, bool) or not isinstance(support_count, int) or not 2 <= support_count <= 12:
        raise ValueError('support_count debe ser un entero entre 2 y 12')
    if (not isinstance(location, (list, tuple)) or len(location) != 3 or
            any(isinstance(value, bool) or not isinstance(value, (int, float)) or
                not math.isfinite(value) for value in location)):
        raise ValueError('location debe contener tres números finitos')
    if any(item is not None and not isinstance(item, bpy.types.Material)
           for item in (belt_material, frame_material, roller_material)):
        raise ValueError('los materiales deben ser bpy.types.Material')
    slope = math.atan2(rise, length)
    if abs(math.degrees(slope)) > 35:
        raise ValueError('la inclinación no puede superar 35 grados')
    if width <= rail_width * 2 + roller_radius * 2:
        raise ValueError('width no deja longitud útil para rodillos entre rieles')
    if length / (roller_count - 1) < roller_radius * 2.1:
        raise ValueError('los rodillos se solaparían; aumenta length o reduce roller_count')
    lowest_top = belt_height + min(0.0, rise)
    support_cross_height = min(rail_height * 0.55, roller_radius * 1.2)
    support_top = lowest_top - belt_thickness - 2 * roller_radius - support_cross_height
    if support_top <= 0:
        raise ValueError('belt_height/rise no dejan espacio vertical para rodillos y soportes')

    names = [name, name + '_belt', name + '_rail_l', name + '_rail_r',
             name + '_motor', name + '_input', name + '_output']
    names += ['{}_roller_{:02d}'.format(name, index) for index in range(roller_count)]
    names += ['{}_support_{:02d}_{}'.format(name, index, side)
              for index in range(support_count) for side in ('l', 'r')]
    names += ['{}_support_crossbeam_{:02d}'.format(name, index)
              for index in range(support_count)]
    if any(bpy.data.objects.get(item) is not None for item in names):
        raise ValueError('Ya existe un objeto con nombre del módulo de cinta')

    root = bpy.data.objects.new(name, None)
    bpy.context.collection.objects.link(root)
    root.location = location
    parts = []

    def attach(obj, offset, material=None, rotation=None):
        obj.parent = root
        obj.location = offset
        if rotation is not None:
            obj.rotation_euler = rotation
        if material is not None:
            obj.data.materials.append(material)
        parts.append(obj)
        return obj

    top_middle = belt_height + rise / 2
    belt_center = top_middle - belt_thickness / 2
    belt = box(name + '_belt', (width - 2 * rail_width, length, belt_thickness),
               (0, 0, belt_center))
    attach(belt, (0, 0, belt_center), belt_material, (slope, 0, 0))

    rail_x = width / 2 - rail_width / 2
    rail_center_z = top_middle + rail_height / 2
    for side, sign in (('l', -1), ('r', 1)):
        rail = rounded_box('{}_rail_{}'.format(name, side),
                           (rail_width, length, rail_height),
                           radius=min(rail_width, rail_height) * 0.18,
                           segments=2, location=(sign * rail_x, 0, rail_center_z))
        attach(rail, (sign * rail_x, 0, rail_center_z), frame_material,
               (slope, 0, 0))

    roller_span = width - 2 * rail_width
    for index in range(roller_count):
        fraction = index / (roller_count - 1)
        y = -length / 2 + fraction * length
        surface_z = belt_height + fraction * rise
        center_z = surface_z - belt_thickness - roller_radius
        roller = cylinder('{}_roller_{:02d}'.format(name, index),
                          radius=roller_radius, depth=roller_span,
                          vertices=12, location=(0, y, center_z),
                          rotation=(0, math.pi / 2, 0))
        attach(roller, (0, y, center_z), roller_material,
               (0, math.pi / 2, 0))

    cross_height = support_cross_height
    post_width = min(max(rail_width, roller_radius * 2.0), width * 0.12)
    post_inner_x = width / 2 - rail_width - post_width / 2
    for index in range(support_count):
        fraction = index / (support_count - 1)
        y = -length / 2 + fraction * length
        surface_z = belt_height + fraction * rise
        roller_bottom = surface_z - belt_thickness - 2 * roller_radius
        post_height = roller_bottom - cross_height
        cross_z = post_height + cross_height / 2
        crossbeam = box('{}_support_crossbeam_{:02d}'.format(name, index),
                        (width - 2 * rail_width, post_width, cross_height),
                        (0, y, cross_z))
        attach(crossbeam, (0, y, cross_z), frame_material)
        for side, sign in (('l', -1), ('r', 1)):
            post = box('{}_support_{:02d}_{}'.format(name, index, side),
                       (post_width, post_width, post_height),
                       (sign * post_inner_x, y, post_height / 2))
            attach(post, (sign * post_inner_x, y, post_height / 2), frame_material)

    motor_width = min(width * 0.2, length * 0.12)
    motor_length = min(length * 0.18, width * 0.35)
    motor_height = min(roller_radius * 3, belt_height * 0.24)
    motor = rounded_box(name + '_motor', (motor_width, motor_length, motor_height),
                        radius=min(motor_width, motor_height) * 0.15,
                        segments=2,
                        location=(width / 2 + motor_width / 2,
                                  -length * 0.36,
                                  belt_height - motor_height / 2))
    attach(motor, (width / 2 + motor_width / 2, -length * 0.36,
                   belt_height - motor_height / 2), frame_material)

    input_anchor = anchor(root, name + '_input',
                          (0, -length / 2, belt_height))
    input_anchor.rotation_euler.x = slope
    output_anchor = anchor(root, name + '_output',
                           (0, length / 2, belt_height + rise))
    output_anchor.rotation_euler.x = slope
    parts.extend((input_anchor, output_anchor))
    root['conveyor_length'] = length
    root['conveyor_width'] = width
    root['conveyor_rise'] = rise
    root['conveyor_slope_degrees'] = math.degrees(slope)
    root['roller_count'] = roller_count
    root['support_count'] = support_count
    bpy.context.view_layer.update()
    return root, parts


def planet(name, radius=1.0, segments=64, rings=32, noise_scale=1.8,
           octaves=3, displacement=0.06, sea_level=0.48, seed=0, ring=True,
           ring_tilt_degrees=18.0, palette=None, location=(0, 0, 0)):
    """Create a seeded stylized planet with editable surface and optional ring.

    Three-dimensional fractal value noise displaces a UV sphere continuously
    across its seam. Face materials divide ocean from land at `sea_level`.
    Palette colors are selected from STYLE when available, with generic
    fallbacks. Returns (root, components); geometry is local to the root.
    """
    if not isinstance(name, str) or not name:
        raise ValueError('name debe ser texto no vacío')
    for value, label in ((radius, 'radius'), (noise_scale, 'noise_scale')):
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value <= 0:
            raise ValueError(label + ' debe ser positivo y finito')
    if (isinstance(displacement, bool) or not isinstance(displacement, (int, float)) or
            not math.isfinite(displacement) or not 0 <= displacement <= 0.3):
        raise ValueError('displacement debe estar entre 0 y 0.3')
    if (isinstance(sea_level, bool) or not isinstance(sea_level, (int, float)) or
            not math.isfinite(sea_level) or not 0.05 <= sea_level <= 0.95):
        raise ValueError('sea_level debe estar entre 0.05 y 0.95')
    for value, low, high, label in ((segments, 16, 256, 'segments'),
                                    (rings, 8, 128, 'rings'),
                                    (octaves, 1, 6, 'octaves')):
        if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= high:
            raise ValueError('{} debe ser un entero entre {} y {}'.format(label, low, high))
    if isinstance(seed, bool) or not isinstance(seed, int) or not -(1 << 63) <= seed < (1 << 63):
        raise ValueError('seed debe ser un entero firmado de 64 bits')
    if not isinstance(ring, bool):
        raise ValueError('ring debe ser booleano')
    if (isinstance(ring_tilt_degrees, bool) or not isinstance(ring_tilt_degrees, (int, float)) or
            not math.isfinite(ring_tilt_degrees) or not -75 <= ring_tilt_degrees <= 75):
        raise ValueError('ring_tilt_degrees debe estar entre -75 y 75')
    if (not isinstance(location, (tuple, list)) or len(location) != 3 or
            any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v)
                for v in location)):
        raise ValueError('location debe contener tres números finitos')
    if palette is not None and not isinstance(palette, dict):
        raise ValueError('palette debe ser un objeto de colores')
    if bpy.data.objects.get(name) is not None or bpy.data.meshes.get(name) is not None:
        raise ValueError('Ya existe un objeto o malla con ese nombre')
    if ring and bpy.data.objects.get(name + '_ring') is not None:
        raise ValueError('Ya existe un objeto con nombre: ' + name + '_ring')

    palette = palette or {}
    def palette_color(keys, fallback):
        value = next((palette[key] for key in keys if key in palette), fallback)
        return hex_to_linear_rgba(value)

    ocean = bpy.data.materials.new(name + '_ocean')
    ocean.diffuse_color = palette_color(('ocean', 'water', 'primary', 'blue'), '#2879A8')
    ocean.use_nodes = True
    ocean.node_tree.nodes.get('Principled BSDF').inputs['Base Color'].default_value = ocean.diffuse_color
    ocean.node_tree.nodes.get('Principled BSDF').inputs['Roughness'].default_value = 0.48
    land = bpy.data.materials.new(name + '_land')
    land.diffuse_color = palette_color(('land', 'continents', 'secondary', 'green'), '#78A85A')
    land.use_nodes = True
    land.node_tree.nodes.get('Principled BSDF').inputs['Base Color'].default_value = land.diffuse_color
    land.node_tree.nodes.get('Principled BSDF').inputs['Roughness'].default_value = 0.82

    body = sphere(name + '_surface', radius=radius, segments=segments, rings=rings)
    mesh = body.data
    permutation_seed = seed & 0xffffffff

    def lattice(ix, iy, iz):
        value = (ix * 374761393 + iy * 668265263 + iz * 2147483647 +
                 permutation_seed * 1274126177) & 0xffffffff
        value = ((value ^ (value >> 13)) * 1274126177) & 0xffffffff
        value ^= value >> 16
        return value / 2147483647.5 - 1.0

    def smooth(value):
        return value * value * (3.0 - 2.0 * value)

    def noise(x, y, z):
        ix, iy, iz = math.floor(x), math.floor(y), math.floor(z)
        fx, fy, fz = smooth(x - ix), smooth(y - iy), smooth(z - iz)
        planes = []
        for dz in (0, 1):
            rows = []
            for dy in (0, 1):
                a = lattice(ix, iy + dy, iz + dz)
                b = lattice(ix + 1, iy + dy, iz + dz)
                rows.append(a * (1 - fx) + b * fx)
            planes.append(rows[0] * (1 - fy) + rows[1] * fy)
        return planes[0] * (1 - fz) + planes[1] * fz

    elevations = []
    for vertex in mesh.vertices:
        direction = vertex.co.normalized()
        point = (direction.x * noise_scale + 13.1,
                 direction.y * noise_scale - 7.7,
                 direction.z * noise_scale + 3.3)
        amplitude, frequency, total, weight = 1.0, 1.0, 0.0, 0.0
        for _ in range(octaves):
            total += noise(point[0] * frequency, point[1] * frequency,
                           point[2] * frequency) * amplitude
            weight += amplitude
            amplitude *= 0.5
            frequency *= 2.0
        elevation = (total / weight + 1.0) * 0.5
        elevations.append(elevation)
        vertex.co = direction * (radius * (1.0 + (elevation - 0.5) * 2.0 * displacement))
    mesh.materials.append(ocean)
    mesh.materials.append(land)
    for polygon in mesh.polygons:
        polygon.material_index = int(sum(elevations[index] for index in polygon.vertices) /
                                      len(polygon.vertices) >= sea_level)
    body.parent = None

    root = bpy.data.objects.new(name, None)
    bpy.context.collection.objects.link(root)
    root.location = location
    body.parent = root
    body.location = (0, 0, 0)
    parts = [body]
    if ring:
        ring_color = palette_color(('ring', 'accent', 'metallic'), '#D4A373')
        ring_material = bpy.data.materials.new(name + '_ring_material')
        ring_material.diffuse_color = ring_color
        ring_material.use_nodes = True
        shader = ring_material.node_tree.nodes.get('Principled BSDF')
        shader.inputs['Base Color'].default_value = ring_color
        shader.inputs['Metallic'].default_value = 0.35
        ring_object = torus(name + '_ring', major_radius=radius * 1.42,
                            minor_radius=radius * 0.08, major_segments=segments,
                            minor_segments=12)
        ring_object.data.materials.append(ring_material)
        ring_object.rotation_euler.x = math.radians(ring_tilt_degrees)
        ring_object.parent = root
        ring_object.location = (0, 0, 0)
        parts.append(ring_object)
    root['planet_seed'] = seed
    root['planet_radius'] = radius
    root['planet_sea_level'] = sea_level
    root['planet_displacement'] = displacement
    root['planet_ring'] = ring
    bpy.context.view_layer.update()
    return root, parts


def interior_room(name, width=6.0, depth=5.0, height=3.0,
                  wall_thickness=0.15, floor_thickness=0.12,
                  window=True, window_width=1.2, window_height=1.0,
                  window_sill=0.8, glass_material=None,
                  floor_material=None, wall_material=None,
                  trim_material=None, ceiling=False,
                  partition=False, partition_position=0.0,
                  location=(0, 0, 0), palette=None):
    """Create an editable open-front architectural room module.

    Local +X is width, +Y points to the rear wall, and the front is open at
    -Y. The rear window is a true opening with separate trim and optional
    glass pane. An optional half-depth divider can be positioned along X.
    Returns (root, components), including a local `entrance` anchor.
    """
    if not isinstance(name, str) or not name:
        raise ValueError('name debe ser texto no vacío')
    positive = (('width', width), ('depth', depth), ('height', height),
                ('wall_thickness', wall_thickness), ('floor_thickness', floor_thickness))
    for label, value in positive:
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value <= 0:
            raise ValueError(label + ' debe ser positivo y finito')
    if wall_thickness >= min(width, depth) / 4:
        raise ValueError('wall_thickness es demasiado grande para el cuarto')
    if floor_thickness >= height / 5 or wall_thickness >= height / 3:
        raise ValueError('el espesor de piso o muros no deja altura interior suficiente')
    if not isinstance(window, bool) or not isinstance(ceiling, bool) or not isinstance(partition, bool):
        raise ValueError('window, ceiling y partition deben ser booleanos')
    if window:
        for label, value in (('window_width', window_width), ('window_height', window_height)):
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value <= 0:
                raise ValueError(label + ' debe ser positivo y finito')
        if (isinstance(window_sill, bool) or not isinstance(window_sill, (int, float)) or
                not math.isfinite(window_sill) or window_sill <= 0):
            raise ValueError('window_sill debe ser positivo y finito')
        inner_width = width - 2 * wall_thickness
        inner_height = height - floor_thickness
        if window_width >= inner_width * 0.8:
            raise ValueError('window_width debe dejar machones laterales en el muro trasero')
        if window_sill + window_height >= inner_height - max(wall_thickness * 0.25, 0.05):
            raise ValueError('La ventana no cabe en la altura interior')
        trim_width = min(wall_thickness * 0.35, 0.06)
        if glass_material is not None and min(window_width, window_height) <= 2 * trim_width:
            raise ValueError('La ventana debe ser mayor que el marco para instalar vidrio')
    if not isinstance(partition_position, (int, float)) or isinstance(partition_position, bool) or not math.isfinite(partition_position):
        raise ValueError('partition_position debe ser finito')
    if partition and abs(partition_position) + wall_thickness / 2 >= width / 2 - wall_thickness:
        raise ValueError('partition_position coloca el tabique fuera del interior útil')
    if (not isinstance(location, (tuple, list)) or len(location) != 3 or
            any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v)
                for v in location)):
        raise ValueError('location debe contener tres números finitos')
    materials = (glass_material, floor_material, wall_material, trim_material)
    if any(item is not None and not isinstance(item, bpy.types.Material) for item in materials):
        raise ValueError('los materiales deben ser bpy.types.Material')
    if palette is not None and not isinstance(palette, dict):
        raise ValueError('palette debe ser un objeto de colores')
    palette = palette or {}
    material_specs = {
        'floor': (floor_material, ('floor', 'ground', 'stone_gray', 'primary'), '#737A80', 0.82, 0.0),
        'wall': (wall_material, ('wall', 'plaster', 'cream', 'light', 'secondary'), '#E8E3D7', 0.88, 0.0),
        'trim': (trim_material, ('trim', 'accent', 'industrial_yellow', 'steel_blue'), '#D1A45D', 0.55, 0.05),
    }
    resolved_materials = {}
    for role, (provided, keys, fallback, roughness, metallic) in material_specs.items():
        if provided is not None:
            resolved_materials[role] = provided
            continue
        color_hex = next((palette[key] for key in keys if key in palette), fallback)
        resolved_materials[role] = hex_to_linear_rgba(color_hex)
    material_names = [name + '_' + role + '_material' for role, (provided, *_rest)
                      in material_specs.items() if provided is None]
    if any(bpy.data.materials.get(item) is not None for item in material_names):
        raise ValueError('Ya existe un material del módulo: ' + name)

    names = [name + suffix for suffix in ('_floor', '_wall_left', '_wall_right',
             '_wall_rear_left', '_wall_rear_right', '_wall_rear_sill',
             '_wall_rear_header', '_window_frame_left', '_window_frame_right',
             '_window_frame_sill', '_window_frame_header', '_window_glass',
             '_ceiling', '_partition', '_entrance')]
    if not window:
        names = [item for item in names if not any(item.endswith(suffix) for suffix in
                 ('_wall_rear_sill', '_wall_rear_header', '_window_frame_left',
                  '_window_frame_right', '_window_frame_sill', '_window_frame_header',
                  '_window_glass'))]
    if not ceiling:
        names.remove(name + '_ceiling')
    if not partition:
        names.remove(name + '_partition')
    if window and glass_material is None:
        names.remove(name + '_window_glass')
    if bpy.data.objects.get(name) is not None or any(bpy.data.objects.get(item) is not None for item in names):
        raise ValueError('Ya existe un objeto del módulo: ' + name)

    root = bpy.data.objects.new(name, None)
    bpy.context.collection.objects.link(root)
    parts = []

    for role, (provided, _keys, _fallback, roughness, metallic) in material_specs.items():
        if provided is not None:
            continue
        mat = bpy.data.materials.new(name + '_' + role + '_material')
        mat.diffuse_color = resolved_materials[role]
        mat.use_nodes = True
        shader = mat.node_tree.nodes.get('Principled BSDF')
        shader.inputs['Base Color'].default_value = resolved_materials[role]
        shader.inputs['Roughness'].default_value = roughness
        shader.inputs['Metallic'].default_value = metallic
        mat['interior_room_role'] = role
        mat['palette_hex'] = next((palette[key] for key in _keys if key in palette), _fallback).upper()
        resolved_materials[role] = mat

    floor_material = resolved_materials['floor']
    wall_material = resolved_materials['wall']
    trim_material = resolved_materials['trim']

    def piece(suffix, dimensions, center, material=None):
        obj = box(name + suffix, dimensions, center)
        if material is not None:
            obj.data.materials.append(material)
        parent_keep_world(obj, root)
        parts.append(obj)
        return obj

    inner_wall_height = height - floor_thickness
    side_y = 0.0
    side_z = floor_thickness + inner_wall_height / 2
    piece('_floor', (width, depth, floor_thickness), (0, 0, floor_thickness / 2), floor_material)
    piece('_wall_left', (wall_thickness, depth, inner_wall_height),
          (-width / 2 + wall_thickness / 2, side_y, side_z), wall_material)
    piece('_wall_right', (wall_thickness, depth, inner_wall_height),
          (width / 2 - wall_thickness / 2, side_y, side_z), wall_material)
    rear_y = depth / 2 - wall_thickness / 2
    if window:
        side_width = (width - 2 * wall_thickness - window_width) / 2
        for side, sign in (('left', -1), ('right', 1)):
            piece('_wall_rear_' + side, (side_width, wall_thickness, inner_wall_height),
                  (sign * (window_width / 2 + side_width / 2), rear_y, side_z), wall_material)
        window_bottom = floor_thickness + window_sill
        top_height = height - window_bottom - window_height
        piece('_wall_rear_sill', (window_width, wall_thickness, window_sill),
              (0, rear_y, floor_thickness + window_sill / 2), wall_material)
        piece('_wall_rear_header', (window_width, wall_thickness, top_height),
              (0, rear_y, window_bottom + window_height + top_height / 2), wall_material)
        trim_depth = min(wall_thickness * 0.4, 0.06)
        trim_y = depth / 2 - wall_thickness - trim_depth / 2
        for side, sign in (('left', -1), ('right', 1)):
            piece('_window_frame_' + side, (trim_width, trim_depth, window_height),
                  (sign * (window_width / 2 - trim_width / 2), trim_y,
                   window_bottom + window_height / 2), trim_material)
        piece('_window_frame_sill', (window_width, trim_depth, trim_width),
              (0, trim_y, window_bottom + trim_width / 2), trim_material)
        piece('_window_frame_header', (window_width, trim_depth, trim_width),
              (0, trim_y, window_bottom + window_height - trim_width / 2), trim_material)
        if glass_material is not None:
            pane_width, pane_height = window_width - 2 * trim_width, window_height - 2 * trim_width
            piece('_window_glass', (pane_width, trim_depth * 0.3, pane_height),
                  (0, trim_y - trim_depth * 0.35, window_bottom + window_height / 2),
                  glass_material)
    else:
        piece('_wall_rear', (width - 2 * wall_thickness, wall_thickness, inner_wall_height),
              (0, rear_y, side_z), wall_material)
    if ceiling:
        piece('_ceiling', (width, depth, wall_thickness),
              (0, 0, height - wall_thickness / 2), floor_material or wall_material)
    if partition:
        partition_depth = depth * 0.5
        piece('_partition', (wall_thickness, partition_depth, inner_wall_height),
              (partition_position, depth * 0.25, side_z), wall_material)
    entrance = anchor(root, name + '_entrance', (0, -depth / 2, 0))
    parts.append(entrance)
    root.location = location
    root['room_dimensions'] = (width, depth, height)
    root['room_front'] = '-Y'
    root['window_enabled'] = window
    root['ceiling_enabled'] = ceiling
    root['partition_enabled'] = partition
    bpy.context.view_layer.update()
    return root, parts


def pickup_truck(name, length=4.8, width=2.0, wheelbase=2.8, track=1.6,
                 wheel_radius=0.48, wheel_width=0.28, body_height=0.58,
                 cabin_length=1.7, cabin_height=1.35, bed_length=1.45,
                 lug_count=6, seed=0, location=(0, 0, 0), palette=None,
                 body_material=None, glass_material=None, trim_material=None,
                 tire_material=None, metal_material=None):
    """Build an editable, stylized pickup with four separately pivoted wheels.

    Local +X is vehicle width, +Y length and +Z up; the front points to -Y and
    tires rest on local Z=0 before `location`. Doors, bed, cabin, lights,
    tow anchors and wheel assemblies are independent objects. This is a
    game-ready visual blockout, not a suspension, steering or drive system.
    Returns (root Empty, components).
    """
    if not isinstance(name, str) or not name.strip():
        raise ValueError('name debe ser texto no vacío')
    if isinstance(seed, bool) or not isinstance(seed, int):
        raise ValueError('seed debe ser un entero')
    dimensions = (length, width, wheelbase, track, wheel_radius, wheel_width,
                  body_height, cabin_length, cabin_height, bed_length)
    if any(isinstance(value, bool) or not isinstance(value, (int, float)) or
           not math.isfinite(value) or value <= 0 for value in dimensions):
        raise ValueError('las dimensiones del vehículo deben ser positivas y finitas')
    if wheel_width >= wheel_radius or track <= 2 * wheel_width:
        raise ValueError('track y wheel_width no dejan ruedas separadas')
    if track >= width:
        raise ValueError('width debe cubrir el track de ruedas')
    if wheelbase <= 2.1 * wheel_radius or wheelbase >= length - 0.3:
        raise ValueError('wheelbase debe caber en el largo y dejar espacio entre ruedas')
    if body_height <= wheel_radius * 0.7:
        raise ValueError('body_height es demasiado bajo para la carrocería')
    if cabin_length >= length * 0.65 or cabin_height <= body_height:
        raise ValueError('las proporciones de cabina no caben en la carrocería')
    if not 0.65 <= bed_length <= length * 0.55:
        raise ValueError('bed_length debe estar entre 0.65 y 55% de length')
    cabin_center_y = -wheelbase / 2 + cabin_length * 0.55
    cabin_end_y = cabin_center_y + cabin_length / 2
    bed_start_y = cabin_end_y + 0.08
    bed_end_y = bed_start_y + bed_length
    if bed_end_y > length / 2 - 0.12:
        raise ValueError('bed_length no cabe entre cabina y parachoques trasero')
    if (not isinstance(location, (list, tuple)) or len(location) != 3 or
            any(isinstance(value, bool) or not isinstance(value, (int, float)) or
                not math.isfinite(value) for value in location)):
        raise ValueError('location debe contener tres números finitos')
    if palette is not None and not isinstance(palette, dict):
        raise ValueError('palette debe ser un objeto de colores')
    palette = palette or {}
    rng = random.Random(seed)
    material_inputs = {'body': body_material, 'glass': glass_material,
                       'trim': trim_material, 'tire': tire_material,
                       'metal': metal_material}
    if any(value is not None and not isinstance(value, bpy.types.Material)
           for value in material_inputs.values()):
        raise ValueError('los materiales deben ser bpy.types.Material')
    material_keys = {'body': ('industrial_yellow', 'primary', 'accent'),
                     'glass': ('glass', 'steel_blue', 'secondary'),
                     'trim': ('charcoal', 'trim', 'dark'),
                     'tire': ('charcoal', 'stone_gray', 'dark'),
                     'metal': ('steel_blue', 'metal', 'light')}
    defaults = {'body': '#D4A23B', 'glass': '#609AA9', 'trim': '#333941',
                'tire': '#24272B', 'metal': '#8B9095'}
    resolved = {}
    material_names = []
    for role, provided in material_inputs.items():
        if provided is not None:
            resolved[role] = provided
            continue
        palette_options = [palette[key] for key in material_keys[role] if key in palette]
        color = (rng.choice(palette_options) if role == 'body' and palette_options else
                 palette_options[0] if palette_options else defaults[role])
        if not isinstance(color, str) or not re.fullmatch(r'#[0-9A-Fa-f]{6}', color):
            raise ValueError('color de palette inválido para ' + role)
        material_names.append(name + '_' + role + '_material')
        resolved[role] = color
    if any(bpy.data.materials.get(item) is not None for item in material_names):
        raise ValueError('Ya existe un material del vehículo: ' + name)

    wheel_names = []
    for axle in ('front', 'rear'):
        for side in ('left', 'right'):
            wheel_name = '{}_wheel_{}_{}'.format(name, axle, side)
            wheel_names.extend([wheel_name, wheel_name + '_tire',
                                wheel_name + '_rim', wheel_name + '_hub'])
            wheel_names.extend('{}_lug_{:02d}'.format(wheel_name, index)
                               for index in range(lug_count))
    part_suffixes = (
        '_body', '_hood', '_cabin', '_cabin_roof', '_windshield',
        '_window_left', '_window_right', '_rear_window', '_bed_floor',
        '_bed_rail_left', '_bed_rail_right', '_bed_front', '_tailgate',
        '_bumper_front', '_bumper_rear', '_front_grille',
        '_headlight_left', '_headlight_right',
        '_taillight_left', '_taillight_right', '_mirror_left', '_mirror_right',
        '_door_left', '_door_right', '_door_handle_left', '_door_handle_right',
        '_door_hinge_left', '_door_hinge_right', '_tow_front', '_tow_rear')
    object_names = [name] + [name + suffix for suffix in part_suffixes] + wheel_names
    if any(bpy.data.objects.get(item) is not None for item in object_names):
        raise ValueError('Ya existe un objeto con nombre del vehículo: ' + name)

    for role, provided in material_inputs.items():
        if provided is not None:
            continue
        mat = bpy.data.materials.new(name + '_' + role + '_material')
        color = hex_to_linear_rgba(resolved[role])
        mat.diffuse_color = color
        mat.use_nodes = True
        shader = mat.node_tree.nodes.get('Principled BSDF')
        shader.inputs['Base Color'].default_value = color
        shader.inputs['Roughness'].default_value = 0.68 if role == 'tire' else 0.42
        shader.inputs['Metallic'].default_value = 0.25 if role in ('trim', 'metal') else 0.0
        mat['vehicle_role'] = role
        mat['palette_hex'] = resolved[role].upper()
        resolved[role] = mat

    root = bpy.data.objects.new(name, None)
    bpy.context.collection.objects.link(root)
    parts = []

    def add_box(suffix, dims, center, material, bevel=0.0, parent=None):
        obj = (rounded_box(name + suffix, dims, radius=bevel, segments=2,
                           location=center) if bevel else
               box(name + suffix, dims, location=center))
        if material is not None:
            obj.data.materials.append(material)
        parent_keep_world(obj, parent or root)
        parts.append(obj)
        return obj

    def add_pivot(suffix, center):
        obj = bpy.data.objects.new(name + suffix, None)
        bpy.context.collection.objects.link(obj)
        obj.parent = root
        obj.location = center
        obj.empty_display_type = 'CIRCLE'
        obj.empty_display_size = 0.11
        obj['pivot_role'] = suffix.removeprefix('_')
        parts.append(obj)
        return obj

    body_top = wheel_radius * 2 + body_height * 0.5
    body_center = body_top - body_height / 2
    add_box('_body', (width, length * 0.94, body_height),
            (0, 0, body_center), resolved['body'], body_height * 0.12)
    hood_length = max(0.8, length * 0.30)
    hood_center_y = -length / 2 + hood_length * 0.57
    add_box('_hood', (width * 0.92, hood_length, body_height * 0.72),
            (0, hood_center_y, body_top - body_height * 0.08),
            resolved['body'], body_height * 0.1)

    cabin_width = width * 0.84
    cabin_base = body_top - body_height * 0.08
    cabin_center_z = cabin_base + cabin_height / 2
    add_box('_cabin', (cabin_width, cabin_length, cabin_height),
            (0, cabin_center_y, cabin_center_z), resolved['body'],
            min(cabin_width, cabin_height) * 0.07)
    add_box('_cabin_roof', (cabin_width * 1.02, cabin_length * 0.92, 0.12),
            (0, cabin_center_y, cabin_base + cabin_height + 0.04),
            resolved['trim'], 0.035)
    window_z = cabin_base + cabin_height * 0.72
    add_box('_windshield', (cabin_width * 0.7, 0.045, cabin_height * 0.32),
            (0, cabin_center_y - cabin_length / 2 - 0.024, window_z),
            resolved['glass'])
    add_box('_rear_window', (cabin_width * 0.62, 0.045, cabin_height * 0.26),
            (0, cabin_center_y + cabin_length / 2 + 0.024, window_z),
            resolved['glass'])
    for side, sign in (('left', -1), ('right', 1)):
        add_box('_window_' + side, (0.045, cabin_length * 0.42, cabin_height * 0.28),
                (sign * (cabin_width / 2 + 0.024), cabin_center_y,
                 cabin_base + cabin_height * 0.74), resolved['glass'])
        door_y = cabin_center_y + cabin_length * 0.06
        hinge_y = door_y - cabin_length * 0.32
        hinge = add_pivot('_door_hinge_' + side,
                          (sign * (cabin_width / 2 + 0.025), hinge_y,
                           cabin_base + cabin_height * 0.28))
        panel = add_box('_door_' + side,
                        (0.055, cabin_length * 0.62, cabin_height * 0.43),
                        (sign * (cabin_width / 2 + 0.025), door_y,
                         cabin_base + cabin_height * 0.29), resolved['body'],
                        parent=hinge)
        panel['joint_hint'] = 'vertical hinge; no physics constraint'
        add_box('_door_handle_' + side, (0.045, 0.18, 0.045),
                (sign * (cabin_width / 2 + 0.06), door_y + cabin_length * 0.18,
                 cabin_base + cabin_height * 0.32), resolved['metal'])
        add_box('_mirror_' + side, (0.12, 0.12, 0.08),
                (sign * (cabin_width / 2 + 0.1), cabin_center_y - cabin_length * 0.35,
                 window_z), resolved['trim'])

    bed_floor_z = body_top + 0.045
    add_box('_bed_floor', (width * 0.8, bed_length, 0.09),
            (0, bed_start_y + bed_length / 2, bed_floor_z), resolved['trim'])
    rail_height = min(body_height * 0.62, 0.42)
    rail_z = bed_floor_z + 0.045 + rail_height / 2
    for side, sign in (('left', -1), ('right', 1)):
        add_box('_bed_rail_' + side, (0.09, bed_length, rail_height),
                (sign * width * 0.37, bed_start_y + bed_length / 2, rail_z),
                resolved['body'])
    add_box('_bed_front', (width * 0.78, 0.09, rail_height),
            (0, bed_start_y, rail_z), resolved['body'])
    add_box('_tailgate', (width * 0.8, 0.09, rail_height),
            (0, bed_end_y, rail_z), resolved['body'])

    bumper_z = wheel_radius * 1.35
    add_box('_bumper_front', (width * 1.04, 0.16, 0.16),
            (0, -length / 2 - 0.035, bumper_z), resolved['metal'], 0.025)
    add_box('_bumper_rear', (width * 1.04, 0.16, 0.16),
            (0, length / 2 + 0.035, bumper_z), resolved['metal'], 0.025)
    front_detail_z = body_top + body_height * 0.38
    add_box('_front_grille', (width * 0.3, 0.05, body_height * 0.22),
            (0, -length / 2 - 0.04, front_detail_z), resolved['trim'])
    for side, sign in (('left', -1), ('right', 1)):
        add_box('_headlight_' + side, (width * 0.16, 0.05, 0.16),
                (sign * width * 0.32, -length / 2 - 0.04, front_detail_z),
                resolved['glass'])
        add_box('_taillight_' + side, (width * 0.12, 0.045, 0.22),
                (sign * width * 0.34, length / 2 - 0.18, body_top),
                resolved['trim'])

    for axle, axle_y in (('front', -wheelbase / 2), ('rear', wheelbase / 2)):
        for side, sign in (('left', -1), ('right', 1)):
            wheel_name = '{}_wheel_{}_{}'.format(name, axle, side)
            wheel_root, wheel_parts = wheel_assembly(
                wheel_name, radius=wheel_radius, width=wheel_width,
                lug_count=lug_count, tire_material=resolved['tire'],
                metal_material=resolved['metal'],
                location=(sign * track / 2, axle_y, wheel_radius))
            if sign < 0:
                wheel_root.rotation_euler.z = math.pi
            parent_keep_world(wheel_root, root)
            parts.append(wheel_root)
            parts.extend(wheel_parts)

    for suffix, y in (('_tow_front', -length / 2 - 0.14),
                      ('_tow_rear', length / 2 + 0.14)):
        parts.append(anchor(root, name + suffix, (0, y, wheel_radius * 1.2)))
    root.location = location
    root['vehicle_front'] = '-Y'
    root['vehicle_dimensions_local'] = (max(width, track + wheel_width),
                                        length + 0.27,
                                        body_top + cabin_height + 0.1)
    root['wheelbase'] = wheelbase
    root['track'] = track
    root['seed'] = seed
    root['simulation_status'] = 'visual blockout; no steering, suspension, or drive constraints'
    bpy.context.view_layer.update()
    return root, parts


def hand_tool(name, tool_type='pickaxe', length=0.48, handle_radius=0.025,
              head_width=0.34, head_height=0.09, head_depth=0.075,
              seed=0, location=(0, 0, 0), palette=None,
              handle_material=None, head_material=None, accent_material=None):
    """Build a modular handheld pickaxe, hammer, or power drill.

    Local +Z follows the grip toward the working head. The origin and `grip`
    Empty mark the hand attachment point; head, shaft, motor, chuck, battery
    and controls remain independently editable. The drill is a visual shell
    without motor internals or animation. Returns (root Empty, components).
    """
    if not isinstance(name, str) or not name.strip():
        raise ValueError('name debe ser texto no vacío')
    if tool_type not in ('pickaxe', 'hammer', 'drill'):
        raise ValueError('tool_type debe ser pickaxe, hammer o drill')
    for label, value in (('length', length), ('handle_radius', handle_radius),
                         ('head_width', head_width), ('head_height', head_height),
                         ('head_depth', head_depth)):
        if (isinstance(value, bool) or not isinstance(value, (int, float)) or
                not math.isfinite(value) or value <= 0):
            raise ValueError(label + ' debe ser positivo y finito')
    if not 0.15 <= length <= 3.0:
        raise ValueError('length debe estar entre 0.15 y 3 metros')
    if handle_radius >= min(head_width, head_height, head_depth) * 0.6:
        raise ValueError('handle_radius es demasiado grande para el cabezal')
    if head_width >= length * 1.4 or head_height >= length * 0.6:
        raise ValueError('las dimensiones del cabezal no son proporcionadas al mango')
    if tool_type == 'drill' and length <= head_height * 2.8:
        raise ValueError('length debe dejar espacio para la carcasa y empuñadura del taladro')
    if isinstance(seed, bool) or not isinstance(seed, int):
        raise ValueError('seed debe ser un entero')
    if (not isinstance(location, (tuple, list)) or len(location) != 3 or
            any(isinstance(value, bool) or not isinstance(value, (int, float)) or
                not math.isfinite(value) for value in location)):
        raise ValueError('location debe contener tres números finitos')
    if palette is not None and not isinstance(palette, dict):
        raise ValueError('palette debe ser un objeto de colores')
    palette = palette or {}
    rng = random.Random(seed)
    provided = {'handle': handle_material, 'head': head_material,
                'accent': accent_material}
    if any(value is not None and not isinstance(value, bpy.types.Material)
           for value in provided.values()):
        raise ValueError('los materiales deben ser bpy.types.Material')
    color_keys = {'handle': ('wood', 'primary', 'brown'),
                  'head': ('steel_blue', 'metal', 'dark'),
                  'accent': ('industrial_yellow', 'accent', 'secondary')}
    defaults = {'handle': '#815C3B', 'head': '#747C84', 'accent': '#D4A23A'}
    colors, material_names = {}, []
    for role, material_value in provided.items():
        if material_value is not None:
            colors[role] = material_value
            continue
        options = [palette[key] for key in color_keys[role] if key in palette]
        # Keep silhouette-defining material roles stable across seeds. Random
        # choice here could select the palette's shadow color for a metal head.
        color = (rng.choice(options) if role == 'handle' and options else
                 options[0] if options else defaults[role])
        if not isinstance(color, str) or not re.fullmatch(r'#[0-9A-Fa-f]{6}', color):
            raise ValueError('color de palette inválido para ' + role)
        material_names.append(name + '_' + role + '_material')
        colors[role] = color
    if any(bpy.data.materials.get(value) is not None for value in material_names):
        raise ValueError('Ya existe un material de la herramienta: ' + name)

    suffixes = ['_handle', '_head', '_grip', '_accent']
    if tool_type == 'pickaxe':
        suffixes += ['_pick_left', '_pick_right']
    elif tool_type == 'hammer':
        suffixes += ['_hammer_face', '_hammer_peen']
    else:
        suffixes += ['_motor', '_chuck', '_bit', '_trigger', '_battery']
    names = [name, name + '_grip_anchor'] + [name + suffix for suffix in suffixes]
    if any(bpy.data.objects.get(value) is not None for value in names):
        raise ValueError('Ya existe un objeto con nombre de la herramienta: ' + name)

    for role, material_value in provided.items():
        if material_value is not None:
            continue
        material_value = bpy.data.materials.new(name + '_' + role + '_material')
        color = hex_to_linear_rgba(colors[role])
        material_value.diffuse_color = color
        material_value.use_nodes = True
        shader = material_value.node_tree.nodes.get('Principled BSDF')
        shader.inputs['Base Color'].default_value = color
        shader.inputs['Roughness'].default_value = 0.48 if role == 'handle' else 0.36
        shader.inputs['Metallic'].default_value = 0.58 if role == 'head' else 0.0
        material_value['tool_role'] = role
        material_value['palette_hex'] = colors[role].upper()
        colors[role] = material_value

    root = bpy.data.objects.new(name, None)
    bpy.context.collection.objects.link(root)
    parts = []

    def attach(obj, parent=None):
        parent_keep_world(obj, parent or root)
        parts.append(obj)
        return obj

    grip_anchor_position = (0, 0, length * 0.1)
    if tool_type != 'drill':
        shaft = cylinder(name + '_handle', radius=handle_radius,
                         depth=length * 0.82, vertices=12,
                         location=(0, 0, length * 0.42))
        shaft.data.materials.append(colors['handle'])
        attach(shaft)
        grip = cylinder(name + '_grip', radius=handle_radius * 1.18,
                        depth=length * 0.18, vertices=12,
                        location=(0, 0, length * 0.1))
        grip.data.materials.append(colors['accent'])
        attach(grip)
        head_z = length * 0.88

    if tool_type == 'pickaxe':
        central = box(name + '_head', (head_width * 0.22, head_depth, head_height),
                      location=(0, 0, head_z))
        central.data.materials.append(colors['head'])
        attach(central)
        spike_radius = head_height * 0.42
        spike_depth = head_width * 0.46
        for side, sign in (('left', -1), ('right', 1)):
            spike = cone(name + '_pick_' + side, radius=spike_radius,
                         radius_top=0, depth=spike_depth, vertices=8,
                         location=(sign * head_width * 0.31, 0, head_z))
            spike.rotation_euler.y = sign * math.pi / 2
            spike.data.materials.append(colors['head'])
            attach(spike)
    elif tool_type == 'hammer':
        block = rounded_box(name + '_head', (head_width, head_depth, head_height),
                            radius=head_height * 0.12, segments=2,
                            location=(0, 0, head_z))
        block.data.materials.append(colors['head'])
        attach(block)
        face = cylinder(name + '_hammer_face', radius=head_height * 0.38,
                        depth=head_depth * 1.08, vertices=12,
                        location=(-head_width * 0.42, 0, head_z),
                        rotation=(math.pi / 2, 0, 0))
        face.data.materials.append(colors['accent'])
        attach(face)
        peen = cone(name + '_hammer_peen', radius=head_height * 0.32,
                    radius_top=head_height * 0.12, depth=head_width * 0.32,
                    vertices=8, location=(head_width * 0.43, 0, head_z))
        peen.rotation_euler.y = math.pi / 2
        peen.data.materials.append(colors['head'])
        attach(peen)
    else:
        # Pistola de taladro: la carcasa centra el origen, el eje de trabajo
        # apunta a +X y la empuñadura cae en -Z desde la parte posterior.
        head_z = 0.0
        motor_half_height = head_height * 0.86
        motor = rounded_box(name + '_motor', (head_width * 0.82, head_depth * 1.6,
                              head_height * 1.72), radius=head_height * 0.12,
                            segments=2, location=(0, 0, 0))
        motor.data.materials.append(colors['accent'])
        attach(motor)
        chuck = cylinder(name + '_chuck', radius=head_height * 0.3,
                         depth=head_width * 0.48, vertices=12,
                         location=(head_width * 0.55, 0, 0),
                         rotation=(0, math.pi / 2, 0))
        chuck.data.materials.append(colors['head'])
        attach(chuck)
        bit = cylinder(name + '_bit', radius=head_height * 0.07,
                       depth=head_width * 0.34, vertices=8,
                       location=(head_width * 0.96, 0, 0),
                       rotation=(0, math.pi / 2, 0))
        bit.data.materials.append(colors['head'])
        attach(bit)
        trigger = box(name + '_trigger', (head_width * 0.12, head_depth * 0.28,
                      head_height * 0.5),
                      location=(-head_width * 0.08, 0, -motor_half_height * 0.88))
        trigger.data.materials.append(colors['head'])
        attach(trigger)
        battery_height = head_height * 0.72
        tool_bottom = -length / 2
        battery_center_z = tool_bottom + battery_height / 2
        battery = rounded_box(name + '_battery', (head_width * 0.45,
                              head_depth * 1.3, battery_height),
                              radius=head_height * 0.1, segments=2,
                              location=(-head_width * 0.18, 0, battery_center_z))
        battery.data.materials.append(colors['accent'])
        attach(battery)
        grip_top = -motor_half_height + head_height * 0.2
        grip_bottom = tool_bottom + battery_height
        grip_depth = grip_top - grip_bottom
        grip_x = -head_width * 0.18
        grip_center_z = (grip_top + grip_bottom) / 2
        shaft = cylinder(name + '_handle', radius=handle_radius,
                         depth=grip_depth, vertices=12,
                         location=(grip_x, 0, grip_center_z))
        shaft.data.materials.append(colors['handle'])
        attach(shaft)
        grip = cylinder(name + '_grip', radius=handle_radius * 1.18,
                        depth=grip_depth * 0.46, vertices=12,
                        location=(grip_x, 0, grip_center_z))
        grip.data.materials.append(colors['accent'])
        attach(grip)
        grip_anchor_position = (grip_x, 0, grip_center_z)

    grip_anchor = anchor(root, name + '_grip_anchor',
                         grip_anchor_position)
    parts.append(grip_anchor)
    root.location = location
    root['tool_type'] = tool_type
    root['tool_length'] = length
    root['head_center_z'] = head_z
    root['grip_axis'] = '+Z'
    root['working_axis'] = '+X' if tool_type == 'drill' else '+Z'
    root['grip_anchor_name'] = grip_anchor.name
    root['seed'] = seed
    root['simulation_status'] = ('visual drill shell; no motor or animation'
                                 if tool_type == 'drill' else 'static hand tool')
    bpy.context.view_layer.update()
    return root, parts


def workbench(name, width=1.8, depth=0.72, height=0.92,
              top_thickness=0.08, leg_width=0.09, apron_height=0.16,
              lower_shelf=True, vise=True, seed=0, location=(0, 0, 0),
              palette=None, top_material=None, frame_material=None,
              hardware_material=None):
    """Generate an editable workshop bench with optional shelf and vise.

    X is the bench width, Y the depth, and Z the height from the floor. The
    front is -Y. Legs, apron rails, shelf and vise parts are separate under an
    Empty root. The returned anchors mark the top center, front edge and floor
    support. The vise is a static visual assembly, not a working clamp.
    """
    if not isinstance(name, str) or not name.strip():
        raise ValueError('name debe ser texto no vacío')
    dimensions = (width, depth, height, top_thickness, leg_width, apron_height)
    if any(isinstance(value, bool) or not isinstance(value, (int, float)) or
           not math.isfinite(value) or value <= 0 for value in dimensions):
        raise ValueError('dimensiones del banco deben ser positivas y finitas')
    if width < leg_width * 5 or depth < leg_width * 4:
        raise ValueError('el tamaño debe dejar espacio entre las patas')
    if top_thickness >= min(width, depth) * 0.18:
        raise ValueError('top_thickness es demasiado grande para la tapa')
    if apron_height < leg_width or height <= top_thickness + apron_height + leg_width:
        raise ValueError('las dimensiones no dejan espacio para la estructura inferior')
    if not isinstance(lower_shelf, bool) or not isinstance(vise, bool):
        raise ValueError('lower_shelf y vise deben ser booleanos')
    if isinstance(seed, bool) or not isinstance(seed, int) or not -(1 << 63) <= seed < (1 << 63):
        raise ValueError('seed debe ser un entero firmado de 64 bits')
    if (not isinstance(location, (tuple, list)) or len(location) != 3 or
            any(isinstance(value, bool) or not isinstance(value, (int, float)) or
                not math.isfinite(value) for value in location)):
        raise ValueError('location debe contener tres números finitos')
    if palette is not None and not isinstance(palette, dict):
        raise ValueError('palette debe ser un objeto de colores')
    if bpy.context.mode != 'OBJECT':
        raise ValueError('workbench requiere Object Mode')
    if lower_shelf:
        shelf_z = max(height * 0.22, leg_width * 1.5)
        shelf_thickness = min(top_thickness * 0.7,
                              (shelf_z - leg_width * 0.5) * 0.4)
        shelf_rail_z = shelf_z - shelf_thickness / 2 - leg_width * 0.15
        rail_z = height - top_thickness - apron_height / 2
        if (shelf_thickness <= 0 or
                shelf_z + shelf_thickness / 2 >= rail_z - apron_height / 2):
            raise ValueError('la altura del banco no deja espacio para el estante inferior')
    supplied = {'top': top_material, 'frame': frame_material,
                'hardware': hardware_material}
    if any(value is not None and not isinstance(value, bpy.types.Material)
           for value in supplied.values()):
        raise ValueError('los materiales deben ser bpy.types.Material')

    suffixes = ['_top', '_leg_front_left', '_leg_front_right',
                '_leg_rear_left', '_leg_rear_right', '_apron_front',
                '_apron_rear', '_apron_left', '_apron_right',
                '_anchor_top', '_anchor_front', '_anchor_floor']
    if lower_shelf:
        suffixes += ['_lower_shelf', '_shelf_rail_left', '_shelf_rail_right']
    if vise:
        suffixes += ['_vise_fixed_jaw', '_vise_moving_jaw', '_vise_screw',
                     '_vise_handle', '_vise_pads']
    object_names = [name] + [name + suffix for suffix in suffixes]
    if any(bpy.data.objects.get(value) is not None for value in object_names):
        raise ValueError('Ya existe un objeto con nombre del banco')

    palette = palette or {}
    rng = random.Random(seed)
    material_keys = {
        'top': (('wood', 'brown', 'accent'), '#9A6845'),
        'frame': (('charcoal', 'dark', 'industrial_yellow'), '#3C4854'),
        'hardware': (('steel_blue', 'metal', 'primary'), '#748493'),
    }
    colors = {}
    material_names = []
    for role, (keys, fallback) in material_keys.items():
        if supplied[role] is not None:
            colors[role] = supplied[role]
            continue
        choices = [palette[key] for key in keys if key in palette]
        color = rng.choice(choices) if choices else fallback
        if not isinstance(color, str) or not re.fullmatch(r'#[0-9A-Fa-f]{6}', color):
            raise ValueError('color de palette inválido para ' + role)
        colors[role] = color
        material_names.append(name + '_' + role + '_material')
    if any(bpy.data.materials.get(value) is not None for value in material_names):
        raise ValueError('Ya existe un material del banco con ese nombre')

    for role in ('top', 'frame', 'hardware'):
        if supplied[role] is not None:
            continue
        material = bpy.data.materials.new(name + '_' + role + '_material')
        color = hex_to_linear_rgba(colors[role])
        material.diffuse_color = color
        material.use_nodes = True
        shader = material.node_tree.nodes.get('Principled BSDF')
        shader.inputs['Base Color'].default_value = color
        shader.inputs['Roughness'].default_value = 0.68 if role == 'top' else 0.48
        shader.inputs['Metallic'].default_value = 0.62 if role == 'hardware' else 0.0
        material['workbench_role'] = role
        material['palette_hex'] = colors[role].upper()
        colors[role] = material

    root = bpy.data.objects.new(name, None)
    bpy.context.collection.objects.link(root)
    root.empty_display_type = 'CUBE'
    root.empty_display_size = min(width, depth, height) * 0.08
    parts = []

    def add_box(suffix, size, position, material_value, bevel):
        obj = box(name + suffix, size, location=position, bevel=bevel)
        obj.data.materials.append(material_value)
        obj.parent = root
        parts.append(obj)
        return obj

    top_center = height - top_thickness / 2
    add_box('_top', (width, depth, top_thickness), (0, 0, top_center),
            colors['top'], min(top_thickness * 0.16, leg_width * 0.18))
    leg_height = height - top_thickness
    leg_x = width / 2 - leg_width / 2
    leg_y = depth / 2 - leg_width / 2
    for side_x, x in (('left', -leg_x), ('right', leg_x)):
        for side_y, y in (('front', -leg_y), ('rear', leg_y)):
            add_box('_leg_{}_{}'.format(side_y, side_x),
                    (leg_width, leg_width, leg_height),
                    (x, y, leg_height / 2), colors['frame'], leg_width * 0.06)

    rail_y_depth = max(leg_width * 0.6, top_thickness * 0.65)
    rail_x_width = max(leg_width * 0.6, top_thickness * 0.65)
    rail_z = height - top_thickness - apron_height / 2
    add_box('_apron_front', (width - 2 * leg_width, rail_y_depth, apron_height),
            (0, -depth / 2 + leg_width / 2, rail_z), colors['frame'], 0)
    add_box('_apron_rear', (width - 2 * leg_width, rail_y_depth, apron_height),
            (0, depth / 2 - leg_width / 2, rail_z), colors['frame'], 0)
    add_box('_apron_left', (rail_x_width, depth - 2 * leg_width, apron_height),
            (-width / 2 + leg_width / 2, 0, rail_z), colors['frame'], 0)
    add_box('_apron_right', (rail_x_width, depth - 2 * leg_width, apron_height),
            (width / 2 - leg_width / 2, 0, rail_z), colors['frame'], 0)

    if lower_shelf:
        add_box('_lower_shelf', (width - 2 * leg_width, depth - 2 * leg_width,
                                 shelf_thickness),
                (0, 0, shelf_z), colors['top'], min(shelf_thickness * 0.12, leg_width * 0.1))
        for side, x in (('left', -leg_x), ('right', leg_x)):
            add_box('_shelf_rail_' + side,
                    (leg_width * 0.55, depth - 2 * leg_width, leg_width * 0.3),
                    (x, 0, shelf_rail_z), colors['frame'], 0)

    if vise:
        jaw_width = min(width * 0.24, depth * 0.52)
        jaw_depth = max(top_thickness * 0.65, leg_width * 0.45)
        jaw_height = max(top_thickness * 0.62, leg_width * 0.52)
        vise_x = -width * 0.28
        fixed_y = -depth / 2 + jaw_depth * 0.42
        moving_y = -depth / 2 - jaw_depth * 0.55
        jaw_z = height + jaw_height * 0.35
        add_box('_vise_fixed_jaw', (jaw_width, jaw_depth, jaw_height),
                (vise_x, fixed_y, jaw_z), colors['top'], min(jaw_height * 0.12, jaw_width * 0.05))
        add_box('_vise_moving_jaw', (jaw_width, jaw_depth, jaw_height),
                (vise_x, moving_y, jaw_z), colors['top'], min(jaw_height * 0.12, jaw_width * 0.05))
        pad_depth = max(jaw_depth * 0.12, 0.006)
        pad_radius = min(jaw_height * 0.25, jaw_width * 0.12)
        pad_front_y = moving_y - jaw_depth / 2 - pad_depth / 2
        pad_upper_z = jaw_z + jaw_height * 0.18
        bpy.ops.mesh.primitive_cylinder_add(
            vertices=16, radius=pad_radius, depth=pad_depth,
            location=(vise_x - jaw_width * 0.25, pad_front_y, pad_upper_z),
            rotation=(math.pi / 2, 0, 0))
        pads = bpy.context.object
        pads.name = name + '_vise_pads'
        bpy.ops.mesh.primitive_cylinder_add(
            vertices=16, radius=pad_radius, depth=pad_depth,
            location=(vise_x + jaw_width * 0.25, pad_front_y, pad_upper_z),
            rotation=(math.pi / 2, 0, 0))
        pad_pair = bpy.context.object
        bpy.ops.object.select_all(action='DESELECT')
        pads.select_set(True)
        pad_pair.select_set(True)
        bpy.context.view_layer.objects.active = pads
        bpy.ops.object.join()
        pads.data.materials.append(colors['hardware'])
        pads.parent = root
        parts.append(pads)
        screw_depth = abs(fixed_y - moving_y) + jaw_depth * 0.35
        screw_y = (fixed_y + moving_y) / 2
        screw = cylinder(name + '_vise_screw', radius=jaw_height * 0.12,
                         depth=screw_depth * 0.72, vertices=12,
                         location=(vise_x, screw_y, jaw_z - jaw_height * 0.12),
                         rotation=(math.pi / 2, 0, 0))
        screw.data.materials.append(colors['hardware'])
        screw.parent = root
        parts.append(screw)
        handle = cylinder(name + '_vise_handle', radius=jaw_height * 0.07,
                          depth=jaw_width * 0.72, vertices=10,
                          location=(vise_x, moving_y - jaw_depth * 0.55,
                                    jaw_z - jaw_height * 0.2),
                          rotation=(0, math.pi / 2, 0))
        handle.data.materials.append(colors['hardware'])
        handle.parent = root
        parts.append(handle)

    parts.extend((anchor(root, name + '_anchor_top', (0, 0, height)),
                  anchor(root, name + '_anchor_front', (0, -depth / 2, height)),
                  anchor(root, name + '_anchor_floor', (0, 0, 0))))
    root.location = location
    root['workbench_dimensions'] = [width, depth, height]
    root['front_direction'] = '-Y'
    root['lower_shelf'] = lower_shelf
    root['vise'] = vise
    root['seed'] = seed
    root['simulation_status'] = 'static workshop furniture; vise is visual only'
    bpy.context.view_layer.update()
    return root, parts
