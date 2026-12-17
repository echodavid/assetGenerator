"""Fuente editable del asset. Sustituye este ejemplo por geometría propia."""
import bpy

bpy.ops.mesh.primitive_cube_add(size=1)
bpy.context.object.name = 'replace_me'
