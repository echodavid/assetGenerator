-- Place this Script beside the imported `Asset` model and generated ModuleScripts.
-- Run in Studio's server session after refreshing exports from the current source.
local package = script.Parent
local model = package:WaitForChild("industrial-door")
local function module(name)
	return package:WaitForChild(name)
end

local controller
local ok, failure = xpcall(function()
	require(module("roblox-assembly")).apply(model)
	require(module("roblox-effects")).apply(model)
	local config = require(module("motion-runtime-config"))
	controller = require(module("motion-runtime")).bind(model, config, {
		jointWriteMode = "replicated_c0",
	})

	local function expectState(expected)
		local state = controller:GetState()
		assert(state == expected, string.format("expected state %s, got %s", expected, tostring(state)))
	end
	local function playToEnd(clip, duration, expected)
		controller:Play(clip)
		task.wait(duration + 0.2)
		expectState(expected)
	end

	playToEnd("open", 1.2, "open")
	playToEnd("close", 1.2, "closed")
	playToEnd("open", 1.2, "open")
	controller:Play("close")
	task.wait(0.25)
	controller:Play("open") -- reversal should continue from the current pose
	task.wait(1.4)
	expectState("open")

	controller:Play("warning-cycle")
	task.wait(0.25)
	assert(controller:Pause(), "Pause should pause an active clip")
	local _, active, paused = controller:GetState()
	assert(paused and active == "warning-cycle", "GetState should report the paused clip")
	task.wait(0.15)
	assert(controller:Resume(), "Resume should resume a paused clip")
	controller:Stop()
	expectState("stopped")
	controller:Reset()
	assert(controller:GetState() == nil, "Reset should clear the state")
	print("[AssetGenerator] industrial-door server smoke PASS")
end, debug.traceback)

if controller then
	local cleanupOk, cleanupError = pcall(function() controller:Destroy() end)
	if not cleanupOk then warn("[AssetGenerator] controller cleanup failed: " .. tostring(cleanupError)) end
end
if not ok then error("[AssetGenerator] industrial-door server smoke FAIL\n" .. tostring(failure)) end
