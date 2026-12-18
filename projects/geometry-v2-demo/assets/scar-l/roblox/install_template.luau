-- Run through Roblox Studio MCP execute_luau in Edit mode.
-- Generated from the checked-in server/client scripts by build_installer.py.
-- It adds a starter inventory Tool only; it does not save or publish the place.
__SOURCE_DECLARATIONS__

local StarterPack = game:GetService("StarterPack")
local existing = StarterPack:FindFirstChild("SCAR-L")
if existing ~= nil then
	if existing:GetAttribute("AssetGeneratorSCAR") ~= true then
		error("StarterPack already contains an unrelated SCAR-L; rename it before installing")
	end
	existing:Destroy()
end

local tool = Instance.new("Tool")
tool.Name = "SCAR-L"
tool.ToolTip = "Carabina SCAR-L estilizada | mantener para disparar"
tool.RequiresHandle = true
tool.CanBeDropped = false
tool.Grip = CFrame.new()
tool:SetAttribute("AssetGeneratorSCAR", true)
tool:SetAttribute("Ammo", 30)
tool:SetAttribute("ReserveAmmo", 90)
tool:SetAttribute("Reloading", false)

-- The authored Blender source is Z-up with a +X barrel. This map aligns +X
-- to Roblox forward (-Z), preserves width, and centers the pistol grip.
local function mapPoint(x, y, z)
	return Vector3.new(y, z + 0.30, -x - 0.35)
end

local colors = {
	polymer = Color3.fromRGB(168, 121, 73),
	polymer_light = Color3.fromRGB(202, 156, 90),
	metal = Color3.fromRGB(48, 58, 66),
	metal_light = Color3.fromRGB(90, 105, 114),
	rubber = Color3.fromRGB(24, 28, 31),
	sight = Color3.fromRGB(13, 16, 19),
	glass = Color3.fromRGB(68, 148, 165),
	accent = Color3.fromRGB(224, 130, 42),
}

local function attach(part)
	part.Parent = tool
	if part ~= tool:FindFirstChild("Handle") then
		local weld = Instance.new("WeldConstraint")
		weld.Name = part.Name .. "_Weld"
		weld.Part0 = tool.Handle
		weld.Part1 = part
		weld.Parent = tool.Handle
	end
	part:SetAttribute("AssetGeneratorScarPart", true)
	return part
end

local function block(name, center, size, material, bevel)
	local part = Instance.new("Part")
	part.Name = name
	part.Size = Vector3.new(size[2], size[3], size[1])
	part.CFrame = tool.Handle.CFrame * CFrame.new(mapPoint(center[1], center[2], center[3]))
	part.Color = colors[material]
	part.Material = (material == "metal" or material == "metal_light") and Enum.Material.Metal
		or material == "rubber" and Enum.Material.Rubber
		or Enum.Material.SmoothPlastic
	part.TopSurface = Enum.SurfaceType.Smooth
	part.BottomSurface = Enum.SurfaceType.Smooth
	part.Anchored = false
	part.CanCollide = false
	part.CanTouch = false
	part.CanQuery = false
	part.Massless = true
	part:SetAttribute("VisualEdgeBreak", bevel or 0)
	return attach(part)
end

local function cylinderX(name, center, radius, length, material, segments)
	local part = Instance.new("Part")
	part.Name = name
	part.Shape = Enum.PartType.Cylinder
	part.Size = Vector3.new(length, radius * 2, radius * 2)
	part.CFrame = tool.Handle.CFrame
		* CFrame.new(mapPoint(center[1], center[2], center[3]))
		* CFrame.Angles(0, math.rad(90), 0)
	part.Color = colors[material]
	part.Material = (material == "metal" or material == "metal_light") and Enum.Material.Metal
		or material == "glass" and Enum.Material.Glass or Enum.Material.SmoothPlastic
	part.Anchored = false
	part.CanCollide = false
	part.CanTouch = false
	part.CanQuery = false
	part.Massless = true
	part:SetAttribute("VisualSegments", segments or 16)
	return attach(part)
end

