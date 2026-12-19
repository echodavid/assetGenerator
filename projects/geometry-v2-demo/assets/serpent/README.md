# Serpiente articulada

Referencia skinned para deformación longitudinal: `serpent_body` tiene 656 vértices y pesos regionales para ocho huesos deformables, más el root rígido. El clip cíclico `idle` ondula la malla completa; no es una cadena de piezas rígidas.

Blender 5.2.2 `quality` pasa build/validate/render/export. El gate de skinning pasa sin pesos huérfanos y el muestreo registra desplazamiento máximo 2.0765 con cierre de loop exacto; GLB conserva skin y 27 canales de animación, y FBX hace round-trip. La [hoja de movimiento](evidence/serpent-idle-motion-sheet.png) y [video continuo](evidence/motion-preview-idle.mp4) son previews Blender. Importación, deformación skinned y playback Animator en Studio siguen pendientes; no se declara equivalencia entre el round-trip Blender y Roblox.
