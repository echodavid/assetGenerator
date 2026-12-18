# Dragón articulado

Asset existente con idle cíclico: cuatro pivotes de cola y dos de ala. Blender 5.2.2 build/validate/render/export pasó; el FBX `idle` pasa round-trip. Las seis articulaciones se validan por rotación en espacio local y el loop cierra dentro de tolerancia.

`evidence/dragon-idle-motion-sheet.png` y `dragon-idle-samples.gif` muestran las cinco poses muestreadas. La escena se apoya en los operadores existentes de cadena rígida, fase, pivot y export. Esto es evidencia Blender; reproducción Studio pendiente.