local function beam(name, startPoint, endPoint, width, depth, material, bevel)
	local a = mapPoint(startPoint[1], startPoint[2], startPoint[3])
	local b = mapPoint(endPoint[1], endPoint[2], endPoint[3])
	local part = Instance.new("Part")
	part.Name = name
	part.Size = Vector3.new(depth, width, (b - a).Magnitude)
	part.CFrame = tool.Handle.CFrame * CFrame.lookAt((a + b) * 0.5, b)
	part.Color = colors[material]
	part.Material = (material == "metal" or material == "metal_light") and Enum.Material.Metal
		or material == "rubber" and Enum.Material.Rubber or Enum.Material.SmoothPlastic
	part.Anchored = false
	part.CanCollide = false
	part.CanTouch = false
	part.CanQuery = false
	part.Massless = true
	part:SetAttribute("VisualEdgeBreak", bevel or 0)
	return attach(part)
end

-- Pistol grip is the Roblox Handle; all other subassemblies weld to it.
local handle = Instance.new("Part")
handle.Name = "Handle"
handle.Size = Vector3.new(0.225, 0.38, 0.20)
handle.CFrame = CFrame.new(0, 5, 0)
handle.Color = colors.polymer
handle.Material = Enum.Material.SmoothPlastic
handle.Anchored = false
handle.CanCollide = false
handle.CanTouch = false
handle.CanQuery = false
handle.Massless = false
handle.Parent = tool

-- Receivers and magazine well.
block("UpperReceiver", {-.20, 0, .095}, {1.04, .34, .235}, "metal", .035)
block("EjectionPort", {.03, -.176, .105}, {.25, .012, .075}, "rubber", .008)
block("EjectionCover", {.04, -.185, .11}, {.19, .012, .04}, "metal_light", .006)
block("LowerReceiver", {-.22, 0, -.075}, {.78, .285, .13}, "polymer", .022)
block("MagazineWell", {-.12, 0, -.18}, {.28, .245, .115}, "metal", .015)

-- Handguard, side rails, and raised top rail.
block("Handguard", {.56, 0, .085}, {.66, .31, .205}, "polymer", .025)
for _, side in ipairs({-1, 1}) do
	block("SideRail", {.56, side * .163, .09}, {.53, .045, .12}, "metal", .009)
	for index = 0, 10 do
		block("SideRailTooth", {.32 + index * .047, side * .19, .09}, {.026, .035, .14}, "metal_light", .004)
	end
end
block("TopRailBase", {.10, 0, .235}, {1.28, .115, .045}, "metal", .008)
for index = 0, 23 do
	block("TopRailTooth", {-.51 + index * .052, 0, .267}, {.028, .135, .025}, "metal_light", .003)
end

-- Barrel, gas block, and muzzle. Attachment is on the outward crown.
cylinderX("Barrel", {1.30, 0, .105}, .038, .96, "metal", 20)
cylinderX("GasBlock", {.93, 0, .105}, .07, .13, "metal_light", 16)
local muzzlePart = cylinderX("FlashHider", {1.80, 0, .105}, .063, .18, "metal", 12)
cylinderX("MuzzleCrown", {1.895, 0, .105}, .047, .012, "rubber", 16)
local muzzle = Instance.new("Attachment")
muzzle.Name = "Muzzle"
muzzle.Position = Vector3.new(.09, 0, 0)
muzzle.Parent = muzzlePart

-- Folding skeletal stock with cheek riser and rubber butt.
block("StockHinge", {-.76, 0, .105}, {.16, .39, .24}, "metal", .025)
for _, side in ipairs({-1, 1}) do
	local y = side * .145
	beam("StockUpperStrut", {-.80, y, .18}, {-1.49, y, .18}, .075, .07, "polymer_light", .012)
	beam("StockLowerStrut", {-.80, y, -.01}, {-1.49, y, .06}, .075, .07, "polymer", .012)
	beam("StockDiagonal", {-1.17, y, .17}, {-1.38, y, -.01}, .06, .06, "polymer_light", .009)
end
block("CheekRiser", {-1.13, 0, .24}, {.52, .34, .085}, "polymer_light", .025)
block("Buttpad", {-1.57, 0, .075}, {.16, .39, .29}, "rubber", .035)
block("StockLatch", {-1.03, -.20, .005}, {.18, .025, .08}, "metal", .008)

