"""Blender authoring helpers and Roblox Luau sidecar generation for VFX."""
import json
import hashlib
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


def _host_id(obj):
    identifier = obj.get("assetgenerator_id")
    if not identifier:
        identifier = "ag-" + hashlib.sha256(obj.name.encode("utf-8")).hexdigest()[:20]
        obj["assetgenerator_id"] = identifier
    return str(identifier)


_FACE_DIRECTIONS = {
    "Top": (0, 0, 1), "Bottom": (0, 0, -1),
    "Left": (-1, 0, 0), "Right": (1, 0, 0),
    "Front": (0, 1, 0), "Back": (0, -1, 0),
}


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
    effect.setdefault("host_id", _host_id(parent))
    effect.setdefault("id", "{}::{}".format(effect["host_id"], name))
    obj["roblox_effect"] = json.dumps(effect, sort_keys=True)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def add_roblox_light(parent, name, kind="point", location=(0, 0, 0), color="#FFF1C1",
                     brightness=2.0, range_studs=16.0, angle=60.0, shadows=False,
                     direction=(0, 0, -1), face=None, profile="constant",
                     period=2.0, duty_cycle=0.5, seed=0, enabled=True):
    """Declare a real Roblox PointLight, SpotLight, or SurfaceLight.

    Light range/brightness are Roblox units. Blender LIGHT objects are not
    relied on for interchange; this marker becomes an executable Luau sidecar.
    `profile` is evaluated by Effects.update(model, elapsed_seconds) in Roblox.
    """
    if kind not in ("point", "spot", "surface"):
        raise ValueError("kind debe ser 'point', 'spot' o 'surface'")
    if not isinstance(shadows, bool):
        raise ValueError("shadows debe ser booleano")
    profiles = {"constant", "on_off", "pulse", "flicker", "color_cycle", "warning",
                "breathing", "random_flicker", "broken_lamp", "energy_surge", "sequential_lights"}
    if profile not in profiles:
        raise ValueError("profile debe ser uno de: " + ", ".join(sorted(profiles)))
    if not isinstance(enabled, bool):
        raise ValueError("enabled debe ser booleano")
    if face is not None and face not in _FACE_DIRECTIONS:
        raise ValueError("face debe ser Top, Bottom, Left, Right, Front o Back")
    if isinstance(seed, bool) or not isinstance(seed, int):
        raise ValueError("seed debe ser entero")
    period = _number(period, "period", 0.05, 3600)
    duty_cycle = _number(duty_cycle, "duty_cycle", 0, 1)
    from mathutils import Vector
    if len(direction) != 3 or any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) for v in direction):
        raise ValueError("direction debe contener tres números finitos")
    direction = Vector(_FACE_DIRECTIONS[face]) if kind == "surface" and face else Vector(direction)
    if direction.length < 1e-8:
        raise ValueError("direction no debe ser cero")
    direction.normalize()
    effect = {"kind": "light", "light_type": kind, "name": name,
              "direction_studs": [round(direction.x, 8), round(direction.z, 8), round(-direction.y, 8)],
              "color": _color(color), "brightness": _number(brightness, "brightness", 0, 50),
              "range": _number(range_studs, "range_studs", 0.1, 120),
              "angle": _number(angle, "angle", 1, 179), "shadows": shadows,
              "face": face, "profile": profile, "period": period,
              "duty_cycle": duty_cycle, "seed": seed, "enabled": enabled}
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
    if kind in ("spot", "surface"):
        preview_data.spot_size = math.radians(effect["angle"])
        preview_data.spot_blend = 0.35
    preview = bpy.data.objects.new("Preview_" + name, preview_data)
    bpy.context.scene.collection.objects.link(preview)
    preview.parent = parent
    preview.location = tuple(location)
    if kind in ("spot", "surface"):
        preview.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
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


