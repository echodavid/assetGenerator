-- Copy into Workspace.AssetGeneratorDragonSmoke beside the imported model,
-- roblox-assembly ModuleScript, and generated animations folder.
local package = script.Parent
local model = package:WaitForChild("dragon")
local FLIGHT_LOGICAL_ID = "animation:dragon:fbx:flight:03b6b3e9163de296"
local FLIGHT_ASSET_ID = ""

local function requireRealId(value)
	local digits = string.match(value, "^rbxassetid://(%d+)$") or string.match(value, "^(%d+)$")
	assert(digits and digits ~= "0", "FLIGHT_ASSET_ID must be a real published Animation ID")
	return "rbxassetid://" .. digits
end

local ok, failure = xpcall(function()
	require(package:WaitForChild("roblox-assembly")).apply(model)
	local player = require(package:WaitForChild("animations"):WaitForChild("animation-player"))
	player.setId(FLIGHT_LOGICAL_ID, requireRealId(FLIGHT_ASSET_ID))
	local track, playError = player.play(model, FLIGHT_LOGICAL_ID, {
		looped = true, priority = "Movement", fadeTime = 0.1,
	})
	assert(track, "dragon flight failed to play: " .. tostring(playError))
	assert(track.Priority == Enum.AnimationPriority.Movement, "flight priority is not Movement")

	local motors = {}
	for _, name in ipairs({
		"motor_dragon_wing_joint_-1", "motor_dragon_wing_joint_1",
		"motor_dragon_tail_joint_0", "motor_dragon_tail_joint_1",
		"motor_dragon_tail_joint_2", "motor_dragon_tail_joint_3",
	}) do
		local motor = model:FindFirstChild(name, true)
		assert(motor and motor:IsA("Motor6D"), name .. " is missing")
		table.insert(motors, motor)
	end
	local previous = {}
	local moved = table.create(#motors, false)
	for index, motor in ipairs(motors) do previous[index] = motor.Transform end
	local startPosition = track.TimePosition
	task.wait(0.3)
	local duration = track.Length
	assert(duration > 0, "flight AnimationTrack has no duration")
	assert((track.TimePosition - startPosition) % duration > 0.15,
		"flight track timeline did not advance")
	local startTime = os.clock()
	while os.clock() - startTime < 1.25 do
		task.wait(0.04)
		for index, motor in ipairs(motors) do
			local current = motor.Transform
			local delta = previous[index]:ToObjectSpace(current)
			local _, angle = delta:ToAxisAngle()
			if delta.Position.Magnitude > 0.001 or math.abs(angle) > 0.01 then moved[index] = true end
			previous[index] = current
		end
	end
	assert(track.IsPlaying, "flight track stopped during the movement sample")
	local movingJoints = 0
	for index, isMoving in ipairs(moved) do
		if isMoving then movingJoints += 1 else warn("[AssetGenerator] No sampled flight motion for " .. motors[index].Name) end
	end
	assert(movingJoints == #motors,
		string.format("only %d of %d wing/tail joints moved", movingJoints, #motors))
	player.release(model)
	print("[AssetGenerator] dragon Movement flight smoke PASS (2 wings + 4 tail joints)")
end, debug.traceback)

if not ok then
	pcall(function()
		local animations = package:FindFirstChild("animations")
		local module = animations and animations:FindFirstChild("animation-player")
		if module then require(module).release(model) end
	end)
	error("[AssetGenerator] dragon Movement flight smoke FAIL\n" .. tostring(failure))
end
