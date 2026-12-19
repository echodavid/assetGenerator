"""Generate a bounded, deterministic kinematic fragment playback module."""
from pathlib import Path
import json


def generate_destruction_config(config, output_path, label='destruction'):
    """Write an importable Luau config module from a canonical JSON payload."""
    payload = json.dumps(config, ensure_ascii=False, allow_nan=False,
                         separators=(',', ':'))
    level = ''
    closing = ']' + level + ']'
    while closing in payload:
        level += '='
        closing = ']' + level + ']'
    source = ('-- Generated {} config; edit asset.json instead.\n'.format(label) +
              'local HttpService = game:GetService("HttpService")\n' +
              'local payload = [' + level + '[' + payload + ']' + level + ']\n' +
              'return HttpService:JSONDecode(payload)\n')
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(source, encoding='utf-8')


def generate_destruction_runtime(output_path):
    """Write a standalone controller for prefractured Roblox BaseParts.

    Paths in the configuration are model-relative name arrays. Every segment
    must resolve uniquely. Offsets are local to each fragment's intact CFrame.
    """
    source = r'''-- Kinematic prefractured props. Does not simulate physical debris.
local RunService = game:GetService("RunService")
local Runtime = {}
local owners = setmetatable({}, {__mode = "k"})
local function finite(n)
    return type(n) == "number" and n == n and math.abs(n) < math.huge
end
local function resolve(root, path)
    assert(type(path) == "table" and #path > 0, "fragment path required")
    local current = root
    for _, name in ipairs(path) do
        assert(type(name) == "string" and #name > 0, "invalid path segment")
        local found
        for _, child in ipairs(current:GetChildren()) do
            if child.Name == name then
                assert(not found, "ambiguous path segment: " .. name)
                found = child
            end
        end
        assert(found, "missing path segment: " .. name)
        current = found
    end
    assert(current:IsA("BasePart"), "fragment must be a BasePart")
    return current
end
function Runtime.bind(model, spec)
    assert(RunService:IsServer(), "kinematic destruction must run on the server")
    assert(model and model:IsA("Model") and model:IsDescendantOf(workspace), "model must be in Workspace")
    assert(type(spec) == "table" and type(spec.fragments) == "table" and
        #spec.fragments > 0 and #spec.fragments <= 64, "fragment budget is 1..64")
    local parts, seen = {}, {}
    for _, entry in ipairs(spec.fragments) do
        assert(type(entry) == "table" and type(entry.keys) == "table" and #entry.keys >= 2 and #entry.keys <= 256,
            "fragment needs 2..256 keys")
        local part = resolve(model, entry.path)
        assert(not seen[part] and not owners[part], "fragment already bound")
        seen[part] = true
        local keys, previous = {}, -1
        for _, key in ipairs(entry.keys) do
            assert(type(key) == "table" and finite(key.time_s) and key.time_s >= 0 and key.time_s > previous and
                type(key.offset) == "table" and #key.offset == 3 and
                type(key.rotation) == "table" and #key.rotation == 3, "invalid fragment key")
            for i = 1, 3 do assert(finite(key.offset[i]) and finite(key.rotation[i]), "nonfinite fragment key") end
            previous = key.time_s
            table.insert(keys, {time = key.time_s, delta = CFrame.new(table.unpack(key.offset)) * CFrame.Angles(table.unpack(key.rotation))})
        end
        assert(keys[1].time == 0 and keys[1].delta == CFrame.identity, "first key must be intact pose at zero")
        table.insert(parts, {part = part, keys = keys, origin = part.CFrame, anchored = part.Anchored,
            collide = part.CanCollide, linear = part.AssemblyLinearVelocity, angular = part.AssemblyAngularVelocity})
    end
    for _, item in ipairs(parts) do owners[item.part] = true end
    local state, connection, destroyed = "intact", nil, false
    local controller = {}
    local function stop()
        if connection then connection:Disconnect(); connection = nil end
    end
    function controller:Play()
        assert(not destroyed and state == "intact", "reset before playing again")
        for _, item in ipairs(parts) do
            assert(item.part:IsDescendantOf(model), "fragment removed from model")
            item.part.Anchored = true
            item.part.CanCollide = false
        end
        state = "playing"
        local elapsed = 0
        connection = RunService.Heartbeat:Connect(function(dt)
            if not model:IsDescendantOf(workspace) then stop(); state = "interrupted"; return end
            elapsed += dt
            local complete = true
            for _, item in ipairs(parts) do
                local keys = item.keys
                local value = keys[#keys].delta
                if elapsed < keys[#keys].time then
                    complete = false
                    for i = 2, #keys do
                        if elapsed <= keys[i].time then
                            local a, b = keys[i-1], keys[i]
                            local t = (elapsed - a.time) / (b.time - a.time)
                            value = a.delta:Lerp(b.delta, math.clamp(t, 0, 1))
                            break
                        end
                    end
                end
                item.part.CFrame = item.origin * value
            end
            if complete then stop(); state = "settled" end
        end)
    end
    function controller:Reset()
        assert(not destroyed, "controller destroyed")
        stop()
        for _, item in ipairs(parts) do
            item.part.Anchored = true
            item.part.CFrame = item.origin
            item.part.CanCollide = item.collide
            item.part.Anchored = item.anchored
            if not item.anchored then
                item.part.AssemblyLinearVelocity = item.linear
                item.part.AssemblyAngularVelocity = item.angular
            end
        end
        state = "intact"
    end
    function controller:GetState() return state end
    function controller:Destroy()
        if destroyed then return end
        self:Reset()
        for _, item in ipairs(parts) do owners[item.part] = nil end
        destroyed = true
    end
    return controller
end
return Runtime
'''
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(source, encoding='utf-8')


