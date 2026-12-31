-- BeamSkin Studio's testing mode, the part inside BeamNG.drive (core/testing/game.py starts it).
-- Works through /bssTest/job_<n>.json: puts every skin on its vehicle, takes pictures and writes down what the
-- game made of it. In a job to look around, a small window goes from one to the next.
local M = {}

local dir = "/bssTest/"
local exposure = 8.3                    -- of the photo studio
local levels = {"showroom_v2_lighting_simple", "showroom_v2", "smallgrid"}      -- (the first is the game's own photo studio)
local frames, asked, ready, nextJob = 0, false, false, 1
local work                              -- the coroutine that does a job
local show                              -- {items, index, marks, job}: looking around
local idle = 0                          -- since when there is nothing to do
local changed = {}                      -- file in /temp/ -> when the game wrote it
local im

local function note(text) log("I", "bssTest", text) end
local function wait(count) for _ = 1, count do coroutine.yield() end end

local function put(name, data)          -- (whole or not at all: it is read by another program)
  jsonWriteFile(dir .. name .. ".part", data, true)
  FS:renameFile(dir .. name .. ".part", dir .. name)
end

-- ---------------------------------------------------------------- vehicles
local function place()
  local names = scenetree.findClassObjects("SpawnSphere")
  local sphere = names and names[1] and scenetree.findObject(names[1])
  if sphere then return vec3(sphere:getPosition()), quat(sphere:getRotation()) end
  return vec3(0, 0, 0.2), quat(0, 0, 0, 1)
end

local function clear()
  for i = be:getObjectCount() - 1, 0, -1 do
    local vehicle = be:getObject(i)
    if vehicle then vehicle:delete() end
  end
end

local function spawnItem(item)
  local pos, rot = place()
  clear()
  local vehicle = core_vehicles.spawnNewVehicle(item.model, {config = item.config, pos = pos, rot = rot, autoEnterVehicle = true,
    cling = true, canSpawnAnotherVehicleCheck = false})
  if type(vehicle) ~= "userdata" then return nil end
  local id = vehicle:getId()
  for _ = 1, 300 do
    coroutine.yield()
    vehicle = getObjectByID(id)
    local data = vehicle and core_vehicle_manager.getVehicleData(id)
    if data and data.vdata then return vehicle, data end
  end
end

local function chosenParts(tree, found)
  if type(tree) ~= "table" then return found end
  if tree.chosenPartName and tree.chosenPartName ~= "" then found[tree.id or tree.path or tree.chosenPartName] = tree.chosenPartName end
  for _, child in pairs(tree.children or {}) do chosenParts(child, found) end
  return found
end

-- ---------------------------------------------------------------- pictures
-- as near as possible with the whole vehicle in the picture
local function camera(vehicle, shot)
  local box = vehicle:getSpawnWorldOOBB()           -- (much larger than the vehicle: only its directions are used)
  local back = (vec3(box:getAxis(0)) * shot.side + vec3(box:getAxis(1)) * shot.along + vec3(0, 0, 1) * shot.up):normalized()
  local right = vec3(0, 0, 1):cross(back):normalized()          -- (back: from the vehicle to the camera)
  local up = back:cross(right)
  local nodes, node = {}, vec3()
  for i = 0, vehicle:getNodeCount() - 1 do
    node:set(vehicle:getNodePosition(i))
    nodes[i + 1] = {node:dot(right), node:dot(up), node:dot(back)}
  end
  local fov = 24
  local tall = math.tan(math.rad(fov / 2)) * 0.88
  local wide = tall * shot.width / shot.height
  local x, y, distance = 0, 0, 10
  for _ = 1, 8 do                                   -- (perspective: the middle and the distance depend on each other)
    local left, most, low, high = 1e9, -1e9, 1e9, -1e9
    for _, n in ipairs(nodes) do
      local away = math.max(distance - n[3], 0.5)
      local u, v = (n[1] - x) / away, (n[2] - y) / away
      left, most, low, high = math.min(left, u), math.max(most, u), math.min(low, v), math.max(high, v)
    end
    x, y = x + (left + most) / 2 * distance, y + (low + high) / 2 * distance
    local need = 1
    for _, n in ipairs(nodes) do
      need = math.max(need, n[3] + math.max(math.abs(n[1] - x) / wide, math.abs(n[2] - y) / tall))
    end
    distance = need
  end
  return vehicle:getPosition() + right * x + up * y + back * distance, quatFromDir(-back, vec3(0, 0, 1)), fov
end

local function view(vehicle, shot, name)            -- a camera of its own that only sees the vehicle
  local pos, rot, fov = camera(vehicle, shot)
  local it = RenderViewManagerInstance:getOrCreateView(name)
  it.luaOwned = true
  local at = QuatF(rot.x, rot.y, rot.z, rot.w):getMatrix()
  at:setPosition(pos)
  it.renderCubemap = false
  it.cameraMatrix = at
  it.resolution = Point2I(shot.width, shot.height)
  it.viewPort = RectI(0, 0, shot.width, shot.height)
  it.namedTexTargetColor = name
  it.frustum = Frustum.construct(false, math.rad(fov), shot.width / shot.height, 0.1, 2000)
  it.fov = fov
  it.renderEditorIcons = false
  it.useManualEV = true
  it.manualEV = exposure
  it:enterFocusObjectsMode()
  it:addFocusObject(vehicle)
  return it
end

local function loading()                -- textures that are not there in full yet
  local fine, now = pcall(function() return Engine.Render.getTextureStreamingStats().pendingRequests end)
  return fine and (now or 0) > 0
end

local function shoot(vehicle, shots, name)          -- all at the same time
  local views, pictures = {}, {}
  for i, shot in ipairs(shots) do views[i] = view(vehicle, shot, "bssTest" .. i) end
  -- (what it needs in which size is only known when it is drawn, and it asks several times)
  local quiet, t = 0, os.clock()
  while (quiet < 12 or os.clock() - t < shots[1].delay) and os.clock() - t < 4 do
    coroutine.yield()
    quiet = loading() and 0 or quiet + 1
  end
  for i, shot in ipairs(shots) do
    local file = dir .. "pictures/" .. name .. "_" .. shot.name .. ".png"
    FS:removeFile(file)
    if views[i]:saveToDisk(file) then table.insert(pictures, {name = shot.name, file = file}) end
    RenderViewManagerInstance:destroyView(views[i])
  end
  return pictures
end

-- The game makes its own textures from .png files when it needs them, and shows a pink one until then.
local function waitForTextures(item, already)
  local t, last, unused = os.clock(), 0, {}
  for _, file in ipairs(item.textures or {}) do
    if not already[file] then
      while not (changed[file] and FS:fileExists(file)) and os.clock() - t < 5 do coroutine.yield() end
      if not FS:fileExists(file) then table.insert(unused, file) end
      last = math.max(last, changed[file] or 0)
    end
  end
  while os.clock() - last < 0.3 do
    coroutine.yield()
    for _, file in ipairs(item.textures) do last = math.max(last, changed[file] or 0) end
  end
  return unused
end

-- ---------------------------------------------------------------- jobs
local function test(job, index, item)
  local t = os.clock()
  local result = {id = item.id, index = index}
  note("begin " .. item.id)
  put("now.json", {id = item.id, job = job.number})
  local already = {}
  for _, file in ipairs(item.textures or {}) do
    already[file], changed[file] = FS:fileExists(file), nil
  end
  local vehicle, data = spawnItem(item)
  if vehicle then
    result.spawned = true
    wait(job.settle or 4)
    result.materials = vehicle:getMaterialNames()
    result.parts = chosenParts(data.config and data.config.partsTree, {})
    result.unused = waitForTextures(item, already)
    note("pictures " .. item.id)
    result.pictures = shoot(vehicle, job.shots, item.file)
  end
  result.seconds = os.clock() - t
  note("end " .. item.id)
  put(string.format("result_%d_%d.json", job.number, index), result)
end

local function present(item)            -- for looking around: the game's own camera, first from the front
  local vehicle = spawnItem(item)
  commands.setGameCamera()
  if not vehicle then return end
  core_camera.setByName(0, "orbit", false)
  core_camera.setDefaultRotation(vehicle:getId(), vec3(145, -12, 0))
  core_camera.resetCamera(0)
end

local function run(job)
  if job.look then
    simTimeAuthority.pause(false)
    -- (the photo studio brings a tool with a window, and boxes around the vehicle)
    local tools = {}
    for _, tool in ipairs(core_flowgraphManager.getAllManagers()) do table.insert(tools, tool) end
    for _, tool in ipairs(tools) do core_flowgraphManager.removeManager(tool) end
    wait(3)
    local light = scenetree.findObject("PostEffectLocalExposureObject")
    if light then light.autoExposure, light.manualEV = false, exposure end
    show = {items = job.items, index = math.max(1, job.start or 1), job = job, marks = {}}
    present(show.items[show.index])
    return
  end
  show = nil
  simTimeAuthority.pause(true)                      -- (nothing moves: the same picture every time)
  ui_visibility.setCef(false)                       -- (behind some of its dialogs the game blurs everything)
  commands.setFreeCamera()                          -- (the game's own view, out of the way of the pictures)
  local pos = place()
  core_camera.setPosRot(0, pos.x, pos.y, pos.z + 60, -0.7071, 0, 0, 0.7071)
  for index, item in ipairs(job.items) do
    local fine, reason = xpcall(test, debug.traceback, job, index, item)
    if not fine then
      put(string.format("result_%d_%d.json", job.number, index), {id = item.id, index = index, error = tostring(reason)})
    end
  end
  put(string.format("done_%d.json", job.number), {job = job.number})
end

-- ---------------------------------------------------------------- looking around
local function go(step)
  show.index = (show.index - 1 + step) % #show.items + 1
  local item = show.items[show.index]
  work = coroutine.create(function() present(item) end)
end

local function mark(right)
  local item = show.items[show.index]
  show.marks[item.id] = right and "right" or "wrong"
  put(string.format("marks_%d.json", show.job.number), show.marks)
  if show.index < #show.items then go(1) end
end

local function window()
  im = im or ui_imgui
  local item = show.items[show.index]
  local corner = im.GetMainViewport().Pos           -- (of the game's window on the screen)
  im.SetNextWindowPos(im.ImVec2(corner.x + 20, corner.y + 60), im.Cond_Appearing)
  im.SetNextWindowSize(im.ImVec2(430, 0), im.Cond_Appearing)
  if im.Begin("BeamSkin Studio - Testing") then
    im.TextUnformatted(string.format("%d of %d", show.index, #show.items))
    im.TextUnformatted(item.title or item.id)
    im.PushTextWrapPos(0)
    im.TextUnformatted(item.right or "")
    im.PopTextWrapPos()
    local said = show.marks[item.id]
    im.TextUnformatted(said and ("You said: " .. said) or " ")
    local busy = work ~= nil
    if im.Button("< Previous", im.ImVec2(100, 32)) and not busy then go(-1) end
    im.SameLine()
    if im.Button("Next >", im.ImVec2(100, 32)) and not busy then go(1) end
    im.SameLine()
    if im.Button("Right", im.ImVec2(80, 32)) and not busy then mark(true) end
    im.SameLine()
    if im.Button("Wrong", im.ImVec2(80, 32)) and not busy then mark(false) end
  end
  im.End()
end

-- ----------------------------------------------------------------
local function onUpdate()
  frames = frames + 1
  if frames == 5 then                               -- (it asks about these in front of everything at a first start)
    settings.setValue("onlineFeatures", "disable")
    settings.setValue("telemetry", "disable")
  end
  if not asked and frames > 20 then
    asked = true
    for _, name in ipairs(levels) do
      if core_levels.getLevelByName(name) and freeroam_freeroam.startFreeroamByName(name, nil, nil, false) then break end
    end
  end
  if not ready then
    if asked and frames > 60 and getMissionFilename() ~= "" and worldReadyState == 2 then
      ready, idle = frames, os.clock()
      put("ready.json", {level = getCurrentLevelIdentifier(), version = beamng_versionb})
    end
    return
  end
  if frames < ready + 30 then return end
  if work or show then
    idle = os.clock()
  elseif os.clock() - idle > 90 then                -- (BeamSkin Studio is gone)
    note("nothing more to do")
    idle = os.clock()
    quit()
  end
  if work then
    local fine, reason = coroutine.resume(work)
    if not fine then log("E", "bssTest", tostring(reason) .. debug.traceback(work)) end
    if coroutine.status(work) == "dead" then work = nil end
  else
    local file = dir .. "job_" .. nextJob .. ".json"
    if FS:fileExists(file) then
      local job = jsonReadFile(file)
      if job then
        job.number, nextJob = nextJob, nextJob + 1
        work = coroutine.create(run)
        coroutine.resume(work, job)
        if coroutine.status(work) == "dead" then work = nil end
      end
    end
  end
  if show then window() end
end

M.onUpdate = onUpdate
M.onFileChanged = function(file) if file:sub(1, 6) == "/temp/" then changed[file] = os.clock() end end
M.onExtensionLoaded = function() setExtensionUnloadMode("bssTest", "manual") end

return M