def add_roblox_beam(parent0, parent1, name, start=(0, 0, 0), end=(0, 0, 0),
                    color="#35E7FF", width0=0.08, width1=0.0, brightness=1.0,
                    curve0=0.0, curve1=0.0, segments=12, enabled=True):
    """Connect two mesh-hosted local positions with a Roblox Beam."""
    if not isinstance(parent1, bpy.types.Object) or parent1.type != "MESH":
        raise ValueError("parent1 debe ser una malla Blender")
    if not isinstance(enabled, bool):
        raise ValueError("enabled debe ser booleano")
    if isinstance(segments, bool) or not isinstance(segments, int) or not 1 <= segments <= 100:
        raise ValueError("segments debe ser entero entre 1 y 100")
    def point(value, label):
        if len(value) != 3 or any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) for v in value):
            raise ValueError(label + " debe contener tres números finitos")
        return [float(v) for v in value]
    effect = {"kind": "beam", "name": name,
              "target_host": parent1.name, "target_position": point(end, "end"),
              "color": _color(color), "width0": _number(width0, "width0", 0, 100),
              "width1": _number(width1, "width1", 0, 100),
              "brightness": _number(brightness, "brightness", 0, 10),
              "curve0": _number(curve0, "curve0", -1000, 1000),
              "curve1": _number(curve1, "curve1", -1000, 1000),
              "segments": segments, "enabled": enabled}
    marker = _marker(parent0, name, point(start, "start"), effect)
    effect["target_host_id"] = _host_id(parent1)
    marker["roblox_effect"] = json.dumps(effect, sort_keys=True)
    return marker


def add_roblox_trail(parent, name, start=(-0.2, 0, 0), end=(0.2, 0, 0),
                     color="#35E7FF", width0=0.25, width1=0.0,
                     lifetime=0.35, enabled=True):
    """Declare a Roblox Trail between two local attachments on one mesh."""
    if not isinstance(enabled, bool):
        raise ValueError("enabled debe ser booleano")
    def point(value, label):
        if len(value) != 3 or any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) for v in value):
            raise ValueError(label + " debe contener tres números finitos")
        return [float(v) for v in value]
    effect = {"kind": "trail", "name": name,
              "end_position": point(end, "end"), "color": _color(color),
              "width0": _number(width0, "width0", 0, 100),
              "width1": _number(width1, "width1", 0, 100),
              "lifetime": _number(lifetime, "lifetime", 0.01, 20), "enabled": enabled}
    return _marker(parent, name, point(start, "start"), effect)


