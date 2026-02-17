local _, addon = ...

local STATE_IDLE = "IDLE"
local STATE_APPLYING = "APPLYING"
local STATE_COMMITTED = "COMMITTED"
local STATE_FAILED = "FAILED"

local COMMIT_TIMEOUT = 5

local state = STATE_IDLE
local pendingContentType = nil
local commitTimer = nil

local function CancelCommitTimer()
    if commitTimer then
        commitTimer:Cancel()
        commitTimer = nil
    end
end

local function SetState(newState)
    state = newState
    if newState == STATE_IDLE then
        pendingContentType = nil
        CancelCommitTimer()
    end
end

function addon:GetLoadoutManagerState()
    return state
end

-- Track names that ImportLoadout is creating configs for.
-- C_ClassTalents.ImportLoadout creates a NEW config rather than updating
-- the target in-place, so we need to intercept TRAIT_CONFIG_CREATED to
-- store the correct (new) configID and avoid a re-trigger loop.
-- Values are the talentCode string (truthy, and used by HandleImportCreation
-- to persist alongside the configID so we can skip re-comparison on reload).
local pendingImports = {}

-- Track async RequestNewConfig calls to prevent duplicate creation.
-- Only used by EnsureEncounterLoadout (general loadouts use ImportLoadout directly).
local pendingCreations = {}

-- Find the newest loadout matching the given name.
-- Returns configID or nil.  Always picks the last (highest-ID) match so
-- that after ImportLoadout creates a populated config alongside an older
-- empty template, we find the populated one.
function addon:FindLoadout(name)
    local specID = PlayerUtil.GetCurrentSpecID()
    if not specID then
        return nil
    end

    local configIDs = C_ClassTalents.GetConfigIDsBySpecID(specID)
    if not configIDs then
        return nil
    end

    local foundConfigID = nil
    for _, configID in ipairs(configIDs) do
        local configInfo = C_Traits.GetConfigInfo(configID)
        if configInfo and configInfo.name == name then
            foundConfigID = configID
        end
    end

    return foundConfigID
end

