-- Toy-game launcher: aim, projectile travel, impact and damage are server-owned.
local Players = game:GetService("Players")
local RunService = game:GetService("RunService")
local TweenService = game:GetService("TweenService")
local Debris = game:GetService("Debris")
local tool = script.Parent
local remote = tool:WaitForChild("LauncherRemote")
local muzzle = tool:WaitForChild("Handle"):WaitForChild("Muzzle")

local RANGE = 350
local SPEED = 165
local BLAST_RADIUS = 11
local MAX_DAMAGE = 90
local MIN_DAMAGE = 12
local RELOAD_SECONDS = 2.8
local SHOT_COOLDOWN = 1.0
local MAGAZINE = 1
local RESERVE_START = 5

local ammo, reserve, reloading = MAGAZINE, RESERVE_START, false
local lastShot = {}

local function updateAmmo()
	tool:SetAttribute("Ammo", ammo)
	tool:SetAttribute("ReserveAmmo", reserve)
	tool:SetAttribute("Reloading", reloading)
end

local function getCharacter(player)
	local character = player.Character
	if character == nil or tool.Parent ~= character then return nil end
	local humanoid = character:FindFirstChildOfClass("Humanoid")
	if humanoid == nil or humanoid.Health <= 0 then return nil end
	return character
end

local function reload(player)
	if getCharacter(player) == nil or reloading or ammo >= MAGAZINE or reserve <= 0 then return end
	reloading = true
	updateAmmo()
	task.delay(RELOAD_SECONDS, function()
		if tool.Parent == nil then return end
		local count = math.min(MAGAZINE - ammo, reserve)
		ammo += count
		reserve -= count
		reloading = false
		updateAmmo()
	end)
end

local function finiteVector(v)
	return typeof(v) == "Vector3" and v.X == v.X and v.Y == v.Y and v.Z == v.Z
		and math.abs(v.X) < 100000 and math.abs(v.Y) < 100000 and math.abs(v.Z) < 100000
end

local function makeRocket(position, direction)
	local model = Instance.new("Model")
	model.Name = "LauncherRocket"
	model:SetAttribute("AssetGeneratorProjectile", true)
	local root = Instance.new("Part")
	root.Name = "Body"
	root.Shape = Enum.PartType.Cylinder
	root.Size = Vector3.new(0.78, 0.22, 0.22)
	root.Material = Enum.Material.Metal
	root.Color = Color3.fromRGB(164, 157, 125)
	root.Anchored = true
	root.CanCollide, root.CanTouch, root.CanQuery = false, false, false
	root.Parent = model
	model.PrimaryPart = root
	local nose = Instance.new("Part")
	nose.Name = "SafetyNose"
	nose.Shape = Enum.PartType.Ball
	nose.Size = Vector3.new(0.20, 0.20, 0.20)
	nose.Material = Enum.Material.Neon
	nose.Color = Color3.fromRGB(238, 89, 48)
	nose.Anchored = true
	nose.CanCollide, nose.CanTouch, nose.CanQuery = false, false, false
	nose.Parent = model
	local light = Instance.new("PointLight")
	light.Color = nose.Color
	light.Range = 5
	light.Brightness = 0.8
	light.Parent = nose
	model:PivotTo(CFrame.lookAt(position, position + direction) * CFrame.Angles(0, math.rad(90), 0))
	-- Align the cylinder's local X axis with the flight direction; nose goes toward -Z.
	local flight = CFrame.lookAt(position, position + direction)
	root.CFrame = flight * CFrame.Angles(0, math.rad(90), 0)
	nose.CFrame = flight * CFrame.new(0, 0, -0.42)
	model.Parent = workspace
	return model
end

