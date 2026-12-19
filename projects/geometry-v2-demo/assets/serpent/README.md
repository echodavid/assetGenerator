# Serpiente articulada

Referencia skinned para deformación longitudinal: `serpent_body` tiene 656 vértices y pesos regionales para ocho huesos deformables, más el root rígido. El clip cíclico `idle` ondula la malla completa; no es una cadena de piezas rígidas.

Blender 5.2.2 `quality` pasa build/validate/render/export. El gate de skinning pasa sin pesos huérfanos y el muestreo registra desplazamiento máximo 2.0765 con cierre de loop exacto; GLB conserva un skin y 27 canales de animación. El clip `idle` FBX pasa round-trip con 9/9 bindings y es la ruta de Animator para Roblox; la acción `idle` GLB se conserva separada como intercambio, no como AnimationId.

El manifest clasifica la deformación como `skinned_deformation` verificada en GLB y deja su verificación Roblox pendiente. La [hoja](evidence/serpent-idle-motion-sheet.png) y el [MP4 continuo](evidence/motion-preview-idle.mp4) son renders Blender; no prueban importación ni playback Studio. Usa el FBX skinned de huesos como representación portable en Roblox, no asumas reproducción de shape keys. La importación y deformación real de los ocho huesos siguen pendientes de Studio.