def validate_destruction_spec(spec, exported_mesh_names):
    """Validate bounded local trajectories and unambiguous exported endpoints."""
    import math
    if not isinstance(spec, dict) or set(spec) != {'fragments'}:
        raise ValueError('destruction spec requires fragments')
    fragments = spec['fragments']
    if not isinstance(fragments, list) or not 1 <= len(fragments) <= 64:
        raise ValueError('destruction requires 1..64 fragments')
    names = list(exported_mesh_names)
    seen_paths, seen_nodes = set(), set()
    for fragment in fragments:
        if not isinstance(fragment, dict) or set(fragment) != {'path', 'keys'}:
            raise ValueError('fragment requires path and keys')
        path, keys = fragment['path'], fragment['keys']
        if (not isinstance(path, list) or not 1 <= len(path) <= 32 or
                any(not isinstance(item, str) or not item for item in path)):
            raise ValueError('fragment path must contain 1..32 names')
        if tuple(path) in seen_paths or path[-1] in seen_nodes or names.count(path[-1]) != 1:
            raise ValueError('fragment paths and exported mesh names must be unique')
        seen_paths.add(tuple(path))
        seen_nodes.add(path[-1])
        if not isinstance(keys, list) or not 2 <= len(keys) <= 256:
            raise ValueError('fragment requires 2..256 keys')
        previous = -1
        for key in keys:
            if not isinstance(key, dict) or set(key) != {'time_s', 'offset', 'rotation'}:
                raise ValueError('fragment key requires time_s, offset and rotation')
            time_s = key['time_s']
            if (isinstance(time_s, bool) or not isinstance(time_s, (int, float)) or
                    not math.isfinite(time_s) or time_s <= previous or time_s > 3600):
                raise ValueError('fragment key times must increase in 0..3600 seconds')
            for field in ('offset', 'rotation'):
                value = key[field]
                if (not isinstance(value, list) or len(value) != 3 or
                        any(isinstance(v, bool) or not isinstance(v, (int, float)) or
                            not math.isfinite(v) for v in value)):
                    raise ValueError('fragment transform vectors must be finite')
            previous = time_s
        if keys[0]['time_s'] != 0 or any(v != 0 for v in keys[0]['offset'] + keys[0]['rotation']):
            raise ValueError('first fragment key must be the intact pose at zero')
    return spec


