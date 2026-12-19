"""Generate an idempotent Roblox assembly module from explicit joint metadata."""
import math
from pathlib import Path


def _luau_string(value):
    escaped = []
    for char in str(value):
        codepoint = ord(char)
        if char == '\\':
            escaped.append('\\\\')
        elif char == '"':
            escaped.append('\\"')
        elif char == '\n':
            escaped.append('\\n')
        elif char == '\r':
            escaped.append('\\r')
        elif codepoint < 32 or codepoint == 127:
            escaped.append('\\{:03d}'.format(codepoint))
        else:
            escaped.append(char)
    return '"' + ''.join(escaped) + '"'


def _cframe_components(position, quaternion):
    import math
    values = list(position) + list(quaternion)
    if len(position) != 3 or len(quaternion) != 4 or any(
            isinstance(value, bool) or not isinstance(value, (int, float)) or
            not math.isfinite(value) for value in values):
        raise ValueError('Attachment frame requiere posición y quaternion finitos')
    x, y, z, qx, qy, qz, qw = map(float, values)
    magnitude = (qx*qx + qy*qy + qz*qz + qw*qw) ** 0.5
    if magnitude < 1e-8:
        raise ValueError('Quaternion de Attachment no puede ser cero')
    qx, qy, qz, qw = (value / magnitude for value in (qx, qy, qz, qw))
    matrix = [1 - 2*(qy*qy + qz*qz), 2*(qx*qy - qz*qw), 2*(qx*qz + qy*qw),
              2*(qx*qy + qz*qw), 1 - 2*(qx*qx + qz*qz), 2*(qy*qz - qx*qw),
              2*(qx*qz - qy*qw), 2*(qy*qz + qx*qw), 1 - 2*(qx*qx + qy*qy)]
    return [x, y, z] + matrix


def _attachment_components(frame, label):
    if not isinstance(frame, (list, tuple)) or len(frame) != 2:
        raise ValueError(label + ' requiere [position_studs, rotation_quaternion_xyzw]')
    try:
        return _cframe_components(frame[0], frame[1])
    except (TypeError, ValueError) as error:
        raise ValueError(label + ' inválido: ' + str(error)) from error


