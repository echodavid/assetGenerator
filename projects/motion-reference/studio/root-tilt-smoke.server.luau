-- Place beside the imported model and generated ModuleScripts in Workspace.
local package = script.Parent
local model = package:WaitForChild("root-tilt-platform")
local controller

local ok, failure = xpcall(function()
	require(package:WaitForChild("roblox-assembly")).apply(model)
	local config = require(package:WaitForChild("motion-runtime-config"))
	controller = require(package:WaitForChild("motion-runtime")).bind(model, config, {
		jointWriteMode = "replicated_c0",
	})
	local initial = model:GetPivot()
	controller:Play("tip-recover")
	task.wait(1.9)
	local relative = initial:ToObjectSpace(model:GetPivot())
	local movedAxes = {
		(relative.RightVector - Vector3.xAxis).Magnitude,
		(relative.UpVector - Vector3.yAxis).Magnitude,
	(relative.LookVector + Vector3.zAxis).Magnitude,
	}
	assert(movedAxes[1] > 0.1 and movedAxes[2] > 0.1 and movedAxes[3] > 0.1,
		string.format("expected 3D root orientation to move each basis axis: %.3f, %.3f, %.3f",
			movedAxes[1], movedAxes[2], movedAxes[3]))
	task.wait(1.5)
	assert(controller:GetState() == "upright", "clip did not finish in upright state")
	controller:Reset()
	local reset = initial:ToObjectSpace(model:GetPivot())
	local rx, ry, rz = reset:ToOrientation()
	assert(math.abs(rx) < 1e-4 and math.abs(ry) < 1e-4 and math.abs(rz) < 1e-4,
		"Reset did not restore the initial root orientation")
	print("[AssetGenerator] three-axis root rotation, state, reset smoke PASS")
end, debug.traceback)

if controller then
	local cleanupOk, cleanupError = pcall(function() controller:Destroy() end)
	if not cleanupOk then warn("[AssetGenerator] cleanup failed: " .. tostring(cleanupError)) end
end
if not ok then error("[AssetGenerator] root tilt smoke FAIL\n" .. tostring(failure)) end