def generate_physical_release_runtime(output_path):
    """Write a server controller for independent, initially anchored fragments."""
    source = r'''-- Server-authoritative release of independent prefractured parts.
local RunService = game:GetService("RunService")
local Runtime = {}
local owners = setmetatable({}, {__mode = "k"})
local function resolve(root, path)
    assert(type(path) == "table" and #path > 0, "fragment path required")
    local current = root
    for _, name in ipairs(path) do
        assert(type(name) == "string" and #name > 0, "invalid path")
        local found
        for _, child in ipairs(current:GetChildren()) do
            if child.Name == name then assert(not found, "ambiguous fragment path"); found = child end
        end
        assert(found, "fragment path not found: " .. name)
        current = found
    end
    assert(current:IsA("BasePart"), "fragment must be a BasePart")
    return current
end
function Runtime.bind(model, config)
    assert(RunService:IsServer(), "release must run on server")
    assert(model and model:IsA("Model") and model:IsDescendantOf(workspace), "model must be in Workspace")
    assert(type(config) == "table" and type(config.fragments) == "table" and
        #config.fragments > 0 and #config.fragments <= 32, "physical fragment budget is 1..32")
    local parts, seen, burstItems = {}, {}, {}
    for _, entry in ipairs(config.fragments) do
        assert(type(entry) == "table", "invalid fragment")
        local part = resolve(model, entry.path)
        assert(not seen[part] and not owners[part], "fragment already bound")
        assert(part.Anchored, "physical fragments must initially be anchored")
        assert(#part:GetConnectedParts(true) == 0, "physical fragments must be independent of joints")
        seen[part] = true
        local impulse = entry.impulse or {0, 0, 0}
        assert(type(impulse) == "table" and #impulse == 3, "impulse must contain three components")
        for i = 1, 3 do
            assert(type(impulse[i]) == "number" and impulse[i] == impulse[i] and
                math.abs(impulse[i]) < math.huge and math.abs(impulse[i]) <= 100,
                "impulse components must be finite and within 100 studs/s")
        end
        table.insert(parts, {part = part, origin = part.CFrame, collide = part.CanCollide,
            canTouch = part.CanTouch, canQuery = part.CanQuery, massless = part.Massless,
            collisionGroup = part.CollisionGroup, impulse = Vector3.new(table.unpack(impulse))})
    end
    assert(type(config.bursts or {}) == "table" and #(config.bursts or {}) <= 16,
        "particle burst budget is 0..16")
    local seenEmitters, burstTotal = {}, 0
    for _, burst in ipairs(config.bursts or {}) do
        assert(type(burst) == "table" and type(burst.id) == "string" and
            type(burst.count) == "number" and burst.count % 1 == 0 and
            burst.count >= 1 and burst.count <= 1000, "invalid particle burst")
        burstTotal = burstTotal + burst.count
        assert(burstTotal <= 2048, "particle burst total exceeds 2048")
        local found
        for _, item in ipairs(model:GetDescendants()) do
            if item:IsA("ParticleEmitter") and item:GetAttribute("AssetGeneratorEffect") == burst.id then
                assert(not found, "duplicate particle effect id: " .. burst.id)
                found = item
            end
        end
        assert(found and found:IsDescendantOf(model), "missing particle effect: " .. burst.id)
        assert(not found.Enabled and found.Rate == 0, "burst emitter must be disabled with Rate 0")
        assert(not seenEmitters[found] and not owners[found], "particle emitter already bound")
        seenEmitters[found] = true
        table.insert(burstItems, {emitter = found, id = burst.id, count = burst.count,
            enabled = found.Enabled})
    end
    for _, item in ipairs(parts) do owners[item.part] = true end
    for _, item in ipairs(burstItems) do owners[item.emitter] = true end
    local state, destroyed, settleConnection, stableElapsed = "intact", false, nil, 0
    local controller = {}
    function controller:Release()
        assert(not destroyed and state == "intact", "reset before release")
        for _, item in ipairs(parts) do
            assert(item.part:IsDescendantOf(model) and item.part.Anchored and
                #item.part:GetConnectedParts(true) == 0, "fragment changed since bind")
        end
        for _, item in ipairs(burstItems) do
            assert(item.emitter:IsDescendantOf(model) and not item.emitter.Enabled and
                item.emitter.Rate == 0, "particle emitter changed since bind: " .. item.id)
        end
        local ok, err = pcall(function()
            for _, item in ipairs(parts) do
                item.part.Anchored = false
                item.part:SetNetworkOwner(nil)
            end
            for _, item in ipairs(parts) do
                if item.impulse.Magnitude > 0 then
                    item.part:ApplyImpulse(item.impulse * item.part.AssemblyMass)
                end
            end
            for _, item in ipairs(burstItems) do item.emitter:Emit(item.count) end
        end)
        if not ok then
            for _, item in ipairs(burstItems) do pcall(function() item.emitter:Clear() end) end
            local restored = pcall(function()
                for _, item in ipairs(parts) do item.part.Anchored = true end
                for _, item in ipairs(parts) do
                    item.part.CFrame = item.origin
                    item.part.CanCollide = item.collide
                    item.part.CanTouch = item.canTouch
                    item.part.CanQuery = item.canQuery
                    item.part.Massless = item.massless
                    item.part.CollisionGroup = item.collisionGroup
                    item.part.AssemblyLinearVelocity = Vector3.zero
                    item.part.AssemblyAngularVelocity = Vector3.zero
                end
            end)
            state = restored and "intact" or "reset_failed"
            error("physical release failed: " .. tostring(err))
        end
        state = "released"
        stableElapsed = 0
        settleConnection = RunService.Heartbeat:Connect(function(dt)
            if not model:IsDescendantOf(workspace) then
                settleConnection:Disconnect(); settleConnection = nil
                state = "interrupted"
                return
            end
            local settled = true
            for _, item in ipairs(parts) do
                if not item.part:IsDescendantOf(model) then
                    settleConnection:Disconnect(); settleConnection = nil
                    state = "interrupted"
                    return
                end
                if item.part.AssemblyLinearVelocity.Magnitude > 0.1 or
                        item.part.AssemblyAngularVelocity.Magnitude > 0.1 then
                    settled = false
                    break
                end
            end
            stableElapsed = settled and stableElapsed + dt or 0
            if stableElapsed >= 0.75 then
                settleConnection:Disconnect(); settleConnection = nil
                state = "settled"
            end
        end)
    end
    function controller:Reset()
        assert(not destroyed, "controller destroyed")
        if settleConnection then settleConnection:Disconnect(); settleConnection = nil end
        for _, item in ipairs(burstItems) do item.emitter:Clear() end
        for _, item in ipairs(parts) do item.part.Anchored = true end
        for _, item in ipairs(parts) do
            item.part.CFrame = item.origin
            item.part.AssemblyLinearVelocity = Vector3.zero
            item.part.AssemblyAngularVelocity = Vector3.zero
            item.part.CanCollide = item.collide
            item.part.CanTouch = item.canTouch
            item.part.CanQuery = item.canQuery
            item.part.Massless = item.massless
            item.part.CollisionGroup = item.collisionGroup
            item.part.Anchored = true
        end
        for _, item in ipairs(burstItems) do item.emitter.Enabled = item.enabled end
        state = "intact"
    end
    function controller:GetState() return state end
    function controller:Destroy()
        if destroyed then return end
        self:Reset()
        for _, item in ipairs(parts) do owners[item.part] = nil end
        for _, item in ipairs(burstItems) do owners[item.emitter] = nil end
        destroyed = true
    end
    return controller
end
return Runtime
'''
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(source, encoding='utf-8')


