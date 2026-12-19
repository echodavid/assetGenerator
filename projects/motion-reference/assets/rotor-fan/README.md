# Ventilador de rotor continuo

Referencia mecánica del generador: bastidor y rejilla estáticos, con tres aspas unidas a un único `Motor6D`. El clip `spin` completa una vuelta lineal cada dos segundos; las orientaciones inicial y final coinciden y la velocidad no cae a cero en la unión del loop.

```bash
python3 tools/studio.py animate rotor-fan --project motion-reference --spec projects/motion-reference/assets/rotor-fan/motion.json --quality
python3 tools/studio.py status rotor-fan --project motion-reference
```

El preview y el round-trip son de Blender/FBX. Hay que importar el modelo y ejecutar `motion-runtime` en Roblox Studio para verificar el giro Motor6D allí.

Evidencia Blender: [hoja de poses](../../evidence/rotor-fan-motion-sheet.png), [preview continuo](../../evidence/rotor-fan-spin.mp4) y [vistas del modelo](../../evidence/rotor-fan-contact-sheet.png). El manifest declara `pending_studio_verification`.
