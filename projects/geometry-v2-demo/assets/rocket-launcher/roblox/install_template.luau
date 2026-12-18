-- One-shot Studio installer. Adds a server-authoritative toy launcher to StarterPack.
__SOURCE_DECLARATIONS__

local StarterPack = game:GetService("StarterPack")
local existing = StarterPack:FindFirstChild("Bazuca")
if existing then
	if existing:GetAttribute("AssetGeneratorLauncher") ~= true then
		error("StarterPack already contains an unrelated Bazuca; rename it before installing")
	end
	existing:Destroy()
end

local tool = Instance.new("Tool")
tool.Name = "Bazuca"
tool.ToolTip = "Apunta con la mira y dispara un cohete explosivo"
tool.RequiresHandle = true
tool.CanBeDropped = false
tool.Grip = CFrame.new(0, -0.35, -0.55)
tool:SetAttribute("AssetGeneratorLauncher", true)
tool:SetAttribute("Ammo", 1)
tool:SetAttribute("ReserveAmmo", 5)
tool:SetAttribute("Reloading", false)

local colors = {
	olive = Color3.fromRGB(78, 93, 57), oliveLight = Color3.fromRGB(112, 123, 78),
	steel = Color3.fromRGB(47, 54, 52), steelLight = Color3.fromRGB(94, 100, 94),
	rubber = Color3.fromRGB(26, 31, 28), orange = Color3.fromRGB(223, 83, 44),
	cream = Color3.fromRGB(205, 190, 145), glass = Color3.fromRGB(56, 116, 116),
}

local handle = Instance.new("Part")
handle.Name = "Handle"
handle.Size = Vector3.new(0.34, 0.38, 0.48)
handle.CFrame = CFrame.new(0, 5, 0)
handle.Color = colors.olive
handle.Material = Enum.Material.SmoothPlastic
handle.Anchored = false
handle.CanCollide = false
handle.CanTouch = false
handle.CanQuery = false
handle.Massless = false
handle.Parent = tool

local function attach(part, localTransform)
	part.Anchored = false
	part.CanCollide = false
	part.CanTouch = false
	part.CanQuery = false
	part.Massless = true
	part.TopSurface = Enum.SurfaceType.Smooth
	part.BottomSurface = Enum.SurfaceType.Smooth
	part.CFrame = handle.CFrame * localTransform
	part.Parent = tool
	local weld = Instance.new("WeldConstraint")
	weld.Part0 = handle
	weld.Part1 = part
	weld.Parent = handle
	return part
end

local function makePart(name, size, localCF, color, material, shape)
	local part = Instance.new("Part")
	part.Name = name
	part.Size = size
	part.Shape = shape or Enum.PartType.Block
	part.Color = colors[color]
	part.Material = material or Enum.Material.SmoothPlastic
	return attach(part, localCF)
end

local function block(name, position, size, color, material)
	return makePart(name, Vector3.new(size[1], size[2], size[3]),
		CFrame.new(position[1], position[2], position[3]), color, material)
end

local function tube(name, z, radius, length, color, material)
	local cf = CFrame.new(0, 0.08, z) * CFrame.Angles(0, math.rad(90), 0)
	return makePart(name, Vector3.new(length, radius * 2, radius * 2), cf, color, material, Enum.PartType.Cylinder)
end

-- Continuous launcher tube and open, reinforced muzzle.
tube("LaunchTube", -1.02, 0.285, 4.62, "olive", Enum.Material.Metal)
tube("RearCap", 1.34, 0.315, 0.18, "rubber", Enum.Material.Rubber)
tube("RearRim", 1.22, 0.326, 0.10, "steelLight", Enum.Material.Metal)
tube("RearShoulderPad", 1.48, 0.335, 0.16, "rubber", Enum.Material.Rubber)
tube("MuzzleWarningBand", -3.13, 0.31, 0.10, "orange", Enum.Material.SmoothPlastic)
tube("MuzzleCollar", -3.30, 0.375, 0.22, "steelLight", Enum.Material.Metal)
tube("MuzzleInnerLip", -3.425, 0.285, 0.045, "rubber", Enum.Material.Rubber)
tube("MuzzleBore", -3.45, 0.205, 0.025, "rubber", Enum.Material.SmoothPlastic)
for _, z in ipairs({-2.65, -1.95, -0.35, 0.42}) do
	tube("TubeReinforcementBand", z, 0.303, 0.07, "steel", Enum.Material.Metal)