local function explode(position, attacker, character, surfaceNormal)
	local visual = Instance.new("Part")
	visual.Name = "LauncherBlastVisual"
	visual.Shape = Enum.PartType.Ball
	visual.Size = Vector3.new(0.5, 0.5, 0.5)
	visual.CFrame = CFrame.new(position)
	visual.Anchored = true
	visual.CanCollide, visual.CanTouch, visual.CanQuery = false, false, false
	visual.Material = Enum.Material.Neon
	visual.Color = Color3.fromRGB(255, 143, 58)
	visual.Transparency = 0.12
	visual.Parent = workspace
	local light = Instance.new("PointLight")
	light.Color = visual.Color
	light.Range = BLAST_RADIUS * 1.5
	light.Brightness = 5
	light.Parent = visual
	TweenService:Create(visual, TweenInfo.new(0.32, Enum.EasingStyle.Quad, Enum.EasingDirection.Out), {
		Size = Vector3.new(BLAST_RADIUS * 1.65, BLAST_RADIUS * 1.65, BLAST_RADIUS * 1.65),
		Transparency = 1,
	}):Play()
	TweenService:Create(light, TweenInfo.new(0.30), {Brightness = 0}):Play()
	Debris:AddItem(visual, 0.4)

	local overlap = OverlapParams.new()
	overlap.FilterType = Enum.RaycastFilterType.Exclude
	overlap.FilterDescendantsInstances = {character, tool, visual}
	local seen = {}
	for _, part in ipairs(workspace:GetPartBoundsInRadius(position, BLAST_RADIUS, overlap)) do
		local model = part:FindFirstAncestorOfClass("Model")
		local humanoid = model and model:FindFirstChildOfClass("Humanoid")
		local root = model and model:FindFirstChild("HumanoidRootPart")
		if humanoid and root and humanoid.Health > 0 and model ~= character and not seen[humanoid] then
			seen[humanoid] = true
			local targetPlayer = Players:GetPlayerFromCharacter(model)
			local friendly = targetPlayer and attacker.Team ~= nil and targetPlayer.Team == attacker.Team
			local offset = root.Position - position
			if not friendly and offset.Magnitude > 0.05 and offset.Magnitude <= BLAST_RADIUS then
				local losParams = RaycastParams.new()
				losParams.FilterType = Enum.RaycastFilterType.Exclude
				losParams.FilterDescendantsInstances = {character, tool, visual}
				losParams.IgnoreWater = true
				-- Start just outside the impact surface. A ray beginning exactly at
				-- the hit point can treat that same wall as an initial overlap and miss it.
				local losOrigin = surfaceNormal and (position + surfaceNormal * 0.08) or position
				local obstruction = workspace:Raycast(losOrigin, root.Position - losOrigin, losParams)
				if obstruction == nil or obstruction.Instance:IsDescendantOf(model) then
					local alpha = 1 - offset.Magnitude / BLAST_RADIUS
					humanoid:TakeDamage(MIN_DAMAGE + (MAX_DAMAGE - MIN_DAMAGE) * alpha)
				end
			end
		end
	end
end

local function launch(player, character, target)
	local origin = muzzle.WorldPosition
	local offset = target - origin
	if offset.Magnitude < 4 then return end
	local direction = offset.Unit
	local projectile = makeRocket(origin + direction * 1.1, direction)
	local traveled = 0
	local previous = projectile.PrimaryPart.Position
	local params = RaycastParams.new()
	params.FilterType = Enum.RaycastFilterType.Exclude
	params.FilterDescendantsInstances = {character, tool, projectile}
	params.IgnoreWater = true
	local startedAt = os.clock()
	while projectile.Parent and traveled < RANGE and os.clock() - startedAt < 5 do
		local dt = RunService.Heartbeat:Wait()
		local stepDistance = math.min(SPEED * dt, RANGE - traveled)
		local nextPosition = previous + direction * stepDistance
		local hit = workspace:Raycast(previous, nextPosition - previous, params)
		if hit then
			projectile:Destroy()
			explode(hit.Position, player, character, hit.Normal)
			return
		end
		traveled += stepDistance
		local flight = CFrame.lookAt(nextPosition, nextPosition + direction)
		projectile.PrimaryPart.CFrame = flight * CFrame.Angles(0, math.rad(90), 0)
		local nose = projectile:FindFirstChild("SafetyNose")
		if nose then nose.CFrame = flight * CFrame.new(0, 0, -0.42) end
		previous = nextPosition
	end
	if projectile.Parent then
		projectile:Destroy()
		explode(previous, player, character)
	end
end

remote.OnServerEvent:Connect(function(player, action, target)
	if action == "Reload" then reload(player); return end
	if action ~= "Fire" or not finiteVector(target) then return end
	local character = getCharacter(player)
	if character == nil or reloading or ammo <= 0 then return end
	local now = os.clock()
	if lastShot[player] and now - lastShot[player] < SHOT_COOLDOWN then return end
	local origin = muzzle.WorldPosition
	local delta = target - origin
	if delta.Magnitude < 4 or delta.Magnitude > RANGE then return end
	lastShot[player] = now
	ammo -= 1
	updateAmmo()
	task.spawn(launch, player, character, target)
	if ammo <= 0 then reload(player) end
end)

Players.PlayerRemoving:Connect(function(player) lastShot[player] = nil end)
updateAmmo()
