"""Orientación declarada para la cámara frontal de los assets."""
from mathutils import Vector


_AXES = {
    '+X': (1, 0, 0), '-X': (-1, 0, 0),
    '+Y': (0, 1, 0), '-Y': (0, -1, 0),
    '+Z': (0, 0, 1), '-Z': (0, 0, -1),
}
_PROPERTIES = ('front_direction', 'vehicle_front', 'room_front')


def resolve_front_direction(objects, default=(0, -1, 0)):
    """Return a world-space camera direction; legacy assets keep the -Y view."""
    for obj in objects:
        for key in _PROPERTIES:
            value = obj.get(key)
            if isinstance(value, str) and value in _AXES:
                direction = obj.matrix_world.to_3x3() @ Vector(_AXES[value])
                if direction.length_squared > 1e-12:
                    return direction.normalized()
    return Vector(default).normalized()


def build_view_directions(objects):
    """Create a stable six-view set around the declared front axis."""
    front = resolve_front_direction(objects)
    horizontal = Vector((front.x, front.y, 0))
    if horizontal.length_squared > 1e-12:
        horizontal.normalize()
        side = Vector((-horizontal.y, horizontal.x, 0))
    else:
        side = Vector((1, 0, 0))
    up = Vector((0, 0, 1))
    preview = side * 1.5 + front * 1.8 + up * 1.3
    return [
        ('preview', preview),
        ('front', front),
        ('back', -front),
        ('side', side),
        ('opposite-side', -side),
        ('top', up),
    ]