-- Angled grip, detachable magazine, and curved trigger loop.
beam("PistolGripCore", {-.31, 0, -.115}, {-.39, 0, -.50}, .20, .225, "polymer", .025)
block("PistolGripPanelLeft", {-.39, -.119, -.34}, {.14, .018, .26}, "polymer_light", .014)
block("PistolGripPanelRight", {-.39, .119, -.34}, {.14, .018, .26}, "polymer_light", .014)
beam("MagazineBody", {-.10, 0, -.14}, {-.02, 0, -.59}, .225, .205, "polymer", .018)
block("MagazineFloorplate", {-.02, 0, -.62}, {.26, .23, .045}, "rubber", .01)
for _, side in ipairs({-1, 1}) do
	block("MagazineRidge", {-.055, side * .108, -.39}, {.075, .014, .29}, "polymer_light", .008)
end
beam("TriggerGuardFront", {.04, 0, -.12}, {.01, 0, -.30}, .035, .04, "metal_light", .008)
beam("TriggerGuardBottom", {.01, 0, -.30}, {-.27, 0, -.30}, .035, .04, "metal_light", .008)
beam("TriggerGuardRear", {-.27, 0, -.30}, {-.31, 0, -.13}, .035, .04, "metal_light", .008)
beam("Trigger", {-.10, -.005, -.12}, {-.13, -.005, -.25}, .027, .03, "metal", .006)

-- Folding iron sights and compact optic.
for _, sight in ipairs({{-.47, "Rear"}, {.76, "Front"}}) do
	local x, label = sight[1], sight[2]
	block(label .. "SightBase", {x, 0, .315}, {.11, .11, .07}, "metal", .009)
	block(label .. "SightPost", {x, 0, .385}, {.035, .035, label == "Front" and .10 or .075}, "sight", .006)
	if label == "Rear" then
		for _, side in ipairs({-1, 1}) do
			block("RearSightEar", {x, side * .055, .37}, {.04, .025, .09}, "metal_light", .006)
		end
	end
end
block("OpticMount", {-.12, 0, .345}, {.28, .17, .09}, "metal", .012)
block("OpticHousing", {-.12, 0, .48}, {.25, .20, .22}, "sight", .035)
cylinderX("OpticFrontLens", {.005, 0, .48}, .073, .012, "glass", 20)
cylinderX("OpticRearLens", {-.245, 0, .48}, .073, .012, "glass", 20)

-- Charging handle, safety selectors, receiver pins, and control levers.
block("ChargingHandle", {.05, -.215, .215}, {.13, .075, .045}, "metal_light", .01)
for _, side in ipairs({-1, 1}) do
	cylinderX("SelectorAxle", {-.38, side * .16, -.055}, .052, .055, "metal", 16)
	beam("SelectorLever", {-.38, side * .19, -.055}, {-.46, side * .19, -.015}, .028, .025, "accent", .005)
	for _, x in ipairs({-.58, -.29, .18}) do
		cylinderX("ReceiverPin", {x, side * .176, .025}, .023, .018, "metal_light", 12)
	end
end
block("BoltRelease", {-.34, -.195, -.075}, {.08, .025, .075}, "metal_light", .008)
block("MagazineRelease", {.01, -.20, -.11}, {.065, .025, .045}, "accent", .006)
block("SerialPlate", {-.38, -.184, .115}, {.19, .012, .035}, "metal_light", .005)

local remote = Instance.new("RemoteEvent")
remote.Name = "ScarRemote"
remote.Parent = tool

local serverScript = Instance.new("Script")
serverScript.Name = "ScarServer"
serverScript.Source = SERVER_SOURCE
serverScript.Parent = tool

local clientScript = Instance.new("LocalScript")
clientScript.Name = "ScarClient"
clientScript.Source = CLIENT_SOURCE
clientScript.Parent = tool

tool.Parent = StarterPack
game:GetService("ChangeHistoryService"):SetWaypoint("Instalar SCAR-L Roblox Tool")
return {name = tool.Name, parent = tool.Parent:GetFullName(), partCount = #tool:GetDescendants(), handle = tool:FindFirstChild("Handle") ~= nil}