-- Find or create a loadout by name (used by encounter loadouts only).
-- Returns the newest matching configID, or nil if creation is pending.
function addon:FindOrCreateLoadout(name)
    local specID = PlayerUtil.GetCurrentSpecID()
    if not specID then
        return nil
    end

    local key = specID .. ":" .. name

    local configIDs = C_ClassTalents.GetConfigIDsBySpecID(specID)
    local foundConfigID = nil
    if configIDs then
        for _, configID in ipairs(configIDs) do
            local configInfo = C_Traits.GetConfigInfo(configID)
            if configInfo and configInfo.name == name then
                foundConfigID = configID
            end
        end
    end

    if foundConfigID then
        pendingCreations[key] = nil
        return foundConfigID
    end

    -- Already requested creation; wait for TRAIT_CONFIG_CREATED
    if pendingCreations[key] then
        if self:IsDebugMode() then
            self:LogInfo("FindOrCreateLoadout: '" .. name .. "' creation already pending, skipping")
        end
        return nil
    end

    if self:IsDebugMode() then
        local slotCount = configIDs and #configIDs or 0
        local names = {}
        if configIDs then
            for _, cid in ipairs(configIDs) do
                local info = C_Traits.GetConfigInfo(cid)
                names[#names + 1] = info and ("'" .. info.name .. "'") or "nil"
            end
        end
        self:LogInfo("FindOrCreateLoadout: '" .. name .. "' not found among [" .. table.concat(names, ", ") .. "], requesting creation (existing slots: " .. slotCount .. ")")
    end

    local result = C_ClassTalents.RequestNewConfig(name)
    if self:IsDebugMode() then
        self:LogInfo("FindOrCreateLoadout: RequestNewConfig('" .. name .. "') returned " .. tostring(result))
    end
    if result then
        pendingCreations[key] = true
    end

    return nil
end

-- Talent export string format (from Blizzard_ClassTalentImportExport.lua):
--
-- HEADER (fixed 152 bits):
--   8 bits  - serialization version
--   16 bits - specID
--   128 bits - treeHash (zero-filled in third-party strings; skipped by
--              Blizzard on import when zeroed, so pipeline-generated and
--              in-game exports will differ here)
--
-- BODY (variable-length, one entry per node from C_Traits.GetTreeNodes):
--   Per node (1-12 bits depending on state):
--     1 bit  isNodeSelected
--     if selected:
--       1 bit  isNodePurchased
--       if purchased:
--         1 bit  isPartiallyRanked
--         if partial: 6 bits ranksPurchased
--         1 bit  isChoiceNode
--         if choice: 2 bits choiceEntryIndex (zero-based)
--
-- Because the body is variable-length, different builds CAN produce
-- different total bit counts (unselected nodes = 1 bit; fully-ranked
-- choice nodes = 6 bits).  A bit-for-bit comparison after the header
-- is correct because the encoding is deterministic: same tree + same
-- selections → identical bit stream.  We compare at the bit level to
-- handle the header/body boundary falling mid-character (152 / 6 = 25.33).
--
-- Padding: the last base64 char may contain up to 5 padding bits.  Both
-- exports for the same tree produce the same node count → same body
-- length → same padding, so this does not affect comparison.
local LOADOUT_NAMES = {
    raid = "AGT Raid",
    mythicplus = "AGT M+",
}

local HEADER_BITS = 152

local B64_DECODE = {}
do
    local chars = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/"
    for i = 1, #chars do
        B64_DECODE[chars:sub(i, i)] = i - 1
    end
end

-- Extract body bits (after header) from a talent export string.
-- Returns a table of 0/1 bit values for exact comparison.
local function ExtractBodyBits(exportString)
    if not exportString or exportString == "" then
        return nil
    end

    local bits = {}
    local totalBits = 0
    for i = 1, #exportString do
        local val = B64_DECODE[exportString:sub(i, i)]
        if val then
            for b = 0, 5 do
                totalBits = totalBits + 1
                if totalBits > HEADER_BITS then
                    bits[#bits + 1] = bit.band(bit.rshift(val, b), 1)
                end
            end
        end
    end

    return bits
end

-- Compare body bits of two in-game exports.
-- Both configs share the same tree so body lengths are equal.
local function BodyBitsMatch(exportA, exportB)
    if not exportA or not exportB then
        return false
    end
    local bitsA = ExtractBodyBits(exportA)
    local bitsB = ExtractBodyBits(exportB)
    if not bitsA or not bitsB or #bitsA ~= #bitsB then
        return false
    end
    for i = 1, #bitsA do
        if bitsA[i] ~= bitsB[i] then
            return false
        end
    end
    return true
end

-- Use Blizzard's native GenerateImportString for reliable config export.
-- C_Traits.GetNodeInfo returns "preview state" for non-active configs,
-- making our custom ExportConfigTalents unreliable for saved loadouts.
-- GenerateImportString uses Blizzard's internal data and works correctly
-- for any configID (active or saved).
local function GenerateExport(configID)
    local exportStr = C_Traits.GenerateImportString(configID)
    if exportStr and exportStr ~= "" then
        return exportStr
    end
    return nil
end

function addon:HasMatchingBuild(talentCode)
    if not talentCode or talentCode == "" then
        return false
    end

    local activeConfigID = C_ClassTalents.GetActiveConfigID()
    if not activeConfigID then
        return false
    end

    local currentExport = GenerateExport(activeConfigID)
    if not currentExport then
        if self:IsDebugMode() then
            self:LogWarn("HasMatchingBuild: GenerateImportString failed for active config " .. tostring(activeConfigID))
        end
        return false
    end

    -- Primary strategy: compare current export against a stored "applied
    -- export" that was captured (via GenerateImportString) at the moment
    -- this talentCode was applied.  Both exports use the same tree version,
    -- making the comparison immune to tree changes (inserted nodes, etc.).
    -- If the user manually changes talents, the current export will differ
    -- from the stored one and they'll be re-prompted.
    local specID = PlayerUtil.GetCurrentSpecID()
    if specID then
        for _, ct in ipairs({"raid", "mythicplus"}) do
            local storedCode, storedExport = self:GetAppliedExport(specID, ct)
            if storedCode == talentCode and storedExport then
                local match = (currentExport == storedExport)
                if self:IsDebugMode() then
                    if match then
                        self:LogInfo("HasMatchingBuild: active export matches stored '" ..
                            (LOADOUT_NAMES[ct] or ct) .. "' export")
                    else
                        self:LogInfo("HasMatchingBuild: active export differs from stored '" ..
                            (LOADOUT_NAMES[ct] or ct) .. "' export (talents changed)")
                    end
                end
                return match
            end
        end
    end

    -- Fallback: tolerant body-bit comparison for when no stored export
    -- exists (first time, or pipeline data changed).  Compares shared
    -- body-bit prefix and allows trailing zero bits.  May fail when tree
    -- nodes were inserted in the middle (shifting bits), but the stored
    -- export strategy above prevents re-prompting loops after applying.
    local currentBits = ExtractBodyBits(currentExport)
    local targetBits = ExtractBodyBits(talentCode)

    if not currentBits or not targetBits then
        return false
    end

    local minLen = math.min(#currentBits, #targetBits)
    for i = 1, minLen do
        if currentBits[i] ~= targetBits[i] then
            if self:IsDebugMode() then
                self:LogWarn("HasMatchingBuild: body mismatch at bit " .. i ..
                    " of " .. minLen .. " shared bits" ..
                    " (current: " .. #currentBits .. " bits," ..
                    " target: " .. #targetBits .. " bits)")
            end
            return false
        end
    end
    -- Verify trailing bits are zero (unselected extra nodes)
    for i = minLen + 1, #currentBits do
        if currentBits[i] ~= 0 then
            if self:IsDebugMode() then
                self:LogWarn("HasMatchingBuild: non-zero trailing bit at position " ..
                    i .. " in current export (extra tree node is selected)")
            end
            return false
        end
    end
    for i = minLen + 1, #targetBits do
        if targetBits[i] ~= 0 then
            if self:IsDebugMode() then
                self:LogWarn("HasMatchingBuild: non-zero trailing bit at position " ..
                    i .. " in target string")
            end
            return false
        end
    end

    if self:IsDebugMode() then
        self:LogInfo("HasMatchingBuild: active talents match target via body-bit comparison" ..
            " (shared: " .. minLen .. " bits," ..
            " current: " .. #currentBits .. " bits," ..
            " target: " .. #targetBits .. " bits)")
    end
    return true
end

function addon:LoadoutMatchesBuild(configID, talentCode)
    if not talentCode or talentCode == "" then
        return false, "Empty talent code"
    end

    -- Use Blizzard's GenerateImportString for saved loadout configs.
    -- Tolerant comparison: saved loadouts may have fewer body bits than
    -- the target if nodes were added to the tree after the loadout was
    -- created.  Allow trailing zero bits in either direction.
    local loadoutExport = GenerateExport(configID)
    if not loadoutExport then
        return false, "GenerateImportString returned empty for configID " .. tostring(configID)
    end

    local loadoutBits = ExtractBodyBits(loadoutExport)
    local targetBits = ExtractBodyBits(talentCode)

    if not loadoutBits or not targetBits then
        return false, "Could not extract bits"
    end

    local minLen = math.min(#loadoutBits, #targetBits)
    for i = 1, minLen do
        if loadoutBits[i] ~= targetBits[i] then
            return false, "Talents differ at bit " .. i .. " of " .. minLen .. " shared bits"
        end
    end
    for i = minLen + 1, #loadoutBits do
        if loadoutBits[i] ~= 0 then
            return false, "Non-zero trailing bit at position " .. i .. " in loadout export"
        end
    end
    for i = minLen + 1, #targetBits do
        if targetBits[i] ~= 0 then
            return false, "Non-zero trailing bit at position " .. i .. " in target string"
        end
    end

    return true
end

-- Deserialize importString into entries and call C_ClassTalents.ImportLoadout
-- to create a NEW loadout with the given name and talents in one step.
-- This is async: TRAIT_CONFIG_CREATED will fire when the new config is ready.
-- HandleImportCreation will store the resulting configID.
function addon:CreateLoadoutWithTalents(name, importString)
    if pendingImports[name] then
        if self:IsDebugMode() then
            self:LogInfo("CreateLoadoutWithTalents: import for '" .. name .. "' already pending, skipping")
        end
        return true
    end

    local importResult, err = self:ImportTalentString(importString)
    if not importResult then
        return false, err
    end

    local importEntries = {}
    for _, entry in ipairs(importResult.entries) do
        importEntries[#importEntries + 1] = {
            nodeID = entry.nodeID,
            ranksPurchased = entry.ranksPurchased,
            ranksGranted = entry.ranksGranted or 0,
            selectionEntryID = entry.selectionEntryID,
        }
    end

    -- ImportLoadout uses the configID as a template for tree metadata.
    -- The active config works for this purpose.
    local activeConfigID = C_ClassTalents.GetActiveConfigID()
    if not activeConfigID then
        return false, "No active config"
    end

    pendingImports[name] = importString

    local success, importError = C_ClassTalents.ImportLoadout(activeConfigID, importEntries, name, importString)
    if not success then
        pendingImports[name] = nil
        return false, "ImportLoadout failed: " .. (importError or "unknown")
    end

    if self:IsDebugMode() then
        self:LogInfo("CreateLoadoutWithTalents: import requested for '" .. name .. "', waiting for TRAIT_CONFIG_CREATED")
    end

    return true
end

-- Update an existing loadout's talents via ImportLoadout (encounter loadouts only).
-- NOTE: ImportLoadout creates a NEW config; HandleImportCreation will store
-- the correct configID when TRAIT_CONFIG_CREATED fires.
function addon:UpdateLoadoutTalents(targetConfigID, importString)
    local importResult, err = self:ImportTalentString(importString)
    if not importResult then
        return false, err
    end

    local configInfo = C_Traits.GetConfigInfo(targetConfigID)
    if not configInfo then
        return false, "Invalid target config"
    end

    local importEntries = {}
    for _, entry in ipairs(importResult.entries) do
        importEntries[#importEntries + 1] = {
            nodeID = entry.nodeID,
            ranksPurchased = entry.ranksPurchased,
            ranksGranted = entry.ranksGranted or 0,
            selectionEntryID = entry.selectionEntryID,
        }
    end

    pendingImports[configInfo.name] = importString

    local success, importError = C_ClassTalents.ImportLoadout(targetConfigID, importEntries, configInfo.name, importString)
    if not success then
        pendingImports[configInfo.name] = nil
        return false, "ImportLoadout failed: " .. (importError or "unknown")
    end

    return true
end

local ENCOUNTER_LOADOUT_NAMES = {
    raid = "AGT Current Raid",
    mythicplus = "AGT Current M+",
}

local ENCOUNTER_LOADOUT_KEYS = {
    raid = "currentRaid",
    mythicplus = "currentMythicplus",
}

-- Called from Core.lua when TRAIT_CONFIG_CREATED fires.
-- Returns true if this creation was from our ImportLoadout call
-- (so Core.lua knows NOT to re-run EnsureLoadouts for it).
function addon:HandleImportCreation(configInfo)
    if not configInfo or not configInfo.name then
        return false
    end

    local talentCode = pendingImports[configInfo.name]
    if not talentCode then
        return false
    end

    pendingImports[configInfo.name] = nil

    -- Store the NEW configID + the talentCode it was imported with.
    -- On subsequent EnsureLoadouts runs (including after /reload), we skip
    -- the bit-level comparison if the stored talentCode still matches the
    -- target, because ImportLoadout may normalize some bits.
    local specID = PlayerUtil.GetCurrentSpecID()
    if specID then
        for contentType, loadoutName in pairs(LOADOUT_NAMES) do
            if loadoutName == configInfo.name then
                self:SetLoadoutConfigID(specID, contentType, configInfo.ID, talentCode)
                if self:IsDebugMode() then
                    self:LogInfo("HandleImportCreation: stored '" .. configInfo.name .. "' (configID: " .. tostring(configInfo.ID) .. ") for " .. contentType)
                end
                return true
            end
        end
        for contentType, loadoutName in pairs(ENCOUNTER_LOADOUT_NAMES) do
            if loadoutName == configInfo.name then
                local loadoutKey = ENCOUNTER_LOADOUT_KEYS[contentType]
                if loadoutKey then
                    self:SetLoadoutConfigID(specID, loadoutKey, configInfo.ID, talentCode)
                    if self:IsDebugMode() then
                        self:LogInfo("HandleImportCreation: stored '" .. configInfo.name .. "' (configID: " .. tostring(configInfo.ID) .. ") for " .. loadoutKey)
                    end
                end
                return true
            end
        end
    end

    return true
end

function addon:EnsureLoadouts(specID)
    local specData = addon.TalentData and addon.TalentData[specID]
    if not specData or not specData.general then
        if self:IsDebugMode() then
            self:LogInfo("EnsureLoadouts: no talent data for specID " .. tostring(specID))
        end
        return
    end

    if self:IsDebugMode() then
        self:LogInfo("EnsureLoadouts: checking loadouts for specID " .. tostring(specID))
    end

    for contentType, loadoutName in pairs(LOADOUT_NAMES) do
        local buildData = specData.general[contentType]
        if not buildData or not buildData.talentCode or buildData.talentCode == "" then
            if self:IsDebugMode() then
                self:LogInfo("EnsureLoadouts: no talent data for " .. contentType .. ", skipping")
            end
        elseif pendingImports[loadoutName] then
            if self:IsDebugMode() then
                self:LogInfo("EnsureLoadouts: '" .. loadoutName .. "' import already pending, skipping")
            end
        else
            local configID = self:FindLoadout(loadoutName)
            if configID then
                if self:IsDebugMode() then
                    self:LogInfo("EnsureLoadouts: found '" .. loadoutName .. "' (configID: " .. tostring(configID) .. ")")
                end

                -- If we previously imported this configID with the same talentCode,
                -- trust it — ImportLoadout may normalize some bits so a bit-level
                -- re-comparison would see a false mismatch.
                local storedConfigID = self:GetLoadoutConfigID(specID, contentType)
                local storedCode = self:GetLoadoutTalentCode(specID, contentType)
                if storedConfigID == configID and storedCode == buildData.talentCode then
                    if self:IsDebugMode() then
                        self:LogInfo("EnsureLoadouts: '" .. loadoutName .. "' already up to date (stored)")
                    end
                else
                    local matches, reason = self:LoadoutMatchesBuild(configID, buildData.talentCode)
                    if matches then
                        if self:IsDebugMode() then
                            self:LogInfo("EnsureLoadouts: '" .. loadoutName .. "' already up to date")
                        end
                        self:SetLoadoutConfigID(specID, contentType, configID, buildData.talentCode)
                    else
                        if self:IsDebugMode() then
                            self:LogInfo("EnsureLoadouts: '" .. loadoutName .. "' needs update (" .. (reason or "mismatch") .. "), creating new version...")
                        end
                        local ok, err = self:CreateLoadoutWithTalents(loadoutName, buildData.talentCode)
                        if not ok then
                            self:LogError("EnsureLoadouts: failed to create '" .. loadoutName .. "': " .. (err or "unknown"))
                        end
                    end
                end
            else
                if self:IsDebugMode() then
                    self:LogInfo("EnsureLoadouts: '" .. loadoutName .. "' not found, creating...")
                end
                local ok, err = self:CreateLoadoutWithTalents(loadoutName, buildData.talentCode)
                if not ok then
                    self:LogError("EnsureLoadouts: failed to create '" .. loadoutName .. "': " .. (err or "unknown"))
                end
            end
        end
    end
end

function addon:EnsureEncounterLoadout(specID, contentType, importString)
    local loadoutName = ENCOUNTER_LOADOUT_NAMES[contentType]
    local loadoutKey = ENCOUNTER_LOADOUT_KEYS[contentType]
    if not loadoutName or not loadoutKey then
        return nil, "Unknown content type: " .. tostring(contentType)
    end

    local configID = self:FindOrCreateLoadout(loadoutName)
    if not configID then
        return nil, "Could not create " .. loadoutName .. " loadout (slots may be full)"
    end

    local ok, err = self:UpdateLoadoutTalents(configID, importString)
    if not ok then
        return nil, "Failed to update " .. loadoutName .. " loadout: " .. (err or "unknown error")
    end

    self:SetLoadoutConfigID(specID, loadoutKey, configID)
    return configID
end

function addon:SwitchToLoadout(configID)
    if InCombatLockdown() then
        return false, "Cannot change talents in combat"
    end

    if not C_ClassTalents.CanChangeTalents() then
        return false, "Cannot change talents right now"
    end

    -- Validate the config still exists
    local configInfo = C_Traits.GetConfigInfo(configID)
    if not configInfo then
        return false, "Config ID " .. tostring(configID) .. " no longer exists"
    end

    -- Skip if already on this loadout
    local activeConfigID = C_ClassTalents.GetActiveConfigID()
    if activeConfigID == configID then
        return true
    end

    local loaded = C_ClassTalents.LoadConfig(configID, true)
    if not loaded then
        return false, "LoadConfig failed for configID " .. tostring(configID)
    end

    return true
end

function addon:ApplyTalentStringDirect(importString, contentType)
    if state ~= STATE_IDLE then
        return false, "LoadoutManager is busy (state: " .. state .. ")"
    end

    if InCombatLockdown() then
        return false, "Cannot change talents in combat"
    end

    local importResult, err = self:ImportTalentString(importString)
    if not importResult then
        return false, err
    end

    if not C_ClassTalents.CanChangeTalents() then
        return false, "Cannot change talents right now"
    end

    local configID = importResult.configID
    local treeID = importResult.treeID
    local entries = importResult.entries

    SetState(STATE_APPLYING)
    pendingContentType = contentType

    C_Traits.ResetTree(configID, treeID)

    for _, entry in ipairs(entries) do
        if entry.ranksPurchased > 0 then
            local nodeInfo = C_Traits.GetNodeInfo(configID, entry.nodeID)
            if nodeInfo and #nodeInfo.entryIDs > 1 and entry.selectionEntryID then
                C_Traits.SetSelection(configID, entry.nodeID, entry.selectionEntryID)
            end
            for rank = 1, entry.ranksPurchased do
                C_Traits.PurchaseRank(configID, entry.nodeID)
            end
        end
    end

    local savedConfigID = C_ClassTalents.GetActiveConfigID()
    local committed = C_ClassTalents.CommitConfig(savedConfigID)
    if not committed then
        SetState(STATE_FAILED)
        return false, "CommitConfig returned false"
    end

    commitTimer = C_Timer.NewTimer(COMMIT_TIMEOUT, function()
        commitTimer = nil
        if state == STATE_APPLYING then
            local ct = pendingContentType
            SetState(STATE_IDLE)
            if addon.OnTalentApplyFailed then
                addon:OnTalentApplyFailed(ct, "Commit timed out")
            end
        end
    end)

    return true
end

function addon:ApplyTalentString(importString, contentType)
    local specID = PlayerUtil.GetCurrentSpecID()
    if specID then
        local configID = self:GetLoadoutConfigID(specID, contentType)
        if configID then
            local ok, err = self:SwitchToLoadout(configID)
            if ok then
                if self.OnTalentApplySuccess then
                    self:OnTalentApplySuccess(contentType)
                end
                return true
            end
            -- Loadout switch failed (config deleted, etc.) — fall back to direct
        end
    end

    return self:ApplyTalentStringDirect(importString, contentType)
end

local eventFrame = CreateFrame("Frame")
eventFrame:RegisterEvent("TRAIT_CONFIG_UPDATED")
eventFrame:RegisterEvent("TRAIT_CONFIG_CREATED")
eventFrame:RegisterEvent("TRAIT_CONFIG_DELETED")
eventFrame:RegisterEvent("CONFIG_COMMIT_FAILED")

eventFrame:SetScript("OnEvent", function(self, event, ...)
    if event == "TRAIT_CONFIG_UPDATED" then
        local configID = ...
        if addon:IsDebugMode() then
            local info = configID and C_Traits.GetConfigInfo(configID)
            local name = info and info.name or "?"
            addon:LogInfo("Event: TRAIT_CONFIG_UPDATED (configID: " .. tostring(configID) .. ", name: '" .. name .. "', state: " .. state .. ")")
        end
        if state == STATE_APPLYING then
            CancelCommitTimer()
            local ct = pendingContentType
            SetState(STATE_IDLE)
            if addon.OnTalentApplySuccess then
                addon:OnTalentApplySuccess(ct)
            end
        end
    elseif event == "TRAIT_CONFIG_CREATED" then
        local configInfo = ...
        if addon:IsDebugMode() then
            local id = configInfo and configInfo.ID or "?"
            local name = configInfo and configInfo.name or "?"
            addon:LogInfo("Event: TRAIT_CONFIG_CREATED (configID: " .. tostring(id) .. ", name: '" .. name .. "')")
        end
    elseif event == "TRAIT_CONFIG_DELETED" then
        local configID = ...
        if addon:IsDebugMode() then
            addon:LogInfo("Event: TRAIT_CONFIG_DELETED (configID: " .. tostring(configID) .. ")")
        end
    elseif event == "CONFIG_COMMIT_FAILED" then
        local configID = ...
        if addon:IsDebugMode() then
            addon:LogInfo("Event: CONFIG_COMMIT_FAILED (configID: " .. tostring(configID) .. ", state: " .. state .. ")")
        end
        if state == STATE_APPLYING then
            CancelCommitTimer()
            local ct = pendingContentType
            SetState(STATE_IDLE)
            if addon.OnTalentApplyFailed then
                addon:OnTalentApplyFailed(ct, "Config commit failed")
            end
        end
    end
end)
