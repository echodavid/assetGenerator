"""Blender authoring helpers and Roblox Luau sidecar generation for VFX."""
import json
import math
import re

import bpy


def _color(value):
    if not isinstance(value, str) or not re.fullmatch(r"#[0-9a-fA-F]{6}", value):
        raise ValueError("color debe tener formato #RRGGBB")
    return value.upper()


def _number(value, label, low, high):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or not low <= value <= high:
        raise ValueError("{} debe estar entre {} y {}".format(label, low, high))
    return float(value)


def _marker(parent, name, location, effect):
    if not isinstance(parent, bpy.types.Object) or parent.type != "MESH":
        raise ValueError("parent debe ser una malla Blender; las luces necesitan una pieza anfitriona")
    if not isinstance(name, str) or not name.strip():
        raise ValueError("name debe ser texto no vacío")
    if len(location) != 3 or any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) for v in location):
        raise ValueError("location debe contener tres números finitos en coordenadas locales Blender")
    obj = bpy.data.objects.new("FX_" + name, None)
    obj.empty_display_type = "SPHERE"
    obj.empty_display_size = 0.08
    obj.parent = parent
    obj.location = tuple(location)
    obj["roblox_effect_marker"] = True
    obj["roblox_effect"] = json.dumps(effect, sort_keys=True)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def add_roblox_light(parent, name, kind="point", location=(0, 0, 0), color="#FFF1C1",
                     brightness=2.0, range_studs=16.0, angle=60.0, shadows=False):
    """Declare a real Roblox PointLight or SpotLight at parent-local location.

    Light range/brightness are Roblox units. Blender LIGHT objects are not
    relied on for interchange; this marker becomes an executable Luau sidecar.
    """
    if kind not in ("point", "spot"):
        raise ValueError("kind debe ser 'point' o 'spot'")
    if not isinstance(shadows, bool):
        raise ValueError("shadows debe ser booleano")
    effect = {"kind": "light", "light_type": kind, "name": name,
              "color": _color(color), "brightness": _number(brightness, "brightness", 0, 50),
              "range": _number(range_studs, "range_studs", 0.1, 120),
              "angle": _number(angle, "angle", 1, 179), "shadows": shadows}
    marker = _marker(parent, name, location, effect)
    preview_data = bpy.data.lights.new("Preview_" + name, "POINT" if kind == "point" else "SPOT")
    srgb = [int(effect["color"][i:i + 2], 16) / 255 for i in (1, 3, 5)]
    preview_data.color = tuple(channel / 12.92 if channel <= 0.04045 else
                               ((channel + 0.055) / 1.055) ** 2.4 for channel in srgb)
    # Blender uses watts while Roblox uses its own perceptual Brightness scale.
    # Keep the preview independently tunable instead of pretending the units match.
    preview_data.energy = effect["brightness"] * 600
    preview_data.cutoff_distance = effect["range"]
    preview_data.use_custom_distance = True
    preview_data.use_shadow = shadows
    if kind == "spot":
        preview_data.spot_size = math.radians(effect["angle"])
        preview_data.spot_blend = 0.35
    preview = bpy.data.objects.new("Preview_" + name, preview_data)
    bpy.context.scene.collection.objects.link(preview)
    preview.parent = parent
    preview.location = tuple(location)
    preview["roblox_preview_light"] = True
    return marker


