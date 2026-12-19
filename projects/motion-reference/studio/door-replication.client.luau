-- Put this LocalScript in StarterPlayerScripts. It pairs with door-smoke.server.luau.
local folder = workspace:WaitForChild("AssetGeneratorDoorSmoke")
local remote = folder:WaitForChild("DoorSmokeReplication")

remote.OnClientEvent:Connect(function(command)
	if command ~= "observe" then return end
	local model = folder:WaitForChild("industrial-door")
	local hinge
	for _, instance in ipairs(model:GetDescendants()) do
		if instance:IsA("Motor6D") and instance:GetAttribute("AssetGeneratorJointId") == "door-hinge" then
			hinge = instance
			break
		end
	end
	assert(hinge, "client could not find Motor6D with AssetGeneratorJointId=door-hinge")
	local initialC0 = hinge.C0
	remote:FireServer("ready")
	local connection
	connection = hinge:GetPropertyChangedSignal("C0"):Connect(function()
		if (hinge.C0.Position - initialC0.Position).Magnitude > 1e-4 or
			hinge.C0.LookVector:Dot(initialC0.LookVector) < 0.99999 then
			connection:Disconnect()
			remote:FireServer("c0_changed")
			print("[AssetGenerator] client observed replicated door-hinge C0")
		end
	end)
end)

remote:FireServer("listening")
