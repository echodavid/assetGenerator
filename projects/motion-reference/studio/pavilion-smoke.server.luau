-- Place this Script in Workspace.AssetGeneratorPavilionSmoke beside the
-- imported collapse-pavilion model and generated ModuleScripts.
local package = script.Parent
local model = package:WaitForChild("collapse-pavilion")
local function module(name)
	return require(package:WaitForChild(name))
end

local controller, cloneController, clone, floor, effects
local function fail(message)
	error("[AssetGenerator] pavilion smoke: " .. message, 2)
end

local function waitForSettled(target, timeout)
	local deadline = os.clock() + timeout
	local last = target:GetState()
	while last ~= "settled" and os.clock() < deadline do
		task.wait(0.05)
		last = target:GetState()
		assert(last ~= "interrupted" and last ~= "controller_error" and last ~= "reset_failed",
			"unexpected controller state: " .. tostring(last))
	end
	assert(last == "settled", "collapse did not settle before timeout; state=" .. tostring(last))
end

local function fragmentsAtRest(targetModel, config)
	local snapshots = {}
	for _, entry in ipairs(config.fragments) do
		local current = targetModel
		for _, name in ipairs(entry.path) do current = current:WaitForChild(name) end
		assert(current:IsA("BasePart"), "fragment path is not a BasePart")
		snapshots[current] = {cframe = current.CFrame, anchored = current.Anchored}
	end
	return snapshots
end

local function assertReleaseVelocities(targetModel, config)
	for _, entry in ipairs(config.fragments) do
		local current = targetModel
		for _, name in ipairs(entry.path) do current = current:WaitForChild(name) end
		local expected = Vector3.new(table.unpack(entry.impulse or {0, 0, 0}))
		if expected.Magnitude > 0 then
			assert((current.AssemblyLinearVelocity - expected).Magnitude < 0.15,
				"fragment launch direction differs from configured impulse: " .. current.Name)
		end
	end
end

local function assertRestored(snapshots)
	for part, snapshot in pairs(snapshots) do
		assert(part.Parent and part.Anchored == snapshot.anchored, "fragment anchoring was not restored")
		assert((part.Position - snapshot.cframe.Position).Magnitude < 0.05,
			"fragment did not return to its intact position: " .. part.Name)
		assert(part.AssemblyLinearVelocity.Magnitude < 0.05 and
			part.AssemblyAngularVelocity.Magnitude < 0.05, "fragment retained velocity after reset")
	end
end

local ok, failure = xpcall(function()
	assert(model:IsDescendantOf(workspace), "imported model must be parented in Workspace")
	local kinematicConfig = module("destruction-runtime-config")
	local physicalConfig = module("physical-release-config")
	effects = module("roblox-effects")
	local kinematic = module("destruction-runtime")
	local physical = module("physical-release")
	local hybrid = module("hybrid-destruction")
	effects.apply(model)
	local kinematicSnapshot = fragmentsAtRest(model, kinematicConfig)
	local physicalSnapshot = fragmentsAtRest(model, physicalConfig)
	for part, snapshot in pairs(physicalSnapshot) do
		assert(snapshot.anchored, "physical fragment must import anchored: " .. part.Name)
		assert(#part:GetConnectedParts(true) == 0, "physical fragment must be independent: " .. part.Name)
	end

	local bounds, size = model:GetBoundingBox()
	floor = Instance.new("Part")
	floor.Name = "AssetGeneratorSmokeFloor"
	floor.Anchored = true
	floor.Transparency = 1
	floor.Size = Vector3.new(size.X * 2 + 12, 1, size.Z + 8)
	floor.CFrame = CFrame.new(bounds.Position.X, bounds.Position.Y - size.Y / 2 - 0.5,
		bounds.Position.Z)
	floor.Parent = package

	local function bind(targetModel)
		effects.apply(targetModel)
		return hybrid.bind(targetModel, kinematic, kinematicConfig, physical, physicalConfig)
	end
	controller = bind(model)
	clone = model:Clone()
	clone.Name = "collapse-pavilion-copy"
	clone.Parent = package
	clone:PivotTo(model:GetPivot() + Vector3.new(size.X + 3, 0, 0))
	cloneController = bind(clone)
	local cloneKinematicSnapshot = fragmentsAtRest(clone, kinematicConfig)
	local clonePhysicalSnapshot = fragmentsAtRest(clone, physicalConfig)

	controller:Play()
	assertReleaseVelocities(model, physicalConfig)
	task.wait(0.3)
	assert(controller:GetState() ~= "intact", "first instance did not start")
	assert(cloneController:GetState() == "intact", "second instance started without Play")
	cloneController:Play()
	assertReleaseVelocities(clone, physicalConfig)
	task.wait(0.3)
	cloneController:Reset()
	assert(cloneController:GetState() == "intact", "mid-collapse reset did not restore intact state")
	assertRestored(cloneKinematicSnapshot)
	assertRestored(clonePhysicalSnapshot)
	assert(controller:GetState() ~= "intact", "reset of one copy stopped the other copy")

	cloneController:Play()
	waitForSettled(controller, 15)
	waitForSettled(cloneController, 15)
	assert(controller:GetState() == "settled" and cloneController:GetState() == "settled",
		"both independent copies must settle")
	controller:Reset()
	cloneController:Reset()
	assertRestored(kinematicSnapshot)
	assertRestored(physicalSnapshot)
	assertRestored(cloneKinematicSnapshot)
	assertRestored(clonePhysicalSnapshot)
	for _, targetModel in ipairs({model, clone}) do
		for _, item in ipairs(targetModel:GetDescendants()) do
			if item:IsA("ParticleEmitter") and item:GetAttribute("AssetGeneratorEffect") then
				assert(not item.Enabled and item.Rate == 0, "dust emitter remained enabled after reset")
			end
		end
	end
	print("[AssetGenerator] collapse-pavilion dual-instance, physics, reset smoke PASS")
end, debug.traceback)

for _, target in ipairs({controller, cloneController}) do
	if target then
		local cleanupOk, cleanupError = pcall(function() target:Destroy(); target:Destroy() end)
		if not cleanupOk then warn("[AssetGenerator] pavilion cleanup failed: " .. tostring(cleanupError)) end
	end
end
if effects then
	for _, targetModel in ipairs({model, clone}) do
		if targetModel and targetModel.Parent then
			pcall(function() effects.release(targetModel) end)
		end
	end
end
if clone and clone.Parent then clone:Destroy() end
if floor and floor.Parent then floor:Destroy() end
if not ok then error("[AssetGenerator] collapse-pavilion server smoke FAIL\n" .. tostring(failure)) end
