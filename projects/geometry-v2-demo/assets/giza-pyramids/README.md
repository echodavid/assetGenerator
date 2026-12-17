# Pirámides de Giza

Escena procedural compacta de tres pirámides calizas, meseta desértica y Esfinge estilizada.

## Geometría y contacto

- Tres pirámides sólidas y cerradas con 48 hiladas geométricas; los vértices de cada curso se comparten, sin rendijas entre hiladas.
- Cada pirámide se solapa 0.2 m con un plinto y cada plinto entra 0.2 m en el suelo desértico.
- La meseta es una malla cerrada que contiene los tres monumentos y la Esfinge.
- Las siete mallas se agrupan bajo `GizaPyramidsRoot`.

La integración comprueba shells cerrados, uniones pirámide/plinto/terreno y Esfinge/suelo, y round-trip GLB/FBX. Las separaciones del desierto entre monumentos son intencionales. No se ha comprobado interior visitable, navegación ni colisiones en Roblox Studio.
