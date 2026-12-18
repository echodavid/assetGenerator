"""Reusable emissive tubes and a bounded set of real Roblox light sources."""
import math
import bpy
from geometry import material
from curves import tube_mesh
from roblox_effects import add_roblox_light, mark_roblox_neon


def neon_text(name, text, location=(0, 0, 0), rotation=(0, 0, 0), size=1.0,
              color='#35E7FF', emission_strength=3.0, extrude=0.025,
              bevel_depth=0.004, bevel_resolution=2, align_x='CENTER',
              align_y='CENTER', enabled=True, off_color='#171C24'):
    """Create configurable extruded sign text as an exportable Neon mesh.

    The text uses Blender's built-in font so it has no external font dependency.
    It converts the curve to a closed mesh, assigns an emissive material, and
    tags the object for the existing Roblox Neon ON/OFF sidecar.
    """
    if not isinstance(name, str) or not name.strip() or bpy.data.objects.get(name):
        raise ValueError('name debe ser único y no vacío')
    if not isinstance(text, str) or not text.strip() or len(text) > 256:
        raise ValueError('text debe contener de 1 a 256 caracteres visibles')
    if any(ord(character) < 32 and character not in '\n\t' for character in text):
        raise ValueError('text no puede contener caracteres de control')
    if bpy.context.mode != 'OBJECT':
        raise ValueError('neon_text requiere Object Mode')

    def finite_vector(value, label):
        if (not isinstance(value, (list, tuple)) or len(value) != 3 or
                any(isinstance(component, bool) or not isinstance(component, (int, float)) or
                    not math.isfinite(component) for component in value)):
            raise ValueError(label + ' requiere tres valores finitos')
        return tuple(float(component) for component in value)

    location = finite_vector(location, 'location')
    rotation = finite_vector(rotation, 'rotation')
    for value, label, minimum, maximum in (
            (size, 'size', 1e-4, 1000),
            (extrude, 'extrude', 1e-5, 100),
            (emission_strength, 'emission_strength', 0, 50)):
        if (isinstance(value, bool) or not isinstance(value, (int, float)) or
                not math.isfinite(value) or not minimum <= value <= maximum):
            raise ValueError('{} debe estar entre {} y {}'.format(label, minimum, maximum))
    if (isinstance(bevel_depth, bool) or not isinstance(bevel_depth, (int, float)) or
            not math.isfinite(bevel_depth) or not 0 <= bevel_depth < extrude):
        raise ValueError('bevel_depth debe ser no negativo y menor que extrude')
    if (isinstance(bevel_resolution, bool) or not isinstance(bevel_resolution, int) or
            not 0 <= bevel_resolution <= 8):
        raise ValueError('bevel_resolution debe estar entre 0 y 8')
    if align_x not in {'LEFT', 'CENTER', 'RIGHT', 'JUSTIFY', 'FLUSH'}:
        raise ValueError('align_x inválido')
    if align_y not in {'TOP', 'CENTER', 'BOTTOM', 'BASELINE'}:
        raise ValueError('align_y inválido')
    if not isinstance(enabled, bool):
        raise ValueError('enabled debe ser booleano')

    # Reuse the canonical Roblox hex validation and intention fields.
    from roblox_effects import _color
    color, off_color = _color(color), _color(off_color)
    material_name = name + '_neon_material'
    if bpy.data.materials.get(material_name):
        raise ValueError('Ya existe un material con nombre ' + material_name)

    curve = bpy.data.curves.new(name + '_Text', type='FONT')
    curve.body = text
    curve.size = float(size)
    curve.extrude = float(extrude)
    curve.bevel_depth = float(bevel_depth)
    curve.bevel_resolution = bevel_resolution
    curve.align_x = align_x
    curve.align_y = align_y
    obj = bpy.data.objects.new(name, curve)
    bpy.context.collection.objects.link(obj)
    obj.location = location
    obj.rotation_euler = rotation

    previous_selected = list(bpy.context.selected_objects)
    previous_active = bpy.context.view_layer.objects.active
    try:
        for selected in previous_selected:
            selected.select_set(False)
        obj.select_set(True)
        bpy.context.view_layer.objects.active = obj
        result = bpy.ops.object.convert(target='MESH')
        if 'FINISHED' not in result:
            raise RuntimeError('Blender no pudo convertir el texto a malla')
        obj = bpy.data.objects.get(name)
        if obj is None or obj.type != 'MESH' or not obj.data.polygons:
            raise RuntimeError('El texto convertido produjo una malla vacía')
        srgb = [int(color[index:index + 2], 16) / 255.0 for index in (1, 3, 5)]
        linear = [channel / 12.92 if channel <= 0.04045 else
                  ((channel + 0.055) / 1.055) ** 2.4 for channel in srgb]
        sign_material = material(material_name, (*linear, 1.0), roughness=0.25)
        shader = sign_material.node_tree.nodes.get('Principled BSDF')
        visible_rgb = linear if enabled else [
            channel / 12.92 if channel <= 0.04045 else
            ((channel + 0.055) / 1.055) ** 2.4
            for channel in (int(off_color[index:index + 2], 16) / 255.0
                            for index in (1, 3, 5))]
        shader.inputs['Base Color'].default_value = (*visible_rgb, 1.0)
        emission = shader.inputs.get('Emission Color') if shader else None
        if emission is None and shader:
            emission = shader.inputs.get('Emission')
        if emission is not None:
            emission.default_value = (*linear, 1.0)
        strength = shader.inputs.get('Emission Strength') if shader else None
        if strength is not None:
            strength.default_value = float(emission_strength) if enabled else 0.0
        obj.data.materials.append(sign_material)
        mark_roblox_neon(obj, color, enabled=enabled, off_color=off_color)
        obj['roblox_neon_text'] = text
        obj['roblox_neon_emission_strength'] = float(emission_strength)
        return obj
    except Exception:
        created = bpy.data.objects.get(name)
        if created:
            bpy.data.objects.remove(created, do_unlink=True)
        if bpy.data.curves.get(name + '_Text'):
            bpy.data.curves.remove(bpy.data.curves[name + '_Text'])
        sign_material = bpy.data.materials.get(material_name)
        if sign_material and sign_material.users == 0:
            bpy.data.materials.remove(sign_material)
        raise
    finally:
        for selected in bpy.context.selected_objects:
            selected.select_set(False)
        for selected in previous_selected:
            if selected.name in bpy.context.view_layer.objects:
                selected.select_set(True)
        bpy.context.view_layer.objects.active = (
            previous_active if previous_active and
            previous_active.name in bpy.context.view_layer.objects else None)