def generate_roblox_assembly(joints, output_path, root_part=None, colliders=None,
                             noncolliders=None):
    """Write an idempotent Studio recipe for joints, root, and collision parts."""
    if not isinstance(joints, list):
        raise ValueError('roblox_joints debe ser una lista')
    if root_part is not None and (not isinstance(root_part, str) or not root_part):
        raise ValueError('root_part debe ser un nombre no vacío o None')
    if colliders is None:
        colliders = []
    if (not isinstance(colliders, list) or
            any(not isinstance(name, str) or not name for name in colliders) or
            len(colliders) != len(set(colliders))):
        raise ValueError('colliders debe ser una lista de nombres únicos no vacíos')
    if noncolliders is None:
        noncolliders = []
    if (not isinstance(noncolliders, list) or
            any(not isinstance(name, str) or not name for name in noncolliders) or
            len(noncolliders) != len(set(noncolliders)) or
            set(noncolliders).intersection(colliders)):
        raise ValueError('noncolliders debe contener nombres únicos y no solaparse con colliders')
    ids = set()
    part_pairs = set()
    records = []
    owned_attachments = {}
    owned_attachment_frames = {}
    allowed_classes = {'Motor6D', 'WeldConstraint'}
    for joint in joints:
        if not isinstance(joint, dict):
            raise ValueError('Cada roblox_joint debe ser un objeto')
        identifier = joint.get('id')
        joint_class = joint.get('class')
        part0, part1 = joint.get('part0'), joint.get('part1')
        if (not isinstance(identifier, str) or not identifier or identifier in ids or
                joint_class not in allowed_classes or
                not isinstance(part0, str) or not part0 or
                not isinstance(part1, str) or not part1 or part0 == part1):
            raise ValueError('roblox_joints requiere id único, clase válida y partes distintas')
        ids.add(identifier)
        part_pair = frozenset((part0, part1))
        if part_pair in part_pairs:
            raise ValueError('Más de un joint conecta el mismo par de partes: {} ↔ {}'.format(
                part0, part1))
        part_pairs.add(part_pair)
        record = {'id': identifier, 'class': joint_class, 'part0': part0, 'part1': part1}
        if joint_class == 'Motor6D':
            attachment0, attachment1 = joint.get('attachment0'), joint.get('attachment1')
            if (not isinstance(attachment0, str) or not attachment0 or
                    not isinstance(attachment1, str) or not attachment1 or
                    attachment0 == attachment1):
                raise ValueError('Motor6D requiere attachment0 y attachment1 distintos')
            if 'attachment0_frame' not in joint or 'attachment1_frame' not in joint:
                raise ValueError('Motor6D requiere los frames locales de sus attachments')
            record.update({'attachment0': attachment0, 'attachment1': attachment1,
                           'frame0': _attachment_components(joint['attachment0_frame'], 'attachment0_frame'),
                           'frame1': _attachment_components(joint['attachment1_frame'], 'attachment1_frame')})
            for attachment_name, part_name, frame in (
                    (attachment0, part0, record['frame0']),
                    (attachment1, part1, record['frame1'])):
                previous_part = owned_attachments.setdefault(attachment_name, part_name)
                if previous_part != part_name:
                    raise ValueError('Un Attachment lógico no puede pertenecer a dos partes: ' + attachment_name)
                previous_frame = owned_attachment_frames.setdefault(attachment_name, frame)
                if any(abs(first - second) > 1e-6
                       for first, second in zip(previous_frame, frame)):
                    raise ValueError('Un Attachment lógico no puede tener frames distintos: ' +
                                     attachment_name)
        records.append(record)
    # JSON strings used as Lua strings only contain JSON escapes; convert the
    # array through a Luau literal to avoid relying on a JSON decoder at runtime.
    def literal(value):
        if isinstance(value, dict):
            return '{' + ', '.join('[' + _luau_string(key) + '] = ' + literal(item)
                                   for key, item in value.items()) + '}'
        if isinstance(value, list):
            return '{' + ', '.join(literal(item) for item in value) + '}'
        if isinstance(value, str):
            return _luau_string(value)
        if isinstance(value, bool):
            return 'true' if value else 'false'
        if isinstance(value, (int, float)) and math.isfinite(value):
            return repr(value)
        raise ValueError('Tipo Luau no soportado')
    data = literal(records)
    collision_policy = literal(
        [{'name': name, 'can_collide': True} for name in colliders] +
        [{'name': name, 'can_collide': False} for name in noncolliders])
    joint_ownership = literal({record['id']: {'class': record['class'],
                                               'part0': record['part0'],
                                               'part1': record['part1']}
                              for record in records})
    attachment_ownership = literal(owned_attachments)
    root_literal = 'nil' if root_part is None else _luau_string(root_part)
    source = '''-- Generated from asset.json rigid joints/root. Names must map uniquely in Studio.
local Assembly = {}
local JOINTS = %s
local ROOT_PART = %s
local COLLISION_POLICY = %s
local OWNED_JOINTS = %s
local OWNED_ATTACHMENTS = %s
local COLLISION_MARKER = "AssetGeneratorCollisionConfigured"
local COLLISION_ORIGINAL = "AssetGeneratorCollisionOriginalCanCollide"

local function uniqueDescendant(model, predicate, label)
    local found = nil
    for _, item in ipairs(model:GetDescendants()) do
        if predicate(item) then
            assert(found == nil, "Ambiguous Roblox assembly mapping: " .. label)
            found = item
        end
    end
    assert(found ~= nil, "Missing Roblox assembly mapping: " .. label)
    return found
end

local function findPart(model, name)
    return uniqueDescendant(model, function(item)
        return item:IsA("BasePart") and item.Name == name
    end, "BasePart " .. name)
end

local function ensureAttachment(model, part, name, components)
    local found = nil
    for _, item in ipairs(model:GetDescendants()) do
        if item:IsA("Attachment") and item.Name == name then
            assert(found == nil, "Ambiguous Roblox attachment mapping: " .. name)
            found = item
        end
    end
    if found then
        assert(found:GetAttribute("AssetGeneratorAssemblyAttachmentId") == name,
               "Attachment name is already used by a non-generated instance: " .. name)
        assert(found.Parent == part, "Attachment belongs to the wrong BasePart: " .. name)
    else
        found = Instance.new("Attachment")
        found.Name = name
        found:SetAttribute("AssetGeneratorAssemblyAttachmentId", name)
        found.Parent = part
    end
    found.CFrame = CFrame.new(components[1], components[2], components[3],
        components[4], components[5], components[6], components[7],
        components[8], components[9], components[10], components[11], components[12])
    return found
end

local function preflightAttachment(model, part, name)
    local found = nil
    for _, item in ipairs(model:GetDescendants()) do
        if item:IsA("Attachment") and item.Name == name then
            assert(found == nil, "Ambiguous Roblox attachment mapping: " .. name)
            found = item
        end
    end
    if found then
        assert(found:GetAttribute("AssetGeneratorAssemblyAttachmentId") == name,
               "Attachment name is already used by a non-generated instance: " .. name)
        assert(found.Parent == part, "Attachment belongs to the wrong BasePart: " .. name)
        for _, item in ipairs(model:GetDescendants()) do
            local ok0, attachment0 = pcall(function() return item.Attachment0 end)
            local ok1, attachment1 = pcall(function() return item.Attachment1 end)
            assert(not (ok0 and attachment0 == found) and
                   not (ok1 and attachment1 == found),
                   "Generated Attachment is referenced by another constraint: " .. name)
        end
    end
    return found
end

function Assembly.apply(model)
    assert(model and model:IsA("Model"), "Assembly.apply expects a Model")
    local collisionParts = {}
    for _, policy in ipairs(COLLISION_POLICY) do
        local part = findPart(model, policy.name)
        local marker = part:GetAttribute(COLLISION_MARKER)
        local original = part:GetAttribute(COLLISION_ORIGINAL)
        if marker == true then
            assert(type(original) == "boolean",
                   "Generated collision state is damaged: " .. policy.name)
        else
            assert(marker == nil and original == nil,
                   "Reserved collision state is already used: " .. policy.name)
        end
        table.insert(collisionParts, part)
    end
    local rootPart = ROOT_PART and findPart(model, ROOT_PART) or nil
    local rootState = ROOT_PART and model:FindFirstChild("AssetGeneratorPrimaryPartState") or nil
    if rootState then
        assert(rootState:IsA("ObjectValue") and
               rootState:GetAttribute("AssetGeneratorAssemblyPrimaryPartState") == true and
               (rootState.Value == nil or
                (rootState.Value:IsA("BasePart") and rootState.Value:IsDescendantOf(model))),
               "PrimaryPart state name is already in use")
    end
    local resolvedJoints = {}
    for _, spec in ipairs(JOINTS) do
        local part0 = findPart(model, spec.part0)
        local part1 = findPart(model, spec.part1)
        assert(part0 ~= part1, "Joint endpoints resolved to the same part")
        local existing = nil
        for _, item in ipairs(model:GetDescendants()) do
            if item:GetAttribute("AssetGeneratorJointId") == spec.id then
                assert(existing == nil, "Duplicate generated joint id: " .. spec.id)
                existing = item
            end
        end
        if existing then
            assert(existing:IsA("Motor6D") or existing:IsA("WeldConstraint"),
                   "Generated joint id is attached to a non-joint instance: " .. spec.id)
            assert(existing.ClassName == spec.class, "Generated joint class changed: " .. spec.id)
            assert(existing.Name == spec.id and existing.Parent == part0 and
                   existing.Part0 == part0 and existing.Part1 == part1,
                   "Generated joint endpoints changed: " .. spec.id)
        end
        if spec.class == "Motor6D" then
            preflightAttachment(model, part0, spec.attachment0)
            preflightAttachment(model, part1, spec.attachment1)
        end
        table.insert(resolvedJoints, {spec = spec, part0 = part0,
                                      part1 = part1, existing = existing})
    end
    if ROOT_PART then
        if not rootState then
            rootState = Instance.new("ObjectValue")
            rootState.Name = "AssetGeneratorPrimaryPartState"
            rootState:SetAttribute("AssetGeneratorAssemblyPrimaryPartState", true)
            rootState.Value = model.PrimaryPart
            rootState.Parent = model
        end
        model.PrimaryPart = rootPart
    end
    local created = 0
    for _, resolved in ipairs(resolvedJoints) do
        local spec, part0, part1, existing = resolved.spec, resolved.part0,
                                             resolved.part1, resolved.existing
        if existing then
            if spec.class == "Motor6D" then
                local attachment0 = ensureAttachment(model, part0, spec.attachment0, spec.frame0)
                local attachment1 = ensureAttachment(model, part1, spec.attachment1, spec.frame1)
                existing.C0 = attachment0.CFrame
                existing.C1 = attachment1.CFrame
            end
        else
            local joint = Instance.new(spec.class)
            joint.Name = spec.id
            joint:SetAttribute("AssetGeneratorJointId", spec.id)
            joint.Part0 = part0
            joint.Part1 = part1
            if spec.class == "Motor6D" then
                local attachment0 = ensureAttachment(model, part0, spec.attachment0, spec.frame0)
                local attachment1 = ensureAttachment(model, part1, spec.attachment1, spec.frame1)
                joint.C0 = attachment0.CFrame
                joint.C1 = attachment1.CFrame
            end
            joint.Parent = part0
            created += 1
        end
    end
    for _, part in ipairs(collisionParts) do
        if part:GetAttribute(COLLISION_MARKER) == nil then
            part:SetAttribute(COLLISION_ORIGINAL, part.CanCollide)
            part:SetAttribute(COLLISION_MARKER, true)
        end
    end
    for index, part in ipairs(collisionParts) do
        part.CanCollide = COLLISION_POLICY[index].can_collide
    end
    return created
end

function Assembly.remove(model)
    assert(model and model:IsA("Model"), "Assembly.remove expects a Model")
    local collisionStates = {}
    local jointsToRemove = {}
    local attachmentsToRemove = {}
    local seenJointIds = {}
    local seenAttachmentIds = {}
    local jointRemovalSet = {}
    local ownedRootState = model:FindFirstChild("AssetGeneratorPrimaryPartState")
    if ownedRootState then
        assert(ownedRootState:IsA("ObjectValue") and
               ownedRootState:GetAttribute("AssetGeneratorAssemblyPrimaryPartState") == true and
               (ownedRootState.Value == nil or
                (ownedRootState.Value:IsA("BasePart") and ownedRootState.Value:IsDescendantOf(model))),
               "PrimaryPart state name is already in use")
    end
    for _, item in ipairs(model:GetDescendants()) do
        local marker = item:GetAttribute(COLLISION_MARKER)
        local original = item:GetAttribute(COLLISION_ORIGINAL)
        if marker == true then
            assert(item:IsA("BasePart") and type(original) == "boolean",
                   "Generated collider state is damaged")
            table.insert(collisionStates, {part = item, original = original})
        else
            assert(marker == nil and original == nil,
                   "Reserved collider state is damaged or used by another instance")
        end
        local jointId = item:GetAttribute("AssetGeneratorJointId")
        if jointId ~= nil then
            local spec = OWNED_JOINTS[jointId]
            assert(spec and not seenJointIds[jointId],
                   "Unknown or duplicate generated joint id: " .. tostring(jointId))
            local expectedPart0 = findPart(model, spec.part0)
            local expectedPart1 = findPart(model, spec.part1)
            assert((item:IsA("Motor6D") or item:IsA("WeldConstraint")) and
                   item.ClassName == spec.class and item.Name == spec.id and
                   item.Parent and item.Part0 and item.Part1 and
                   item.Parent == item.Part0 and
                   item.Part0 == expectedPart0 and item.Part1 == expectedPart1,
                   "Generated joint ownership does not match its declaration: " .. jointId)
            seenJointIds[jointId] = true
            jointRemovalSet[item] = true
            table.insert(jointsToRemove, item)
        end
        local attachmentId = item:GetAttribute("AssetGeneratorAssemblyAttachmentId")
        if attachmentId ~= nil then
            local expectedParentName = OWNED_ATTACHMENTS[attachmentId]
            assert(expectedParentName and not seenAttachmentIds[attachmentId] and
                   item:IsA("Attachment"),
                   "Generated attachment ownership does not match its declaration: " ..
                   tostring(attachmentId))
            local expectedParent = findPart(model, expectedParentName)
            assert(item.Parent == expectedParent,
                   "Generated attachment parent does not match its declaration: " .. attachmentId)
            seenAttachmentIds[attachmentId] = true
            table.insert(attachmentsToRemove, item)
        end
    end
    for _, attachment in ipairs(attachmentsToRemove) do
        for _, candidate in ipairs(model:GetDescendants()) do
            if not jointRemovalSet[candidate] then
                local ok0, attachment0 = pcall(function() return candidate.Attachment0 end)
                local ok1, attachment1 = pcall(function() return candidate.Attachment1 end)
                assert(not (ok0 and attachment0 == attachment) and
                       not (ok1 and attachment1 == attachment),
                       "Cannot remove an Attachment referenced by another constraint")
            end
        end
    end
    for _, state in ipairs(collisionStates) do
        state.part.CanCollide = state.original
        state.part:SetAttribute(COLLISION_MARKER, nil)
        state.part:SetAttribute(COLLISION_ORIGINAL, nil)
    end
    if ownedRootState then
        model.PrimaryPart = ownedRootState.Value
        ownedRootState:Destroy()
    end
    for _, item in ipairs(jointsToRemove) do item:Destroy() end
    for _, item in ipairs(attachmentsToRemove) do
        if item.Parent then item:Destroy() end
    end
    return #jointsToRemove + #attachmentsToRemove
end

return Assembly
''' % (data, root_literal, collision_policy, joint_ownership, attachment_ownership)
    Path(output_path).write_text(source)
    return records
