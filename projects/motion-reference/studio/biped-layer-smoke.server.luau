-- Copy this Script into Workspace.AssetGeneratorBipedLayerSmoke.
-- Place the imported gait-biped model, roblox-assembly ModuleScript, and the
-- generated animations folder beside it. Paste real published IDs below.
local package = script.Parent
local model = package:WaitForChild("gait-biped")
local WALK_LOGICAL_ID = "animation:gait-biped:fbx:walk:7a6c4fac6c5cd720"
local LOOK_LOGICAL_ID = "animation:gait-biped:fbx:look:3c01eba119e00d79"
local WALK_ASSET_ID = ""
local LOOK_ASSET_ID = ""

local function requireRealId(value, label)
	local digits = string.match(value, "^rbxassetid://(%d+)$") or string.match(value, "^(%d+)$")
	assert(digits and digits ~= "0", label .. " must be a real published Animation ID")
	return "rbxassetid://" .. digits
end

local function transformDelta(a, b)
	local delta = a:ToObjectSpace(b)
	local _, angle = delta:ToAxisAngle()
	return delta.Position.Magnitude, math.abs(angle)
end

local ok, failure = xpcall(function()
	local walkId = requireRealId(WALK_ASSET_ID, "WALK_ASSET_ID")
	local lookId = requireRealId(LOOK_ASSET_ID, "LOOK_ASSET_ID")
	require(package:WaitForChild("roblox-assembly")).apply(model)
	local controller = model:FindFirstChildOfClass("AnimationController")
	if not controller then
		controller = Instance.new("AnimationController")
		controller.Name = "AnimationController"
		controller.Parent = model
	end
	local animator = controller:FindFirstChildOfClass("Animator")
	if not animator then
		animator = Instance.new("Animator")
		animator.Parent = controller
	end
	local player = require(package:WaitForChild("animations"):WaitForChild("animation-player"))
	player.setId(WALK_LOGICAL_ID, walkId)
	player.setId(LOOK_LOGICAL_ID, lookId)

	local leftLeg = model:FindFirstChild("motor_left_leg_joint_0", true)
	local neck = model:FindFirstChild("motor_neck", true)
	assert(leftLeg and leftLeg:IsA("Motor6D"), "motor_left_leg_joint_0 is missing")
	assert(neck and neck:IsA("Motor6D"), "motor_neck is missing")

	local walkTrack, walkError = player.play(model, WALK_LOGICAL_ID, {
		looped = true, priority = "Movement", fadeTime = 0.1,
	})
	assert(walkTrack, "walk failed to play: " .. tostring(walkError))
	assert(walkTrack.Priority == Enum.AnimationPriority.Movement, "walk priority is not Movement")
	task.wait(0.2)
	local neckBeforeLook = neck.Transform
	local walkTimeBeforeLook = walkTrack.TimePosition

	local lookTrack, lookError = player.play(model, LOOK_LOGICAL_ID, {
		looped = false, priority = "Action", fadeTime = 0.05,
	})
	assert(lookTrack, "look failed to play: " .. tostring(lookError))
	assert(lookTrack.Priority == Enum.AnimationPriority.Action, "look priority is not Action")
	task.wait(0.1)

	local previousLeg = leftLeg.Transform
	local legMoved, neckMoved = false, false
	local startTime = os.clock()
	while lookTrack.IsPlaying and os.clock() - startTime < 2.5 do
		task.wait(0.03)
		local currentLeg = leftLeg.Transform
		local legPosition, legAngle = transformDelta(previousLeg, currentLeg)
		if legPosition > 0.001 or legAngle > 0.01 then legMoved = true end
		previousLeg = currentLeg
		local neckPosition, neckAngle = transformDelta(neckBeforeLook, neck.Transform)
		if neckPosition > 0.001 or neckAngle > 0.05 then neckMoved = true end
	end
	assert(not lookTrack.IsPlaying, "look did not finish within its expected one-second duration")
	assert(walkTrack.IsPlaying, "walk stopped while look was playing")
	assert(walkTrack.TimePosition > walkTimeBeforeLook + 0.5,
		"walk timeline did not advance during the look overlay")
	assert(legMoved, "leg joint did not keep moving under the neck-only Action clip")
	assert(neckMoved, "look did not move the neck over the walk clip")

	player.release(model)
	print("[AssetGenerator] biped Movement + Action layer smoke PASS")
end, debug.traceback)

if not ok then
	pcall(function()
		local animations = package:FindFirstChild("animations")
		local playerModule = animations and animations:FindFirstChild("animation-player")
		if playerModule then require(playerModule).release(model) end
	end)
	error("[AssetGenerator] biped Movement + Action layer smoke FAIL\n" .. tostring(failure))
end