def neon_curve(name, points, radius=0.04, color=(0.08, 0.72, 1.0, 1.0),
               roblox_color="#35E7FF", emission_strength=2.0,
               resolution=8, sides=8, smooth=True, light_samples=2,
               light_brightness=1.0, light_range=10.0):
    """Build an emissive tube and optional evenly spaced Roblox PointLights.

    Coordinates are local Blender coordinates. Dynamic lights are capped at
    eight per curve; emission/Neon remains present independently of real light.
    Returns ``(mesh, light_markers)``. The helper deliberately does not add
    camera bloom or other scene-level effects.
    """
    points = [tuple(point) for point in points]
    if len(points) < 2 or any(len(p) != 3 or any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) for v in p) for p in points):
        raise ValueError("points requiere al menos dos coordenadas 3D finitas")
    if isinstance(light_samples, bool) or not isinstance(light_samples, int) or not 0 <= light_samples <= 8:
        raise ValueError("light_samples debe estar entre 0 y 8")
    if isinstance(emission_strength, bool) or not isinstance(emission_strength, (int, float)) or not math.isfinite(emission_strength) or not 0 <= emission_strength <= 50:
        raise ValueError("emission_strength debe estar entre 0 y 50")
    if isinstance(radius, bool) or not isinstance(radius, (int, float)) or not math.isfinite(radius) or radius <= 0:
        raise ValueError("radius debe ser positivo y finito")
    if len(color) != 4 or any(isinstance(v, bool) or not isinstance(v, (int,float)) or not math.isfinite(v) or not 0 <= v <= 1 for v in color):
        raise ValueError("color debe ser RGBA entre 0 y 1")
    lengths=[]
    for a,b in zip(points,points[1:]):
        lengths.append(math.dist(a,b))
    if any(length <= 1e-9 for length in lengths):
        raise ValueError("los puntos consecutivos deben ser distintos")
    obj=tube_mesh(name,points,[radius]*len(points),resolution=resolution,sides=sides,smooth=smooth)
    glow=material(name+'_emission',color,roughness=.25,metallic=0)
    shader=glow.node_tree.nodes.get('Principled BSDF')
    shader.inputs['Emission Color'].default_value=color
    shader.inputs['Emission Strength'].default_value=emission_strength
    obj.data.materials.append(glow)
    mark_roblox_neon(obj,roblox_color)
    markers=[]
    total=sum(lengths)
    for index in range(light_samples):
        distance=total*(index+0.5)/light_samples
        segment=0
        while segment < len(lengths)-1 and distance > lengths[segment]:
            distance-=lengths[segment]; segment+=1
        t=distance/lengths[segment]
        position=tuple(points[segment][axis]*(1-t)+points[segment+1][axis]*t for axis in range(3))
        markers.append(add_roblox_light(obj,'{}_light_{}'.format(name,index),location=position,
            color=roblox_color,brightness=light_brightness,range_studs=light_range))
    return obj,markers


__all__=['neon_curve','neon_text','add_roblox_light','mark_roblox_neon']
