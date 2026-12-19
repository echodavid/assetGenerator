-- Place beside the imported model and generated ModuleScripts in Workspace.
local package = script.Parent
local model = package:WaitForChild("paired-sliding-door")
local controller
local restC0 = {}

local function expectDisplacements(expectedLeft, expectedRight)
	local left, right
	for _, item in ipairs(model:GetDescendants()) do
		if item:IsA("Motor6D") and item.Name == "left-prismatic" then left = item end
		if item:IsA("Motor6D") and item.Name == "right-prismatic" then right = item end
	end
	assert(left and right, "both prismatic Motor6Ds must exist")
	local leftDelta = left.C0.Position - restC0["left-prismatic"].Position
	local rightDelta = right.C0.Position - restC0["right-prismatic"].Position
	assert(math.abs(leftDelta.X - expectedLeft) < 0.05,
		string.format("left slider expected %.2f studs, got %.2f", expectedLeft, leftDelta.X))
	assert(math.abs(rightDelta.X - expectedRight) < 0.05,
		string.format("right slider expected %.2f studs, got %.2f", expectedRight, rightDelta.X))
end

local ok, failure = xpcall(function()
	require(package:WaitForChild("roblox-assembly")).apply(model)
	local joints = {}
	for _, item in ipairs(model:GetDescendants()) do
		if item:IsA("Motor6D") and
			(item.Name == "left-prismatic" or item.Name == "right-prismatic") then
			joints[item.Name] = item
			restC0[item.Name] = item.C0
		end
	end
	assert(joints["left-prismatic"] and joints["right-prismatic"],
		"roblox-assembly did not create both slider joints")
	local config = require(package:WaitForChild("motion-runtime-config"))
	controller = require(package:WaitForChild("motion-runtime")).bind(model, config, {
		jointWriteMode = "replicated_c0",
	})
	controller:Play("open")
	task.wait(config.clips.open.duration_s + 0.2)
	assert(controller:GetState() == "open", "open clip did not finish")
	expectDisplacements(-6.43, 6.43)
	controller:Play("close")
	task.wait(config.clips.close.duration_s + 0.2)
	assert(controller:GetState() == "closed", "close clip did not finish")
	expectDisplacements(0, 0)
	controller:Play("open")
	task.wait(0.35)
	controller:Reset()
	assert(controller:GetState() == nil, "Reset should clear the active state")
	expectDisplacements(0, 0)
	controller:Destroy()
	controller = nil
	print("[AssetGenerator] paired sliding door open/close/reverse-reset smoke PASS")
end, debug.traceback)

if controller then pcall(function() controller:Destroy() end) end
if not ok then error("[AssetGenerator] paired sliding door smoke FAIL\n" .. tostring(failure)) end
