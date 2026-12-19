-- Place beside the imported gear-pair model and generated ModuleScripts.
local package = script.Parent
local model = package:WaitForChild("gear-pair")
local controller
local restC0 = {}
local joints = {}

local function signedAngleZ(joint)
	local relative = restC0[joint]:ToObjectSpace(joint.C0)
	local axis, angle = relative:ToAxisAngle()
	return axis.Z * angle
end

local ok, failure = xpcall(function()
	require(package:WaitForChild("roblox-assembly")).apply(model)
	for _, item in ipairs(model:GetDescendants()) do
		local id = item:GetAttribute("AssetGeneratorJointId")
		if id == "pinion-motor" or id == "gear-motor" then
			assert(item:IsA("Motor6D"), id .. " must be a Motor6D")
			joints[id] = item
			restC0[item] = item.C0
		end
	end
	local pinion = assert(joints["pinion-motor"], "pinion-motor is missing")
	local gear = assert(joints["gear-motor"], "gear-motor is missing")
	local config = require(package:WaitForChild("motion-runtime-config"))
	controller = require(package:WaitForChild("motion-runtime")).bind(model, config, {
		jointWriteMode = "replicated_c0",
	})
	controller:Play("engage")
	task.wait(0.8)
	assert(controller:GetState() == "engage", "engage loop is not active")
	local pinionAngle, gearAngle = signedAngleZ(pinion), signedAngleZ(gear)
	assert(pinionAngle > 1.8, string.format("pinion did not turn forward: %.3f rad", pinionAngle))
	assert(gearAngle < -0.8, string.format("gear did not counter-rotate: %.3f rad", gearAngle))
	assert(math.abs(pinionAngle + 2 * gearAngle) < 0.15,
		string.format("expected −1:2 relation; pinion=%.3f gear=%.3f", pinionAngle, gearAngle))
	controller:Reset()
	assert(math.abs(signedAngleZ(pinion)) < 1e-4 and math.abs(signedAngleZ(gear)) < 1e-4,
		"Reset did not restore both gear joints")
	controller:Destroy()
	controller = nil
	print("[AssetGenerator] gear-pair replicated −1:2 ratio/reset smoke PASS")
end, debug.traceback)

if controller then pcall(function() controller:Destroy() end) end
if not ok then error("[AssetGenerator] gear-pair smoke FAIL\n" .. tostring(failure)) end
