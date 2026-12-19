-- Place this Script in Workspace.AssetGeneratorDoorSmoke beside the imported
-- model and generated ModuleScripts. Run a local server with one client.
local package = script.Parent
local model = package:WaitForChild("industrial-door")
local function module(name)
	return package:WaitForChild(name)
end

local controller, remote, remoteConnection
local markerCounts = {}
local ok, failure = xpcall(function()
	require(module("roblox-assembly")).apply(model)
	require(module("roblox-effects")).apply(model)
	local config = require(module("motion-runtime-config"))
	controller = require(module("motion-runtime")).bind(model, config, {
		jointWriteMode = "replicated_c0",
		onMarker = function(marker, clip, event)
			local key = clip .. ":" .. marker
			markerCounts[key] = (markerCounts[key] or 0) + 1
			print("[AssetGenerator] marker", key, event.id)
		end,
	})
	local Players = game:GetService("Players")
	remote = package:FindFirstChild("DoorSmokeReplication")
	if not remote then
		remote = Instance.new("RemoteEvent")
		remote.Name = "DoorSmokeReplication"
		remote.Parent = package
	end
	local player = Players:GetPlayers()[1] or Players.PlayerAdded:Wait()
	local listening, ready, replicated = false, false, false
	remoteConnection = remote.OnServerEvent:Connect(function(sender, message)
		if sender ~= player then return end
		if message == "listening" then listening = true end
		if message == "ready" then ready = true end
		if message == "c0_changed" then replicated = true end
	end)
	local handshakeDeadline = os.clock() + 15
	while not listening and os.clock() < handshakeDeadline do task.wait() end
	assert(listening, "client replication observer did not connect")
	remote:FireClient(player, "observe")
	handshakeDeadline = os.clock() + 15
	while not ready and os.clock() < handshakeDeadline do task.wait() end
	assert(ready, "client observer did not become ready; add the LocalScript to StarterPlayerScripts")

	local function expectState(expected)
		local state = controller:GetState()
		assert(state == expected, string.format("expected state %s, got %s", expected, tostring(state)))
	end
	local function playToEnd(clip, duration, expected)
		controller:Play(clip)
		local startState = ({open = "opening", close = "closing"})[clip]
		if startState then expectState(startState) end
		task.wait(duration + 0.2)
		expectState(expected)
	end

	controller:Play("open")
	expectState("opening")
	local replicationDeadline = os.clock() + 2
	while not replicated and os.clock() < replicationDeadline do task.wait() end
	assert(replicated, "client did not observe replicated Motor6D.C0 change")
	task.wait(1.4)
	expectState("open")
	assert(markerCounts["open:latch-release"] == 1, "open marker should fire once")
	print("[AssetGenerator] Motor6D.C0 replication observed by client")
	playToEnd("close", 1.2, "closed")
	assert(markerCounts["close:latch-contact"] == 1, "close marker should fire once")
	playToEnd("open", 1.2, "open")
	controller:Play("close")
	task.wait(0.25)
	controller:Play("open") -- reversal should continue from the current pose
	expectState("opening")
	task.wait(1.4)
	expectState("open")

	controller:Play("warning-cycle")
	local warningMarkerDeadline = os.clock() + 2
	while (markerCounts["warning-cycle:warning-pulse"] or 0) < 1 and
		os.clock() < warningMarkerDeadline do task.wait() end
	assert(markerCounts["warning-cycle:warning-pulse"] == 1,
		"warning-cycle marker should fire once per loop")
	assert(controller:Pause(), "Pause should pause an active clip")
	local _, active, paused = controller:GetState()
	assert(paused and active == "warning-cycle", "GetState should report the paused clip")
	task.wait(1.3)
	assert(markerCounts["warning-cycle:warning-pulse"] == 1,
		"paused clip must not dispatch timeline markers")
	assert(controller:Resume(), "Resume should resume a paused clip")
	warningMarkerDeadline = os.clock() + 2
	while (markerCounts["warning-cycle:warning-pulse"] or 0) < 2 and
		os.clock() < warningMarkerDeadline do task.wait() end
	assert(markerCounts["warning-cycle:warning-pulse"] == 2,
		"warning-cycle marker should fire exactly once on the next loop")
	controller:Stop()
	expectState("stopped")
	controller:Reset()
	assert(controller:GetState() == nil, "Reset should clear the state")
	print("[AssetGenerator] industrial-door server smoke PASS")
end, debug.traceback)

if remoteConnection then remoteConnection:Disconnect() end
if controller then
	local cleanupOk, cleanupError = pcall(function() controller:Destroy() end)
	if not cleanupOk then warn("[AssetGenerator] controller cleanup failed: " .. tostring(cleanupError)) end
end
if remote and remote.Parent then remote:Destroy() end
if not ok then error("[AssetGenerator] industrial-door server smoke FAIL\n" .. tostring(failure)) end