def mark_roblox_neon(obj, color="#35E7FF", enabled=True, off_color="#171C24"):
    """Mark a separate mesh part for Roblox Neon rendering and keep Blender emission."""
    if not isinstance(obj, bpy.types.Object) or obj.type != "MESH":
        raise ValueError("obj debe ser una malla separada que represente la superficie luminosa")
    hex_color = _color(color)
    if not isinstance(enabled, bool):
        raise ValueError("enabled debe ser booleano")
    off_color = _color(off_color)
    if obj.data.users > 1:
        obj.data = obj.data.copy()
    obj["roblox_neon"] = hex_color
    obj["roblox_neon_enabled"] = enabled
    obj["roblox_neon_off_color"] = off_color
    _host_id(obj)
    srgb = tuple(int(hex_color[i:i + 2], 16) / 255 for i in (1, 3, 5))
    rgb = tuple(channel / 12.92 if channel <= 0.04045 else
                ((channel + 0.055) / 1.055) ** 2.4 for channel in srgb)
    has_principled = any(slot.material and slot.material.use_nodes and
                         slot.material.node_tree and
                         slot.material.node_tree.nodes.get("Principled BSDF")
                         for slot in obj.material_slots)
    if not has_principled:
        neon_material = bpy.data.materials.new(obj.name + "_NeonMaterial")
        neon_material.use_nodes = True
        shader = neon_material.node_tree.nodes.get("Principled BSDF")
        shader.inputs['Base Color'].default_value = (*rgb, 1)
        shader.inputs['Emission Color'].default_value = (*rgb, 1)
        shader.inputs['Emission Strength'].default_value = 2.0
        neon_material.diffuse_color = (*rgb, 1)
        obj.data.materials.clear()
        obj.data.materials.append(neon_material)
        for polygon in obj.data.polygons:
            polygon.material_index = 0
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
            neon_parts.append({"part": obj.name, "host_id": _host_id(obj),
                               "color": _color(obj["roblox_neon"]),
                               "off_color": _color(obj.get("roblox_neon_off_color", "#171C24")),
                               "enabled": bool(obj.get("roblox_neon_enabled", True))})
        raw = obj.get("roblox_effect")
        if not raw:
            continue
        if obj.parent is None or obj.parent.type != "MESH":
            raise ValueError("El efecto {} debe ser hijo directo de una malla".format(obj.name))
        effect = json.loads(raw)
        parent_id = _host_id(obj.parent)
        effect["host_id"] = parent_id
        effect["id"] = "{}::{}".format(parent_id, effect["name"])
        key = (parent_id, effect["name"])
        if key in seen:
            raise ValueError("Efecto repetido en anfitrión: {} / {}".format(*key))
        seen.add(key)
        local = obj.location
        effect.update({"host": obj.parent.name, "host_id": parent_id,
                       # Blender Z-up to Roblox Y-up basis, with export scaling.
                       "position_studs": [round(local.x * export_scale, 6),
                                          round(local.z * export_scale, 6),
                                          round(-local.y * export_scale, 6)]})
        if "target_position" in effect:
            target_obj = bpy.data.objects.get(effect.get("target_host"))
            if target_obj is None or target_obj.type != "MESH":
                raise ValueError("No existe el anfitrión destino del efecto: " + str(effect.get("target_host")))
            effect["target_host_id"] = _host_id(target_obj)
            point = effect.pop("target_position")
            effect["target_position_studs"] = [round(point[0] * export_scale, 6),
                                               round(point[2] * export_scale, 6),
                                               round(-point[1] * export_scale, 6)]
        if "end_position" in effect:
            point = effect.pop("end_position")
            effect["end_position_studs"] = [round(point[0] * export_scale, 6),
                                            round(point[2] * export_scale, 6),
                                            round(-point[1] * export_scale, 6)]
        records.append(effect)
    records.sort(key=lambda item: (item["host"], item["name"]))
    neon_parts.sort(key=lambda item: item["part"])
    payload = {"schema_version": 1, "coordinate_basis": "Blender (x,y,z) -> Roblox (x,z,-y)",
               "effects": records, "neon_parts": neon_parts,
               "limitations": ["El sidecar Luau debe agregarse y ejecutarse en Roblox Studio; FBX/GLB no transportan scripts ni luces del motor.",
                              "ParticleEmitter y superficies Neon no iluminan el entorno; use PointLight/SpotLight/SurfaceLight para luz real.",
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
             "    local function uniquePart(name, stableId)",
             "        local stable = {}",
             "        if stableId then for _, item in ipairs(model:GetDescendants()) do if item:IsA('BasePart') and item:GetAttribute('AssetGeneratorHostId') == stableId then table.insert(stable, item) end end end",
             "        if #stable == 1 then return stable[1] end",
             "        assert(#stable == 0, 'Duplicate stable host id: ' .. tostring(stableId))",
             "        local matches = parts[name]", "        assert(matches and #matches == 1, 'Expected one MeshPart named: ' .. name)",
             "        return matches[1]", "    end",
             "    for _, record in ipairs(DATA.effects) do",
             "        uniquePart(record.host, record.host_id)",
             "        if record.target_host then uniquePart(record.target_host, record.target_host_id) end",
             "    end",
             "    for _, record in ipairs(DATA.neon_parts) do uniquePart(record.part, record.host_id) end",
             "    for _, record in ipairs(DATA.effects) do uniquePart(record.host, record.host_id):SetAttribute('AssetGeneratorHostId', record.host_id); if record.target_host then uniquePart(record.target_host, record.target_host_id):SetAttribute('AssetGeneratorHostId', record.target_host_id) end end",
             "    for _, record in ipairs(DATA.neon_parts) do uniquePart(record.part, record.host_id):SetAttribute('AssetGeneratorHostId', record.host_id) end",
             "    local made = 0",
             "    for _, record in ipairs(DATA.effects) do",
             "        local host = uniquePart(record.host, record.host_id)",
             "        for _, child in ipairs(host:GetChildren()) do",
             "            if child:GetAttribute('AssetGeneratorEffect') == record.id then child:Destroy() end",
             "        end",
             "        local target = record.target_host and uniquePart(record.target_host, record.target_host_id) or host",
             "        if target ~= host then for _, child in ipairs(target:GetChildren()) do if child:GetAttribute('AssetGeneratorEffect') == record.id then child:Destroy() end end end",
             "        local attachment = Instance.new('Attachment')", "        attachment.Name = 'FX_' .. record.name",
             "        attachment:SetAttribute('AssetGeneratorEffect', record.id)",
             "        attachment.Position = Vector3.new(record.position_studs[1], record.position_studs[2], record.position_studs[3])",
             "        attachment.Parent = host", "        if record.kind == 'light' then",
             "            local className = record.light_type == 'spot' and 'SpotLight' or (record.light_type == 'surface' and 'SurfaceLight' or 'PointLight')",
             "            local light = Instance.new(className)",
             "            light.Name = record.name", "            light.Color = rgb(record.color)",
             "            light.Brightness = record.brightness", "            light.Range = record.range",
             "            light.Shadows = record.shadows", "            light.Enabled = record.enabled",
             "            if light:IsA('SpotLight') or light:IsA('SurfaceLight') then light.Angle = record.angle end",
             "            if light:IsA('SpotLight') or light:IsA('SurfaceLight') then",
             "                local d = record.direction_studs or {0, -1, 0}",
             "                local direction = Vector3.new(d[1], d[2], d[3]).Unit",
             "                local up = math.abs(direction:Dot(Vector3.yAxis)) > 0.99 and Vector3.zAxis or Vector3.yAxis",
             "                attachment.CFrame = CFrame.lookAt(attachment.Position, attachment.Position + direction, up)",
             "                if light:IsA('SpotLight') then light.Face = Enum.NormalId.Front end",
             "            end",
             "            light:SetAttribute('AssetGeneratorEffect', record.id)",
             "            if record.profile ~= 'constant' then",
             "                light:SetAttribute('AssetGeneratorProfile', record.profile)",
             "                light:SetAttribute('AssetGeneratorBaseBrightness', record.brightness)",
             "                light:SetAttribute('AssetGeneratorBaseColor', rgb(record.color))",
             "                light:SetAttribute('AssetGeneratorPeriod', record.period)",
             "                light:SetAttribute('AssetGeneratorDuty', record.duty_cycle)",
             "                light:SetAttribute('AssetGeneratorSeed', record.seed)",
             "            end",
             "            light.Parent = attachment", "        elseif record.kind == 'particles' then",
             "            local emitter = Instance.new('ParticleEmitter')", "            emitter.Name = record.name",
             "            emitter.Texture = record.texture", "            emitter.Color = ColorSequence.new(rgb(record.color))",
             "            emitter.Rate = record.rate", "            emitter.Lifetime = NumberRange.new(record.lifetime[1], record.lifetime[2])",
             "            emitter.Speed = NumberRange.new(record.speed[1], record.speed[2])",
             "            emitter.Size = NumberSequence.new(record.size[1], record.size[2])",
             "            emitter.SpreadAngle = Vector2.new(record.spread, record.spread)",
             "            emitter.LightEmission = 0.7", "            emitter.LightInfluence = 0.15",
             "            emitter.EmissionDirection = Enum.NormalId.Top", "            emitter.Parent = attachment",
             "        elseif record.kind == 'beam' or record.kind == 'trail' then",
             "            local finish = Instance.new('Attachment')",
             "            finish.Name = 'FX_' .. record.name .. '_End'; finish:SetAttribute('AssetGeneratorEffect', record.id)",
             "            local p = record.kind == 'beam' and record.target_position_studs or record.end_position_studs",
             "            finish.Position = Vector3.new(p[1], p[2], p[3]); finish.Parent = target",
             "            if record.kind == 'beam' then",
             "                local beam = Instance.new('Beam'); beam.Name = record.name; beam.Attachment0 = attachment; beam.Attachment1 = finish",
             "                beam.Color = ColorSequence.new(rgb(record.color)); beam.Width0 = record.width0; beam.Width1 = record.width1",
             "                beam.Brightness = record.brightness; beam.CurveSize0 = record.curve0; beam.CurveSize1 = record.curve1",
             "                beam.Segments = record.segments; beam.Enabled = record.enabled; beam:SetAttribute('AssetGeneratorEffect', record.id); beam.Parent = host",
             "            else",
             "                local trail = Instance.new('Trail'); trail.Name = record.name; trail.Attachment0 = attachment; trail.Attachment1 = finish",
             "                trail.Color = ColorSequence.new(rgb(record.color)); trail.WidthScale = NumberSequence.new(record.width0, record.width1)",
             "                trail.Lifetime = record.lifetime; trail.Enabled = record.enabled; trail:SetAttribute('AssetGeneratorEffect', record.id); trail.Parent = host",
             "            end",
             "        end", "        made += 1", "    end", "    for _, record in ipairs(DATA.neon_parts) do",
             "        local part = uniquePart(record.part, record.host_id)",
             "        part.Material = record.enabled and Enum.Material.Neon or Enum.Material.SmoothPlastic",
             "        part.Color = record.enabled and rgb(record.color) or rgb(record.off_color)",
             "        part:SetAttribute('AssetGeneratorNeonColor', rgb(record.color))",
             "        part:SetAttribute('AssetGeneratorNeonOffColor', rgb(record.off_color))",
             "        part:SetAttribute('AssetGeneratorNeonEnabled', record.enabled)", "        made += 1", "    end",
             "    return made", "end", "",
             "-- Call once per frame (for example from one RunService.Heartbeat connection).",
             "-- One updater handles every profiled light; effects do not create per-light loops.",
             "function Effects.update(model, elapsedSeconds)",
             "    assert(model and model:IsA('Model'), 'Effects.update expects a Model')",
             "    assert(type(elapsedSeconds) == 'number', 'elapsedSeconds must be a number')",
             "    local lights = {}",
             "    for _, item in ipairs(model:GetDescendants()) do",
             "        if item:IsA('Light') and item:GetAttribute('AssetGeneratorProfile') then table.insert(lights, item) end",
             "    end",
             "    table.sort(lights, function(a,b) return tostring(a:GetAttribute('AssetGeneratorEffect')) < tostring(b:GetAttribute('AssetGeneratorEffect')) end)",
             "    local sequenceLights, sequenceIndex = {}, {}",
             "    for _, light in ipairs(lights) do if light:GetAttribute('AssetGeneratorProfile') == 'sequential_lights' then table.insert(sequenceLights, light) end end",
             "    for index, light in ipairs(sequenceLights) do sequenceIndex[light] = index end",
             "    for index, light in ipairs(lights) do",
             "        local profile = light:GetAttribute('AssetGeneratorProfile')",
             "        local base = light:GetAttribute('AssetGeneratorBaseBrightness') or light.Brightness",
             "        local baseColor = light:GetAttribute('AssetGeneratorBaseColor') or light.Color",
             "        local period = light:GetAttribute('AssetGeneratorPeriod') or 2",
             "        local phase = (elapsedSeconds % period) / period",
             "        local value = 1",
             "        if profile == 'on_off' then value = phase < (light:GetAttribute('AssetGeneratorDuty') or .5) and 1 or 0",
             "        elseif profile == 'pulse' or profile == 'breathing' then value = .15 + .85 * (.5 + .5 * math.sin(2 * math.pi * phase))",
             "        elseif profile == 'flicker' or profile == 'random_flicker' or profile == 'broken_lamp' then",
             "            local seed = light:GetAttribute('AssetGeneratorSeed') or 0",
             "            local noise = math.noise(elapsedSeconds * (profile == 'broken_lamp' and 13 or 6), seed, 0)",
             "            value = profile == 'broken_lamp' and (noise > .12 and 1 or 0) or (.55 + .45 * math.max(0, noise))",
             "        elseif profile == 'energy_surge' then value = .65 + .35 * math.max(0, math.sin(2 * math.pi * phase))",
             "        elseif profile == 'sequential_lights' then value = (math.floor(elapsedSeconds / period) % #sequenceLights) + 1 == sequenceIndex[light] and 1 or .12",
             "        elseif profile == 'color_cycle' then light.Color = Color3.fromHSV(phase, .82, 1)",
             "        elseif profile == 'warning' then light.Color = phase < .5 and Color3.fromRGB(255, 50, 30) or Color3.fromRGB(255, 190, 20) end",
             "        light.Brightness = base * value",
             "        if profile ~= 'color_cycle' and profile ~= 'warning' then light.Color = baseColor end",
             "        if profile == 'on_off' or profile == 'broken_lamp' then light.Enabled = value > 0 end",
             "    end",
             "end", "",
             "function Effects.setEnabled(model, enabled)",
             "    assert(model and model:IsA('Model'), 'Effects.setEnabled expects a Model')",
             "    assert(type(enabled) == 'boolean', 'enabled must be a boolean')",
             "    local changed = 0",
             "    for _, item in ipairs(model:GetDescendants()) do",
             "        if item:IsA('Light') and item:GetAttribute('AssetGeneratorEffect') then item.Enabled = enabled; changed += 1 end",
             "        if item:IsA('BasePart') and item:GetAttribute('AssetGeneratorNeonColor') then",
             "            local color = enabled and item:GetAttribute('AssetGeneratorNeonColor') or item:GetAttribute('AssetGeneratorNeonOffColor')",
             "            item.Material = enabled and Enum.Material.Neon or Enum.Material.SmoothPlastic",
             "            item.Color = color; item:SetAttribute('AssetGeneratorNeonEnabled', enabled); changed += 1",
             "        end",
             "    end",
             "    return changed",
             "end", "", "return Effects", ""]
    (output / "roblox-effects.luau").write_text("\n".join(lines))


def _luau_literal(value):
    if isinstance(value, dict):
        return "{" + ", ".join("[" + _luau_string(str(key)) + "] = " + _luau_literal(item)
                                for key, item in sorted(value.items())) + "}"
    if isinstance(value, list):
        return "{" + ", ".join(_luau_literal(item) for item in value) + "}"
    if isinstance(value, str):
        return _luau_string(value)
    if isinstance(value, bool):
        return "true" if value else "false"
    if value is None:
        return "nil"
    return repr(value)


def _luau_string(value):
    """Encode a Luau string, including control characters and UTF-8 text."""
    parts = ['"']
    for char in value:
        code = ord(char)
        if char == '\\':
            parts.append('\\\\')
        elif char == '"':
            parts.append('\\"')
        elif code < 32 or code == 127:
            parts.append('\\{:03d}'.format(code))
        else:
            parts.append(char)
    parts.append('"')
    return ''.join(parts)
