-- Place this Script in Workspace.AssetGeneratorBipedSmoke beside the imported
-- gait-biped model and generated ModuleScripts; run with one local client.
local package = script.Parent
local model = package:WaitForChild("gait-biped")

local ok, failure = xpcall(function()
	require(package:WaitForChild("roblox-assembly")).apply(model)
	local animationController = model:FindFirstChildOfClass("AnimationController")
	if not animationController then
		animationController = Instance.new("AnimationController")
		animationController.Name = "AnimationController"
		animationController.Parent = model
	end
	local animator = animationController:FindFirstChildOfClass("Animator")
	if not animator then
		animator = Instance.new("Animator")
		animator.Parent = animationController
	end
	assert(animationController:FindFirstChildOfClass("Animator"), "Animator was not created")
	local config = require(package:WaitForChild("motion-runtime-config"))
	local motion = require(package:WaitForChild("motion-runtime")).bind(model, config, {
		rootMotionOnly = true,
	})
	local initial = model:GetPivot()
	local initialForward = initial.LookVector
	motion:Play("turn", {fadeTime = 0})
	task.wait(config.clips.turn.duration_s + 0.2)
	local state, active, paused = motion:GetState()
	assert(state == "turn" and active == nil and not paused,
		string.format("turn did not finish: state=%s active=%s paused=%s",
			tostring(state), tostring(active), tostring(paused)))
	local turned = model:GetPivot()
	assert(initialForward:Dot(turned.LookVector) < -0.99,
		"turn did not rotate the complete model approximately 180 degrees")
	assert((turned.Position - initial.Position).Magnitude < 0.01,
		"turn changed model position")
	motion:Reset()
	local reset = model:GetPivot()
	assert((reset.Position - initial.Position).Magnitude < 0.001 and
		initial.LookVector:Dot(reset.LookVector) > 0.99999,
		"Reset did not restore the initial model pivot")
	motion:Destroy()
	print("[AssetGenerator] biped rootMotionOnly turn smoke PASS")
end, debug.traceback)

if not ok then
	error("[AssetGenerator] biped rootMotionOnly turn smoke FAIL\n" .. tostring(failure))
end
