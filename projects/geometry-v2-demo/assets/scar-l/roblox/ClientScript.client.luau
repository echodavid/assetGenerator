-- Mouse/touch input and cosmetic feedback only; the server resolves all hits.
local Players = game:GetService("Players")
local Debris = game:GetService("Debris")
local UserInputService = game:GetService("UserInputService")

local player = Players.LocalPlayer
local tool = script.Parent
local remote = tool:WaitForChild("ScarRemote")
local mouse
local firing = false
local screenGui
local ammoLabel
local reloadButton

local function updateHud()
	if ammoLabel == nil then
		return
	end
	if tool:GetAttribute("Reloading") then
		ammoLabel.Text = "RECARGANDO..."
	else
		ammoLabel.Text = string.format("SCAR-L    %d / %d",
			tool:GetAttribute("Ammo") or 30,
			tool:GetAttribute("ReserveAmmo") or 90)
	end
end

local function createHud()
	if screenGui ~= nil and screenGui.Parent ~= nil then
		screenGui.Enabled = true
		return
	end
	screenGui = Instance.new("ScreenGui")
	screenGui.Name = "SCARL_HUD"
	screenGui.ResetOnSpawn = false
	screenGui.IgnoreGuiInset = true

	local panel = Instance.new("Frame")
	panel.Name = "AmmoPanel"
	panel.AnchorPoint = Vector2.new(0.5, 1)
	panel.Position = UDim2.new(0.5, 0, 1, -28)
	panel.Size = UDim2.fromOffset(220, 42)
	panel.BackgroundColor3 = Color3.fromRGB(25, 30, 34)
	panel.BackgroundTransparency = 0.12
	panel.BorderSizePixel = 0
	panel.Parent = screenGui
	local corner = Instance.new("UICorner")
	corner.CornerRadius = UDim.new(0, 8)
	corner.Parent = panel

	ammoLabel = Instance.new("TextLabel")
	ammoLabel.Name = "Ammo"
	ammoLabel.BackgroundTransparency = 1
	ammoLabel.Size = UDim2.new(1, 0, 1, 0)
	ammoLabel.Font = Enum.Font.GothamBold
	ammoLabel.TextColor3 = Color3.fromRGB(239, 225, 194)
	ammoLabel.TextSize = 18
	ammoLabel.Parent = panel

	reloadButton = Instance.new("TextButton")
	reloadButton.Name = "Reload"
	reloadButton.AnchorPoint = Vector2.new(1, 1)
	reloadButton.Position = UDim2.new(1, -24, 1, -28)
	reloadButton.Size = UDim2.fromOffset(132, 42)
	reloadButton.BackgroundColor3 = Color3.fromRGB(75, 80, 83)
	reloadButton.BackgroundTransparency = 0.08
	reloadButton.BorderSizePixel = 0
	reloadButton.Font = Enum.Font.GothamBold
	reloadButton.Text = "RECARGAR"
	reloadButton.TextColor3 = Color3.fromRGB(255, 246, 226)
	reloadButton.TextSize = 15
	reloadButton.Parent = screenGui
	local reloadCorner = Instance.new("UICorner")
	reloadCorner.CornerRadius = UDim.new(0, 8)
	reloadCorner.Parent = reloadButton
	reloadButton.Activated:Connect(function()
		remote:FireServer("Reload")
	end)
	screenGui.Parent = player:WaitForChild("PlayerGui")
	updateHud()
end

local function getAimPosition()
	if mouse ~= nil then
		local hit = mouse.Hit
		if hit ~= nil then
			return hit.Position
		end
	end
	local camera = workspace.CurrentCamera
	if camera == nil then
		return nil
	end
	local ray
	if UserInputService.PreferredInput == Enum.PreferredInput.Touch then
		local viewport = camera.ViewportSize
		ray = camera:ViewportPointToRay(viewport.X * 0.5, viewport.Y * 0.5)
	else
		local cursor = UserInputService:GetMouseLocation()
		ray = camera:ViewportPointToRay(cursor.X, cursor.Y)
	end
	local result = workspace:Raycast(ray.Origin, ray.Direction * 500)
	return result and result.Position or (ray.Origin + ray.Direction * 500)
end

tool.Equipped:Connect(function(equippedMouse)
	mouse = equippedMouse
	createHud()
end)

tool.Unequipped:Connect(function()
	firing = false
	mouse = nil
	if screenGui ~= nil then
		screenGui.Enabled = false
	end
end)

tool.Activated:Connect(function()
	if firing then
		return
	end
	firing = true
	task.spawn(function()
		while firing and tool.Parent == player.Character do
			local aimPosition = getAimPosition()
			if aimPosition ~= nil then
				remote:FireServer("Fire", aimPosition)
			end
			task.wait(0.11)
		end
	end)
end)

tool.Deactivated:Connect(function()
	firing = false
end)

tool:GetAttributeChangedSignal("Ammo"):Connect(updateHud)
tool:GetAttributeChangedSignal("ReserveAmmo"):Connect(updateHud)
tool:GetAttributeChangedSignal("Reloading"):Connect(updateHud)

remote.OnClientEvent:Connect(function(action, startPosition, endPosition)
	if action ~= "Shot" or typeof(startPosition) ~= "Vector3" or typeof(endPosition) ~= "Vector3" then
		return
	end
	local delta = endPosition - startPosition
	if delta.Magnitude < 0.05 then
		return
	end
	local tracer = Instance.new("Part")
	tracer.Name = "SCAR_Tracer"
	tracer.Anchored = true
	tracer.CanCollide = false
	tracer.CanTouch = false
	tracer.CanQuery = false
	tracer.Material = Enum.Material.Neon
	tracer.Color = Color3.fromRGB(255, 207, 112)
	tracer.Size = Vector3.new(0.025, 0.025, delta.Magnitude)
	tracer.CFrame = CFrame.lookAt((startPosition + endPosition) * 0.5, endPosition)
	tracer.Parent = workspace
	Debris:AddItem(tracer, 0.055)
end)
