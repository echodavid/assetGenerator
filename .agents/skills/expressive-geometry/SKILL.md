---
name: expressive-geometry
description: Construir perfiles, membranas y trayectorias editables con geometría procedural.
---

Úsala para cuernos, cables, tentáculos, membranas, recipientes o cuerpos basados en perfiles. Consulta el brief y la escala del proyecto; mantén `source.py` como fuente editable y usa `studio.py library` para descubrir firmas.

- `curves.tube(name, points, radii)` crea una curva editable con radios absolutos por punto. `tube_mesh` convierte su evaluación a una malla exportable.
- `surfaces.loft(name, sections, closed_profile=False)` conecta perfiles con igual número de puntos. La superficie no tiene tapas.
- `surfaces.revolve(name, profile, segments=32, cap_start=False, cap_end=False)` gira pares `(radio, altura)` sobre Z.
- `surfaces.sweep(name, points, profile, scales=None, closed_profile=True, subdivisions=1)` transporta un perfil 2D por una trayectoria. Aumenta `subdivisions` para suavizar; comprueba que la interpolación no se cruce.
- `assembly.connect_at_offset(child, child_anchor, target_anchor, offset)` coloca un anclaje respecto al marco local de otro. Es una operación puntual, no una articulación.

Ejemplo mínimo:

```python
from surfaces import sweep
body = sweep('body', [(0,0,0), (0,0,1), (1,0,2)],
             [(-.1,-.1), (.1,-.1), (.1,.1), (-.1,.1)],
             scales=[1, .8, .4], subdivisions=4)
```

Evita puntos consecutivos iguales y giros de 180°. Las superficies abiertas pueden ser intencionales; ninguna de estas funciones verifica todas las autointersecciones ni crea automáticamente rigging o colisiones. Ejecuta el pipeline, revisa las vistas y valida en el motor cuando sea pertinente. Consulta `docs/geometry-v2.md` para límites y decisiones.
