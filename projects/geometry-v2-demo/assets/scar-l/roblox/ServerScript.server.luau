-- SCAR-L toy-game hitscan controller. Damage and ammunition are server owned.
local Players = game:GetService("Players")
local tool = script.Parent
local remote = tool:WaitForChild("ScarRemote")
local muzzlePart = tool:WaitForChild("FlashHider")
local muzzle = muzzlePart:WaitForChild("Muzzle")

local MAGAZINE_SIZE = 30
local RESERVE_START = 90
local FIRE_INTERVAL = 0.11
local RELOAD_SECONDS = 1.45
local MAX_RANGE = 500
local BODY_DAMAGE = 20
local HEAD_DAMAGE = 30

local ammo = MAGAZINE_SIZE
local reserve = RESERVE_START
local reloading = false
local lastShotAt = {}

tool:SetAttribute("Ammo", ammo)
tool:SetAttribute("ReserveAmmo", reserve)
tool:SetAttribute("Reloading", false)

local function setAmmo()
	tool:SetAttribute("Ammo", ammo)
	tool:SetAttribute("ReserveAmmo", reserve)
	tool:SetAttribute("Reloading", reloading)
end

local function getEquippedCharacter(player)
	local character = player.Character
	if character == nil or tool.Parent ~= character then
		return nil
	end
	local humanoid = character:FindFirstChildOfClass("Humanoid")
	if humanoid == nil or humanoid.Health <= 0 then
		return nil
	end
	return character, humanoid
end

local function reload(player)
	if getEquippedCharacter(player) == nil or reloading or ammo >= MAGAZINE_SIZE or reserve <= 0 then
		return
	end
	reloading = true
	setAmmo()
	task.delay(RELOAD_SECONDS, function()
		if tool.Parent == nil then
			return
		end
		local needed = MAGAZINE_SIZE - ammo
		local loaded = math.min(needed, reserve)
		ammo += loaded
		reserve -= loaded
		reloading = false
		setAmmo()
	end)
end

local function isFiniteVector(value)
	return typeof(value) == "Vector3"
		and value.X == value.X and value.Y == value.Y and value.Z == value.Z
		and math.abs(value.X) < 100000 and math.abs(value.Y) < 100000 and math.abs(value.Z) < 100000
end

remote.OnServerEvent:Connect(function(player, action, aimPosition)
	if action == "Reload" then
		reload(player)
		return
	end
	if action ~= "Fire" or not isFiniteVector(aimPosition) then
		return
	end
	local character = getEquippedCharacter(player)
	if character == nil or reloading then
		return
	end
	if muzzle == nil or not muzzle:IsA("Attachment") or not muzzle:IsDescendantOf(tool) then
		return
	end
	local now = os.clock()
	local previous = lastShotAt[player]
	if previous ~= nil and now - previous < FIRE_INTERVAL * 0.92 then
		return
	end
	local origin = muzzle.WorldPosition
	local difference = aimPosition - origin
	if difference.Magnitude < 1 then
		return
	end
	lastShotAt[player] = now
	if ammo <= 0 then
		reload(player)
		return
	end
	ammo -= 1
	setAmmo()

	local direction = difference.Unit * math.min(difference.Magnitude, MAX_RANGE)
	local params = RaycastParams.new()
	params.ExcludeInstances = {character, tool}
	params.IgnoreWater = true
	local result = workspace:Raycast(origin, direction, params)
	local endPosition = result and result.Position or (origin + direction)
	remote:FireAllClients("Shot", origin, endPosition)

	if result ~= nil then
		local model = result.Instance:FindFirstAncestorOfClass("Model")
		local humanoid = model and model:FindFirstChildOfClass("Humanoid")
		if humanoid ~= nil and humanoid.Health > 0 and model ~= character then
			local targetPlayer = Players:GetPlayerFromCharacter(model)
			if targetPlayer == nil or player.Team == nil or targetPlayer.Team ~= player.Team then
				humanoid:TakeDamage(result.Instance.Name == "Head" and HEAD_DAMAGE or BODY_DAMAGE)
			end
		end
	end

	if ammo <= 0 then
		reload(player)
	end
end)

Players.PlayerRemoving:Connect(function(player)
	lastShotAt[player] = nil
end)
