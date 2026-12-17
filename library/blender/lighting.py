"""Reusable emissive tubes and a bounded set of real Roblox light sources."""
import math
from geometry import material
from curves import tube_mesh
from roblox_effects import add_roblox_light, mark_roblox_neon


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


__all__=['neon_curve','add_roblox_light','mark_roblox_neon']