def add_roblox_particles(parent, name, preset="dust", location=(0, 0, 0),
                         color="#E6DCC4", rate=8, lifetime=(2.0, 4.0),
                         speed=(0.05, 0.35), size=(0.035, 0.12),
                         spread_degrees=25.0):
    """Declare dust/sparkle particles using Roblox's built-in particle textures."""
    presets = {"dust": "rbxasset://textures/particles/smoke_main.dds",
               "sparkle": "rbxasset://textures/particles/sparkles_main.dds"}
    if preset not in presets:
        raise ValueError("preset debe ser 'dust' o 'sparkle'")
    if not isinstance(rate, int) or isinstance(rate, bool) or not 0 <= rate <= 100:
        raise ValueError("rate debe ser entero entre 0 y 100")
    def pair(value, label, low, high):
        if not isinstance(value, (list, tuple)) or len(value) != 2:
            raise ValueError(label + " debe contener mínimo y máximo")
        first, second = (_number(v, label, low, high) for v in value)
        if first > second:
            raise ValueError(label + " debe ir de menor a mayor")
        return [first, second]
    effect = {"kind": "particles", "name": name, "texture": presets[preset],
              "color": _color(color), "rate": rate,
              "lifetime": pair(lifetime, "lifetime", 0.1, 20),
              "speed": pair(speed, "speed", 0, 100),
              "size": pair(size, "size", 0.001, 20),
              "spread": _number(spread_degrees, "spread_degrees", 0, 180)}
    return _marker(parent, name, location, effect)


def mark_roblox_neon(obj, color="#35E7FF"):
    """Mark a separate mesh part for Roblox Neon rendering and keep Blender emission."""
    if not isinstance(obj, bpy.types.Object) or obj.type != "MESH":
        raise ValueError("obj debe ser una malla separada que represente la superficie luminosa")
    hex_color = _color(color)
    if obj.data.users > 1:
        obj.data = obj.data.copy()
    obj["roblox_neon"] = hex_color
    srgb = tuple(int(hex_color[i:i + 2], 16) / 255 for i in (1, 3, 5))
    rgb = tuple(channel / 12.92 if channel <= 0.04045 else
                ((channel + 0.055) / 1.055) ** 2.4 for channel in srgb)
    copies = {}
    for slot in obj.material_slots:
        material = slot.material
        if material and material.use_nodes:
            key = material.as_pointer()
            if key not in copies:
                material = material.copy()
                material.name = obj.name + "_Neon_" + material.name
                copies[key] = material
            else:
                material = copies[key]
            slot.material = material
            shader = material.node_tree.nodes.get("Principled BSDF")
            if shader:
                emission = shader.inputs.get("Emission Color") or shader.inputs.get("Emission")
                strength = shader.inputs.get("Emission Strength")
                if emission:
                    emission.default_value = (*rgb, 1)
                if strength:
                    strength.default_value = 2.0
    return obj


