-- Copy into Workspace.AssetGeneratorJellyfishSmoke beside the imported model
-- and ModuleScripts from the current mechanical-jellyfish exports.
local package = script.Parent
local model = package:WaitForChild("mechanical-jellyfish")

local ok, failure = xpcall(function()
	require(package:WaitForChild("roblox-assembly")).apply(model)
	local config = require(package:WaitForChild("motion-runtime-config"))
	local controller = require(package:WaitForChild("motion-runtime")).bind(model, config, {
		jointWriteMode = "replicated_c0",
	})
	local motors = {}
	for _, tentacle in ipairs({"0", "2", "4", "6"}) do
		for joint = 0, 2 do
			local name = "motor_tentacle_" .. tentacle .. "_joint_" .. tostring(joint)
			local motor = model:FindFirstChild(name, true)
			assert(motor and motor:IsA("Motor6D"), name .. " is missing")
			table.insert(motors, motor)
		end
	end
	local originalC0, moved = {}, table.create(#motors, false)
	for index, motor in ipairs(motors) do originalC0[index] = motor.C0 end
	controller:Play("ambient-wobble", {fadeTime = 0.05})
	local startTime = os.clock()
	while os.clock() - startTime < 1.25 do
		task.wait(0.04)
		for index, motor in ipairs(motors) do
			local delta = originalC0[index]:ToObjectSpace(motor.C0)
			local _, angle = delta:ToAxisAngle()
			if delta.Position.Magnitude > 0.001 or math.abs(angle) > 0.01 then moved[index] = true end
		end
	end
	local _, active, paused = controller:GetState()
	assert(active == "ambient-wobble" and not paused,
		"ambient-wobble did not remain active: " .. tostring(active))
	local movingJoints = 0
	for index, isMoving in ipairs(moved) do
		if isMoving then movingJoints += 1 else warn("[AssetGenerator] No sampled noise motion for " .. motors[index].Name) end
	end
	assert(movingJoints == 12,
		string.format("only %d of 12 Motor6Ds moved during coherent noise", movingJoints))
	controller:Reset()
	for index, motor in ipairs(motors) do
		local delta = originalC0[index]:ToObjectSpace(motor.C0)
		local _, angle = delta:ToAxisAngle()
		assert(delta.Position.Magnitude < 0.001 and math.abs(angle) < 0.001,
			motor.Name .. " did not return to its captured rest C0")
	end
	controller:Destroy()
	print("[AssetGenerator] jellyfish coherent-noise runtime smoke PASS (12/12 joints, reset)")
end, debug.traceback)

if not ok then error("[AssetGenerator] jellyfish coherent-noise runtime smoke FAIL\n" .. tostring(failure)) end
