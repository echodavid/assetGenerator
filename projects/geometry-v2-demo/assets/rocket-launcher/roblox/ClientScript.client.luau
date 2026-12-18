-- Cursor/screen-center sight ray, ammo HUD and one-shot Tool input.
local Players = game:GetService("Players")
local UserInputService = game:GetService("UserInputService")
local GuiService = game:GetService("GuiService")
local RunService = game:GetService("RunService")

local player = Players.LocalPlayer
local tool = script.Parent
local remote = tool:WaitForChild("LauncherRemote")
local gui, ammoLabel, reticle
local renderConnection
local coolingDown = false

local function refresh()
	if not ammoLabel then return end
	if tool:GetAttribute("Reloading") then
		ammoLabel.Text = "RECARGANDO COHETE..."
	else
		ammoLabel.Text = string.format("BAZUCA   %d / %d", tool:GetAttribute("Ammo") or 1, tool:GetAttribute("ReserveAmmo") or 5)
	end
end

local function makeHud()
	if gui and gui.Parent then gui.Enabled = true; return end
	gui = Instance.new("ScreenGui")
	gui.Name = "RocketLauncherHUD"
	gui.IgnoreGuiInset = true
	gui.ResetOnSpawn = false
	local panel = Instance.new("Frame")
	panel.AnchorPoint = Vector2.new(0.5, 1)
	panel.Position = UDim2.new(0.5, 0, 1, -24)
	panel.Size = UDim2.fromOffset(255, 44)
	panel.BackgroundColor3 = Color3.fromRGB(26, 31, 28)
	panel.BackgroundTransparency = 0.12
	panel.BorderSizePixel = 0
	panel.Parent = gui
	Instance.new("UICorner", panel).CornerRadius = UDim.new(0, 8)
	ammoLabel = Instance.new("TextLabel")
	ammoLabel.Name = "Ammo"
	ammoLabel.Size = UDim2.fromScale(1, 1)
	ammoLabel.BackgroundTransparency = 1
	ammoLabel.Font = Enum.Font.GothamBold
	ammoLabel.TextColor3 = Color3.fromRGB(230, 225, 201)
	ammoLabel.TextSize = 16
	ammoLabel.Parent = panel
	local reload = Instance.new("TextButton")
	reload.Name = "Reload"
	reload.AnchorPoint = Vector2.new(1, 1)
	reload.Position = UDim2.new(1, -22, 1, -24)
	reload.Size = UDim2.fromOffset(130, 42)
	reload.BackgroundColor3 = Color3.fromRGB(92, 83, 60)
	reload.BorderSizePixel = 0
	reload.Font = Enum.Font.GothamBold
	reload.Text = "RECARGAR"
	reload.TextColor3 = Color3.new(1, 1, 1)
	reload.TextSize = 14
	reload.Parent = gui
	Instance.new("UICorner", reload).CornerRadius = UDim.new(0, 8)
	reload.Activated:Connect(function() remote:FireServer("Reload") end)
	reticle = Instance.new("Frame")
	reticle.Name = "AimReticle"
	reticle.AnchorPoint = Vector2.new(0.5, 0.5)
	reticle.Size = UDim2.fromOffset(22, 22)
	reticle.BackgroundTransparency = 1
	reticle.Parent = gui
	local ring = Instance.new("Frame")
	ring.AnchorPoint = Vector2.new(0.5, 0.5)
	ring.Position = UDim2.fromScale(0.5, 0.5)
	ring.Size = UDim2.fromOffset(10, 10)
	ring.BackgroundTransparency = 1
	ring.BorderSizePixel = 0
	ring.Parent = reticle
	local stroke = Instance.new("UIStroke")
	stroke.Color = Color3.fromRGB(255, 228, 156)
	stroke.Thickness = 1.5
	stroke.Parent = ring
	Instance.new("UICorner", ring).CornerRadius = UDim.new(1, 0)
	for _, spec in ipairs({
		{UDim2.new(0.5, -1, 0, 0), UDim2.fromOffset(2, 5)},
		{UDim2.new(0.5, -1, 1, -5), UDim2.fromOffset(2, 5)},
		{UDim2.new(0, 0, 0.5, -1), UDim2.fromOffset(5, 2)},
		{UDim2.new(1, -5, 0.5, -1), UDim2.fromOffset(5, 2)},
	}) do
		local tick = Instance.new("Frame")
		tick.Position = spec[1]
		tick.Size = spec[2]
		tick.BackgroundColor3 = Color3.fromRGB(255, 228, 156)
		tick.BorderSizePixel = 0
		tick.Parent = reticle
	end
	gui.Parent = player:WaitForChild("PlayerGui")
	refresh()
end

local function aimPoint()
	local camera = workspace.CurrentCamera
	if not camera then return nil end
	local screenPoint
	if UserInputService.PreferredInput == Enum.PreferredInput.Touch then
		local viewport = camera.ViewportSize
		screenPoint = Vector2.new(viewport.X * 0.5, viewport.Y * 0.5)
	else
		local p = UserInputService:GetMouseLocation()
		local inset = GuiService:GetGuiInset()
		screenPoint = Vector2.new(p.X - inset.X, p.Y - inset.Y)
		if p.X < 0 or p.Y < 0 then
			local viewport = camera.ViewportSize
			screenPoint = Vector2.new(viewport.X * 0.5, viewport.Y * 0.5)
		end
	end
	-- GetMouseLocation includes the GUI inset; subtract it once, then use the
	-- same viewport coordinates for both the visible reticle and the ray.
	local ray = camera:ViewportPointToRay(screenPoint.X, screenPoint.Y)
	local params = RaycastParams.new()
	params.FilterType = Enum.RaycastFilterType.Exclude
	params.FilterDescendantsInstances = {player.Character, tool}
	params.IgnoreWater = true
	local hit = workspace:Raycast(ray.Origin, ray.Direction * 330, params)
	local point = hit and hit.Position or (ray.Origin + ray.Direction * 330)
	return point, screenPoint
end

tool.Equipped:Connect(function(equippedMouse)
	-- Tool.Activated provides the same fire action for mouse and touch.
	makeHud()
	if renderConnection then renderConnection:Disconnect() end
	renderConnection = RunService.RenderStepped:Connect(function()
		local _, p = aimPoint()
		if p and reticle then reticle.Position = UDim2.fromOffset(p.X, p.Y) end
	end)
end)

tool.Unequipped:Connect(function()
	if renderConnection then renderConnection:Disconnect(); renderConnection = nil end
	if gui then gui.Enabled = false end
end)

tool.Activated:Connect(function()
	if coolingDown then return end
	local point = aimPoint()
	if point then
		coolingDown = true
		remote:FireServer("Fire", point)
		task.delay(0.25, function() coolingDown = false end)
	end
end)

tool:GetAttributeChangedSignal("Ammo"):Connect(refresh)
tool:GetAttributeChangedSignal("ReserveAmmo"):Connect(refresh)
tool:GetAttributeChangedSignal("Reloading"):Connect(refresh)