def validate_physical_release_spec(spec, exported_mesh_names, kinematic_spec=None,
                                   exported_effects=None):
    """Check fragment ownership and bind optional bounded particle bursts."""
    if not isinstance(spec, dict) or set(spec) - {'fragments', 'bursts'} or 'fragments' not in spec:
        raise ValueError('physical release requires fragments and optional bursts')
    fragments = spec['fragments']
    if not isinstance(fragments, list) or not 1 <= len(fragments) <= 32:
        raise ValueError('physical release requires 1..32 fragments')
    names = list(exported_mesh_names)
    used = set()
    kinematic = {entry['path'][-1] for entry in (kinematic_spec or {}).get('fragments', [])}
    for fragment in fragments:
        if not isinstance(fragment, dict) or set(fragment) - {'path', 'impulse'} or 'path' not in fragment:
            raise ValueError('physical fragment requires path and optional impulse')
        path = fragment['path']
        if (not isinstance(path, list) or not 1 <= len(path) <= 32 or
                any(not isinstance(name, str) or not name for name in path)):
            raise ValueError('physical fragment path must contain 1..32 names')
        node = path[-1]
        if node in used or node in kinematic or names.count(node) != 1:
            raise ValueError('physical fragment is ambiguous or owned by another controller: ' + node)
        used.add(node)
        impulse = fragment.get('impulse', [0, 0, 0])
        import math
        if (not isinstance(impulse, list) or len(impulse) != 3 or
                any(isinstance(value, bool) or not isinstance(value, (int, float)) or
                    not math.isfinite(value) or abs(value) > 100 for value in impulse)):
            raise ValueError('physical fragment impulse must be a finite velocity vector within 100 studs/s: ' + node)
    bursts = spec.get('bursts', [])
    if not isinstance(bursts, list) or len(bursts) > 16:
        raise ValueError('physical release bursts must be a list of at most 16 records')
    effects_by_id = {record.get('id'): record for record in (exported_effects or [])
                     if isinstance(record, dict) and isinstance(record.get('id'), str)}
    seen_bursts, burst_total = set(), 0
    for burst in bursts:
        if (not isinstance(burst, dict) or set(burst) != {'id', 'count'} or
                not isinstance(burst.get('id'), str) or not burst['id'] or
                burst['id'] in seen_bursts or isinstance(burst.get('count'), bool) or
                not isinstance(burst.get('count'), int) or not 1 <= burst['count'] <= 1000):
            raise ValueError('particle bursts require unique id and count in 1..1000')
        burst_total += burst['count']
        if burst_total > 2048:
            raise ValueError('particle burst total must not exceed 2048')
        record = effects_by_id.get(burst['id'])
        if (record is None or record.get('kind') != 'particles' or
                record.get('enabled') is not False or record.get('rate') != 0):
            raise ValueError('burst id must target a disabled zero-rate particle effect: ' + burst['id'])
        seen_bursts.add(burst['id'])
    return spec


