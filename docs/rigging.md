# Rigging procedural inicial

`library/blender/rigging.py` añade utilidades que no dependen de una anatomía humanoide:

- `create_armature(name, bones)` crea una jerarquía de huesos Blender desde `{name, head, tail, parent?, deform?}`. Head/tail están en espacio local del armature. Rechaza nombres repetidos, segmentos degenerados, padres inexistentes y ciclos.
- `bind_weights_by_distance(mesh, armature, max_influences=4, falloff=2.0)` calcula distancia de cada vértice a segmentos de hueso deformables, toma las influencias más cercanas, normaliza y crea el Armature Modifier. La regla es inversa a la distancia elevada a `falloff`; los puntos exactamente sobre varios segmentos comparten el peso.
- `normalize_weights(mesh, armature)` normaliza influencias válidas y devuelve los vértices que no recibieron peso.
- `validate_skinning(mesh, armature, max_influences=4, tolerance=1e-4)` detecta vértices sin peso, sumas fuera de tolerancia, grupos sin hueso deformable, asignaciones inválidas, límite excedido y ausencia del modifier.

Un asset puede declarar `skinning_check` para hacer que `validate` falle ante defectos:

```json
{
  "skinning_check": {
    "mesh": "dragon_body",
    "armature": "dragon_rig",
    "max_influences": 4,
    "tolerance": 0.0001
  }
}
```

También se pueden muestrear poses representativas en el gate. Las métricas de aristas comparan cada pose con la primera; el desplazamiento se normaliza por la diagonal del bounds inicial. `min_triangle_area` se mide en unidades cuadradas Blender.

```json
{
  "skinning_check": {
    "mesh": "dragon_body",
    "armature": "dragon_rig",
    "pose_check": {
      "frames": [1, 8, 16],
      "min_edge_ratio": 0.05,
      "max_edge_ratio": 4.0,
      "max_displacement_ratio": 4.0
    }
  }
}
```

La prueba de integración cubre una jerarquía con rama independiente, generación de pesos, normalización, detección del límite de influencias y el gate declarativo. La validación de poses revisa topología evaluada, desplazamiento, estiramiento/colapso de aristas y áreas triangulares; la prueba fuerza y detecta un colapso, y verifica restaurar el frame previo. El pesador no implementa IK/FK, transferencia, controles ni pesos por secciones semánticas. Estos límites geométricos no detectan colisiones ni certifican deformación visual o importación/reproducción en Roblox. Requiere revisar las poses del asset y probarlas en su destino.
