# SCAR-L stylized game prop

Carabina modular estilizada de aproximadamente **3.55 × 0.46 × 1.23 studs** (1.00 × 0.13 × 0.34 m), con receiver superior/inferior, guardamanos y rieles, cañón con freno, culata esquelética plegable, empuñadura, cargador, guardamonte abierto, miras y óptica. El preset `style` admite `fde` o `black`; `source.py` es la fuente geométrica editable y determinista.

## Instalar como herramienta de Roblox

`roblox/InstallScarTool.luau` se genera a partir de la plantilla y los scripts versionados:

```sh
python3 projects/geometry-v2-demo/assets/scar-l/roblox/build_installer.py --output /tmp/InstallScarTool.luau
```

Ejecuta el contenido del archivo con Roblox Studio MCP `execute_luau` en modo `Edit`. Instala `SCAR-L` en `StarterPack` con `Handle`, piezas soldadas, `ScarRemote`, Script de servidor y LocalScript. No requiere subir un mesh ni una textura. La instalación no guarda ni publica el lugar.

Mantén el botón del mouse o toque para fuego automático; el botón de HUD permite recargar manualmente. El servidor comprueba equipamiento, vector finito, alcance, intervalo de disparo, munición y objetivo; ejecuta el raycast y aplica daño. Valores iniciales de gameplay: 20 daño al cuerpo / 30 a la cabeza, alcance 500 studs, cargador 30 + 90 de reserva, ritmo 0.11 s y recarga 1.45 s. Son parámetros de balance de juego, no características balísticas reales.

El asset está pensado para experiencias de combate ficticias. No modela mecanismos internos ni pretende funcionar fuera de Roblox.

## Verificación

```sh
python3 tools/studio.py design scar-l --project geometry-v2-demo --file projects/geometry-v2-demo/designs/scar-l.json
python3 tools/studio.py quality scar-l --project geometry-v2-demo --target roblox
python3 -m unittest discover -s tests -p 'test_scar_l.py' -v
```

La prueba local comprueba el contrato del asset/instalador y el build de Blender comprueba geometría, materiales, escala y exportación. También se verificó en Studio que el Tool se instala y ejecuta: el test de juego debe equiparlo, acertar a un Humanoid de prueba, rechazar disparos demasiado rápidos y recargar el cargador. El lugar abierto de taquería queda sin guardar; el instalador permite repetir el montaje en otro lugar.