def generate_hybrid_destruction_runtime(output_path):
    """Write a coordinator for separately bound physical and kinematic groups."""
    source = r'''-- Hybrid coordinator. Pass the two generated modules and decoded configs.
local Runtime = {}
function Runtime.bind(model, kinematicModule, kinematicConfig, physicalModule, physicalConfig)
    assert(type(kinematicModule) == "table" and type(physicalModule) == "table", "modules required")
    local animated = kinematicModule.bind(model, kinematicConfig)
    local ok, physical = pcall(function() return physicalModule.bind(model, physicalConfig) end)
    if not ok then
        animated:Destroy()
        error(physical)
    end
    local controller = {}
    local state, destroyed = "intact", false
    function controller:Play()
        assert(not destroyed and state == "intact", "reset before replay")
        local success, err = pcall(function()
            animated:Play()
            physical:Release()
        end)
        if not success then
            local restoredAnimated, animatedError = pcall(function() animated:Reset() end)
            local restoredPhysical, physicalError = pcall(function() physical:Reset() end)
            state = (restoredAnimated and restoredPhysical) and "intact" or "reset_failed"
            error("hybrid start failed: " .. tostring(err) .. "; reset: " ..
                tostring(animatedError) .. ", " .. tostring(physicalError))
        end
        state = "playing"
    end
    function controller:Reset()
        assert(not destroyed, "controller destroyed")
        local a, ae = pcall(function() animated:Reset() end)
        local b, be = pcall(function() physical:Reset() end)
        state = (a and b) and "intact" or "reset_failed"
        if not a or not b then error("hybrid reset failed: " .. tostring(ae) .. ", " .. tostring(be)) end
    end
    function controller:GetState()
        if state == "playing" then
            local animationOk, animationState = pcall(function() return animated:GetState() end)
            local physicalOk, physicalState = pcall(function() return physical:GetState() end)
            if not animationOk or not physicalOk or type(animationState) ~= "string" or
                type(physicalState) ~= "string" then
                state = "controller_error"
            elseif animationState == "reset_failed" or physicalState == "reset_failed" then
                state = "reset_failed"
            elseif animationState == "interrupted" or physicalState == "interrupted" then
                state = "interrupted"
            elseif animationState == "settled" and physicalState == "settled" then
                state = "settled"
            elseif animationState == "settled" and physicalState == "released" then
                return "kinematic_settled"
            elseif animationState == "playing" and physicalState == "settled" then
                return "physical_settled"
            elseif animationState ~= "playing" or physicalState ~= "released" then
                state = "controller_error"
            end
        end
        return state
    end
    function controller:Destroy()
        if destroyed then return end
        local a, ae = pcall(function() animated:Destroy() end)
        local b, be = pcall(function() physical:Destroy() end)
        destroyed = a and b
        state = destroyed and "destroyed" or "destroy_failed"
        if not destroyed then error("hybrid destroy failed: " .. tostring(ae) .. ", " .. tostring(be)) end
    end
    return controller
end
return Runtime
'''
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(source, encoding='utf-8')
