-- Place beside the imported skinned serpent and generated animations folder.
-- Publish idle.fbx and fill its real AnimationId before running in Studio.
local package = script.Parent
local model = package:WaitForChild("serpent")
local LOGICAL_ID = "animation:serpent:fbx:idle:4fb62348858c2f6f"
local IDLE_ASSET_ID = ""

local function requireRealId(value)
	local digits = string.match(value, "^rbxassetid://(%d+)$") or string.match(value, "^(%d+)$")
	assert(digits and digits ~= "0", "IDLE_ASSET_ID must be a real published Animation ID")
	return "rbxassetid://" .. digits
end

local player
local ok, failure = xpcall(function()
	local digits = requireRealId(IDLE_ASSET_ID)
	player = require(package:WaitForChild("animations"):WaitForChild("animation-player"))
	player.setId(LOGICAL_ID, digits)
	local track, playError = player.play(model, LOGICAL_ID, {
		looped = true, priority = "Action", fadeTime = 0.1,
	})
	assert(track, "serpent idle failed to play: " .. tostring(playError))
	assert(track.Priority == Enum.AnimationPriority.Action, "idle priority is not Action")

	local bones = {}
	for index = 0, 7 do
		local name = string.format("serpent_spine_%02d", index)
		local bone = model:FindFirstChild(name, true)
		assert(bone and bone:IsA("Bone"), name .. " Bone is missing from imported skinned model")
		bones[index + 1] = bone
	end

	local deadline = os.clock() + 10
	while track.Length <= 0 and os.clock() < deadline do task.wait(0.05) end
	assert(track.Length > 0, "idle AnimationTrack length did not load")
	assert(track.IsPlaying, "idle Animator track is not playing")
	local initialTime = track.TimePosition
	local initial = {}
	local moved = {}
	for index, bone in ipairs(bones) do
		initial[index] = bone.Transform
		moved[index] = false
	end

	local sampleStart = os.clock()
	while os.clock() - sampleStart < 1.25 do
		task.wait(0.04)
		for index, bone in ipairs(bones) do
			local delta = initial[index]:ToObjectSpace(bone.Transform)
			local _, angle = delta:ToAxisAngle()
			if delta.Position.Magnitude > 0.001 or math.abs(angle) > 0.01 then
				moved[index] = true
			end
		end
	end
	local advanced = (track.TimePosition - initialTime) % track.Length
	assert(advanced > 0.15, "idle timeline did not advance")
	assert(track.IsPlaying, "looped idle track stopped during sampling")
	for index, bone in ipairs(bones) do
		assert(moved[index], bone.Name .. " did not receive an animated local Transform")
	end
	player.release(model)
	print("[AssetGenerator] serpent skinned idle smoke PASS (8/8 Bones)")
end, debug.traceback)

if not ok then
	if player then pcall(function() player.release(model) end) end
	error("[AssetGenerator] serpent skinned idle smoke FAIL\n" .. tostring(failure))
end
