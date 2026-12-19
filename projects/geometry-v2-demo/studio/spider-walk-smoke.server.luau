-- Copy into Workspace.AssetGeneratorSpiderSmoke beside the imported model,
-- roblox-assembly ModuleScript, and generated animations folder.
local package = script.Parent
local model = package:WaitForChild("giant-spider")
local WALK_LOGICAL_ID = "animation:giant-spider:fbx:walk:7a6c4fac6c5cd720"
local WALK_ASSET_ID = ""

local function requireRealId(value)
	local digits = string.match(value, "^rbxassetid://(%d+)$") or string.match(value, "^(%d+)$")
	assert(digits and digits ~= "0", "WALK_ASSET_ID must be a real published Animation ID")
	return "rbxassetid://" .. digits
end

local ok, failure = xpcall(function()
	require(package:WaitForChild("roblox-assembly")).apply(model)
	local animationId = requireRealId(WALK_ASSET_ID)
	local player = require(package:WaitForChild("animations"):WaitForChild("animation-player"))
	player.setId(WALK_LOGICAL_ID, animationId)
	local track, playError = player.play(model, WALK_LOGICAL_ID, {
		looped = true, priority = "Movement", fadeTime = 0.1,
	})
	assert(track, "spider walk failed to play: " .. tostring(playError))
	assert(track.Priority == Enum.AnimationPriority.Movement, "walk priority is not Movement")

	local jointsByLeg = {}
	for _, sideName in ipairs({"L", "R"}) do
		for leg = 0, 3 do
			local key = sideName .. "_" .. tostring(leg)
			jointsByLeg[key] = {}
			for segment = 0, 2 do
				local motorName = "motor_leg_" .. key .. "_joint_" .. tostring(segment)
				local motor = model:FindFirstChild(motorName, true)
				assert(motor and motor:IsA("Motor6D"), motorName .. " is missing")
				table.insert(jointsByLeg[key], motor)
			end
		end
	end

	local moved = {}
	local previous = {}
	for leg, joints in pairs(jointsByLeg) do
		moved[leg] = false
		previous[leg] = {}
		for index, motor in ipairs(joints) do previous[leg][index] = motor.Transform end
	end
	local startPosition = track.TimePosition
	task.wait(0.3)
	local duration = track.Length
	assert(duration > 0, "walk AnimationTrack has no duration")
	local advanced = (track.TimePosition - startPosition) % duration
	assert(advanced > 0.15, "walk track timeline did not advance")
	local startTime = os.clock()
	while os.clock() - startTime < 1.25 do
		task.wait(0.04)
		for leg, joints in pairs(jointsByLeg) do
			for index, motor in ipairs(joints) do
				local current = motor.Transform
				local delta = previous[leg][index]:ToObjectSpace(current)
				local _, angle = delta:ToAxisAngle()
				if delta.Position.Magnitude > 0.001 or math.abs(angle) > 0.01 then moved[leg] = true end
				previous[leg][index] = current
			end
		end
	end
	assert(track.IsPlaying, "walk track stopped during the leg movement sample")
	local movingLegs = 0
	for leg, isMoving in pairs(moved) do
		if isMoving then movingLegs += 1 else warn("[AssetGenerator] No sampled movement for leg " .. leg) end
	end
	assert(movingLegs == 8, string.format("only %d of 8 legs showed Motor6D.Transform movement", movingLegs))
	player.release(model)
	print("[AssetGenerator] spider Movement walk smoke PASS (8/8 legs)")
end, debug.traceback)

if not ok then
	pcall(function()
		local animations = package:FindFirstChild("animations")
		local module = animations and animations:FindFirstChild("animation-player")
		if module then require(module).release(model) end
	end)
	error("[AssetGenerator] spider Movement walk smoke FAIL\n" .. tostring(failure))
end