def export_roblox_effects(objects, output_dir, export_scale=1.0):
    """Write deterministic JSON + Luau effects sidecars from tagged Blender objects."""
    from pathlib import Path
    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)
    records, neon_parts = [], []
    seen = set()
    for obj in objects:
        if obj.type == "MESH" and obj.get("roblox_neon"):
            neon_parts.append({"part": obj.name, "color": _color(obj["roblox_neon"])})
        raw = obj.get("roblox_effect")
        if not raw:
            continue
        if obj.parent is None or obj.parent.type != "MESH":
            raise ValueError("El efecto {} debe ser hijo directo de una malla".format(obj.name))
        effect = json.loads(raw)
        key = (obj.parent.name, effect["name"])
        if key in seen:
            raise ValueError("Efecto repetido en anfitrión: {} / {}".format(*key))
        seen.add(key)
        local = obj.location
        effect.update({"host": obj.parent.name,
                       # Blender Z-up to Roblox Y-up basis, with export scaling.
                       "position_studs": [round(local.x * export_scale, 6),
                                          round(local.z * export_scale, 6),
                                          round(-local.y * export_scale, 6)]})
        records.append(effect)
    records.sort(key=lambda item: (item["host"], item["name"]))
    neon_parts.sort(key=lambda item: item["part"])
    payload = {"schema_version": 1, "coordinate_basis": "Blender (x,y,z) -> Roblox (x,z,-y)",
               "effects": records, "neon_parts": neon_parts,
               "limitations": ["El sidecar Luau debe agregarse y ejecutarse en Roblox Studio; FBX/GLB no transportan scripts ni luces del motor.",
                              "ParticleEmitter y superficies Neon no iluminan el entorno; use PointLight/SpotLight para luz real.",
                              "Los efectos se vinculan por nombre exacto de MeshPart; los nombres deben ser únicos."]}
    (output / "roblox-effects.json").write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n")
    lines = ["-- Generado por assetGenerator. Coloque este ModuleScript junto a la escena.",
             "-- require(module).apply(model) crea luces/VFX en la copia local del modelo.",
             "local Effects = {}", "local DATA = " + _luau_literal(payload), "",
             "local function rgb(hex)",
             "    return Color3.fromRGB(tonumber(string.sub(hex, 2, 3), 16), tonumber(string.sub(hex, 4, 5), 16), tonumber(string.sub(hex, 6, 7), 16))",
             "end", "", "function Effects.apply(model)",
             "    assert(model and model:IsA('Model'), 'Effects.apply expects a Model')",
             "    local parts = {}", "    for _, item in ipairs(model:GetDescendants()) do",
             "        if item:IsA('BasePart') then",
             "            parts[item.Name] = parts[item.Name] or {}",
             "            table.insert(parts[item.Name], item)", "        end", "    end",
             "    local function uniquePart(name)",
             "        local matches = parts[name]", "        assert(matches and #matches == 1, 'Expected one MeshPart named: ' .. name)",
             "        return matches[1]", "    end", "    local made = 0",
             "    for _, record in ipairs(DATA.effects) do",
             "        local host = uniquePart(record.host)",
             "        local attachment = Instance.new('Attachment')", "        attachment.Name = 'FX_' .. record.name",
             "        attachment.Position = Vector3.new(record.position_studs[1], record.position_studs[2], record.position_studs[3])",
             "        attachment.Parent = host", "        if record.kind == 'light' then",
             "            local light = Instance.new(record.light_type == 'spot' and 'SpotLight' or 'PointLight')",
             "            light.Name = record.name", "            light.Color = rgb(record.color)",
             "            light.Brightness = record.brightness", "            light.Range = record.range",
             "            light.Shadows = record.shadows", "            if light:IsA('SpotLight') then light.Angle = record.angle end",
             "            if light:IsA('SpotLight') then attachment.Orientation = Vector3.new(-90, 0, 0) end",
             "            light.Parent = attachment", "        elseif record.kind == 'particles' then",
             "            local emitter = Instance.new('ParticleEmitter')", "            emitter.Name = record.name",
             "            emitter.Texture = record.texture", "            emitter.Color = ColorSequence.new(rgb(record.color))",
             "            emitter.Rate = record.rate", "            emitter.Lifetime = NumberRange.new(record.lifetime[1], record.lifetime[2])",
             "            emitter.Speed = NumberRange.new(record.speed[1], record.speed[2])",
             "            emitter.Size = NumberSequence.new(record.size[1], record.size[2])",
             "            emitter.SpreadAngle = Vector2.new(record.spread, record.spread)",
             "            emitter.LightEmission = 0.7", "            emitter.LightInfluence = 0.15",
             "            emitter.EmissionDirection = Enum.NormalId.Top", "            emitter.Parent = attachment",
             "        end", "        made += 1", "    end", "    for _, record in ipairs(DATA.neon_parts) do",
             "        local part = uniquePart(record.part)",
             "        part.Material = Enum.Material.Neon", "        part.Color = rgb(record.color)", "        made += 1", "    end",
             "    return made", "end", "", "return Effects", ""]
    (output / "roblox-effects.luau").write_text("\n".join(lines))


def _luau_literal(value):
    if isinstance(value, dict):
        return "{" + ", ".join("[" + json.dumps(str(key)) + "] = " + _luau_literal(item)
                                for key, item in sorted(value.items())) + "}"
    if isinstance(value, list):
        return "{" + ", ".join(_luau_literal(item) for item in value) + "}"
    if isinstance(value, str):
        return json.dumps(value)
    if isinstance(value, bool):
        return "true" if value else "false"
    if value is None:
        return "nil"
    return repr(value)
