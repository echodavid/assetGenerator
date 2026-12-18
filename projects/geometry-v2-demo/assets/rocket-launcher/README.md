# Bazuca estilizada para Roblox

Prop ficticio de videojuego con un tubo de hombro, miras, empuñaduras, bocacha y cohete visual. El fuente determinista de Blender es `source.py`; además genera `Launcher_Collider_Barrel`, una caja cerrada de bajo costo alrededor del tubo, declarada en `collision_meshes`. El cohete de exhibición sigue siendo solo visual. El instalador crea una versión de piezas soldadas en Roblox y no requiere subir meshes o texturas.

## Instalar en Roblox Studio

```sh
python3 projects/geometry-v2-demo/assets/rocket-launcher/roblox/build_installer.py --output /tmp/InstallBazuca.luau
```

Ejecuta el archivo generado con Roblox Studio MCP `execute_luau` en modo `Edit`. Instala `Bazuca` en `StarterPack`. Equípala y apunta con el cursor; en móvil se usa el centro de la pantalla. El retículo marca el rayo usado para enviar el punto objetivo. Un clic o toque dispara un cohete hacia ese punto. El proyectil se simula en el servidor y detona al impactar un obstáculo o llegar al límite. La explosión tiene radio de 11 studs, daño decreciente de hasta 90 puntos, respeta línea de visión y equipos, y no rompe uniones del escenario. Un cohete cargado + cinco en reserva; el botón en pantalla recarga.

El lugar se debe guardar desde Studio después de instalar; la instalación no publica el juego.

## Renders PNG

- [Vista tres cuartos](renders/rocket-launcher-hero.png)
- [Perfil](renders/rocket-launcher-profile.png)
- [Detalle de la bocacha](renders/rocket-launcher-muzzle-detail.png)

## Archivos de gameplay

- `roblox/ServerScript.server.luau`: munición, validación de disparo, trayectoria, colisión, radio y daño.
- `roblox/ClientScript.client.luau`: punto apuntado del mouse/pantalla, retículo, HUD y recarga.
- `roblox/install_template.luau`: geometría con colores, materiales y soldaduras para StarterPack.

El comportamiento y las cifras son parámetros de un juego ficticio, no simulación de una bazuca real.

## Pruebas

```sh
python3 -m unittest discover -s tests -p 'test_rocket_launcher.py' -v
```

El test local comprueba el manifiesto y sus dependencias, los tres PNG, el empaquetado del instalador y los contratos de apuntado, alcance, colisión, línea de visión, daño y recarga. En Roblox Studio también se probó un disparo al blanco, una pared que bloquea el daño, una petición fuera de rango, solicitudes consecutivas y la recarga automática.
