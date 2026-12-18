# Araña gigante

Locomoción multipodal existente regenerada con Blender 5.2.2. Las 24 articulaciones se evalúan en espacio local; los 12 contactos de apoyo se verifican en espacio mundial. Perfil: `expected_motion=0`, `expected_rotation=0.01`, con `require_all_joints_move=true`; la traslación local mínima es cero porque la trayectoria local de cada pivot debe quedar fija.

`evidence/spider-walk-samples.gif` recorre cinco frames del preview; la hoja completa está junto a él. Calidad de build/validate/render/export pasó. Studio aún debe confirmar importación, marcha y rig Motor6D.