end

-- Raised carry handle and clear front/rear sights.
block("CarryHandleBase", {0, 0.39, -0.72}, {0.88, 0.12, 0.14}, "steel", Enum.Material.Metal)
block("CarryHandleFrontPost", {0, 0.59, -0.30}, {0.12, 0.34, 0.15}, "steelLight", Enum.Material.Metal)
block("CarryHandleRearPost", {0, 0.56, -1.20}, {0.12, 0.27, 0.15}, "steelLight", Enum.Material.Metal)
block("CarryHandleBridge", {0, 0.70, -0.75}, {0.72, 0.10, 0.13}, "oliveLight", Enum.Material.Metal)
block("FrontSightPost", {0, 0.54, -2.46}, {0.06, 0.30, 0.08}, "steelLight", Enum.Material.Metal)
block("FrontSightGuardLeft", {-0.11, 0.49, -2.46}, {0.08, 0.10, 0.08}, "steel", Enum.Material.Metal)
block("FrontSightGuardRight", {0.11, 0.49, -2.46}, {0.08, 0.10, 0.08}, "steel", Enum.Material.Metal)
block("RearSightAperture", {0, 0.60, 1.02}, {0.08, 0.16, 0.08}, "rubber", Enum.Material.Rubber)

-- Trigger, angled grip, and a short stabilizing forward grip.
block("TriggerBlock", {0, -0.31, -0.65}, {0.35, 0.34, 0.46}, "steel", Enum.Material.Metal)
block("TriggerGuard", {0, -0.55, -0.72}, {0.29, 0.055, 0.35}, "steelLight", Enum.Material.Metal)
block("Trigger", {0, -0.50, -0.68}, {0.07, 0.17, 0.08}, "orange", Enum.Material.Metal)
block("RearGrip", {0, -0.88, -0.62}, {0.28, 0.56, 0.34}, "rubber", Enum.Material.Rubber)
block("RearGripPanelLeft", {-0.15, -0.88, -0.62}, {0.035, 0.38, 0.24}, "oliveLight", Enum.Material.SmoothPlastic)
block("RearGripPanelRight", {0.15, -0.88, -0.62}, {0.035, 0.38, 0.24}, "oliveLight", Enum.Material.SmoothPlastic)
block("ForwardSupport", {0, -0.28, -1.92}, {0.30, 0.42, 0.30}, "oliveLight", Enum.Material.Metal)
block("ForwardGrip", {0, -0.62, -1.92}, {0.25, 0.34, 0.27}, "rubber", Enum.Material.Rubber)

-- Side rivets and readable warning/serial plates.
for _, side in ipairs({-1, 1}) do
	for _, z in ipairs({-2.40, -1.45, -0.50, 0.35}) do
		local pin = makePart("TubeRivet", Vector3.new(0.045, 0.045, 0.035),
			CFrame.new(side * 0.292, 0.08, z) * CFrame.Angles(0, 0, math.rad(90)), "steelLight", Enum.Material.Metal, Enum.PartType.Cylinder)
	end
end
block("WarningPlate", {-0.296, 0.19, -0.88}, {0.025, 0.17, 0.34}, "orange", Enum.Material.Neon)
block("SerialPlate", {-0.296, 0.10, 0.27}, {0.025, 0.12, 0.27}, "cream", Enum.Material.Metal)

local muzzle = Instance.new("Attachment")
muzzle.Name = "Muzzle"
muzzle.Position = Vector3.new(0, 0.08, -3.52)
muzzle.Parent = handle

local remote = Instance.new("RemoteEvent")
remote.Name = "LauncherRemote"
remote.Parent = tool
local server = Instance.new("Script")
server.Name = "LauncherServer"
server.Source = SERVER_SOURCE
server.Parent = tool
local client = Instance.new("LocalScript")
client.Name = "LauncherClient"
client.Source = CLIENT_SOURCE
client.Parent = tool

tool.Parent = StarterPack
game:GetService("ChangeHistoryService"):SetWaypoint("Instalar Bazuca Roblox Tool")
return {name = tool.Name, parent = tool.Parent:GetFullName(), parts = #tool:GetDescendants(), hasMuzzle = muzzle.Parent ~= nil}
