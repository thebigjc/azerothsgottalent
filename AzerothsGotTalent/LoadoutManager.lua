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

-- Track async RequestNewConfig calls to prevent duplicate creation.
local pendingCreations = {}

function addon:FindOrCreateLoadout(name)
    local specID = PlayerUtil.GetCurrentSpecID()
    if not specID then
        return nil
    end

    local key = specID .. ":" .. name

    local configIDs = C_ClassTalents.GetConfigIDsBySpecID(specID)
    if configIDs then
        for _, configID in ipairs(configIDs) do
            local configInfo = C_Traits.GetConfigInfo(configID)
            if configInfo and configInfo.name == name then
                pendingCreations[key] = nil
                return configID
            end
        end
    end

    -- Already requested creation; wait for TRAIT_CONFIG_LIST_UPDATED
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
    if result then
        pendingCreations[key] = true
    end

    -- RequestNewConfig is async; the loadout won't be available until
    -- TRAIT_CONFIG_LIST_UPDATED fires, which will re-trigger EnsureLoadouts.
    return nil
end

-- Header is 152 bits (8 version + 16 specID + 128 treeHash).
-- 152 bits doesn't land on a 6-bit char boundary (152/6 = 25.33),
-- so the 26th char has 2 header bits + 4 body bits mixed together.
-- We must compare at the bit level, skipping exactly 152 bits.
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

function addon:HasMatchingBuild(talentCode)
    if not talentCode or talentCode == "" then
        return false
    end

    local currentExport, err = self:ExportCurrentTalents()
    if not currentExport then
        if self:IsDebugMode() then
            self:LogWarn("HasMatchingBuild: export failed — " .. (err or "unknown"))
        end
        return false
    end

    local currentBits = ExtractBodyBits(currentExport)
    local targetBits = ExtractBodyBits(talentCode)

    local match = false
    if currentBits and targetBits and #currentBits == #targetBits then
        match = true
        for i = 1, #currentBits do
            if currentBits[i] ~= targetBits[i] then
                match = false
                break
            end
        end
    end

    if not match and self:IsDebugMode() then
        self:LogWarn("HasMatchingBuild: export mismatch\n  current: " .. currentExport .. "\n  target:  " .. talentCode)
    end
    return match
end

function addon:LoadoutMatchesBuild(configID, talentCode)
    if not talentCode or talentCode == "" then
        return false, "Empty talent code"
    end

    local loadoutExport, err = self:ExportConfigTalents(configID)
    if not loadoutExport then
        return false, "Export failed: " .. (err or "unknown")
    end

    local loadoutBits = ExtractBodyBits(loadoutExport)
    local targetBits = ExtractBodyBits(talentCode)

    if not loadoutBits or not targetBits then
        return false, "Could not extract bits"
    end

    if #loadoutBits ~= #targetBits then
        return false, "Bit length mismatch (" .. #loadoutBits .. " vs " .. #targetBits .. ")"
    end

    for i = 1, #loadoutBits do
        if loadoutBits[i] ~= targetBits[i] then
            return false, "Talents differ at bit " .. i
        end
    end

    return true
end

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

    local success, importError = C_ClassTalents.ImportLoadout(targetConfigID, importEntries, configInfo.name, importString)
    if not success then
        return false, "ImportLoadout failed: " .. (importError or "unknown")
    end

    return true
end

local LOADOUT_NAMES = {
    raid = "AGT Raid",
    mythicplus = "AGT M+",
}

local ENCOUNTER_LOADOUT_NAMES = {
    raid = "AGT Current Raid",
    mythicplus = "AGT Current M+",
}

local ENCOUNTER_LOADOUT_KEYS = {
    raid = "currentRaid",
    mythicplus = "currentMythicplus",
}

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
        else
            local configID = self:FindOrCreateLoadout(loadoutName)
            if not configID then
                if self:IsDebugMode() then
                    self:LogInfo("EnsureLoadouts: '" .. loadoutName .. "' creation pending, will retry on TRAIT_CONFIG_LIST_UPDATED")
                end
            else
                if self:IsDebugMode() then
                    self:LogInfo("EnsureLoadouts: found '" .. loadoutName .. "' (configID: " .. tostring(configID) .. ")")
                end

                local matches, reason = self:LoadoutMatchesBuild(configID, buildData.talentCode)
                if matches then
                    if self:IsDebugMode() then
                        self:LogInfo("EnsureLoadouts: '" .. loadoutName .. "' already up to date")
                    end
                    self:SetLoadoutConfigID(specID, contentType, configID)
                else
                    if self:IsDebugMode() then
                        self:LogInfo("EnsureLoadouts: '" .. loadoutName .. "' needs update (" .. (reason or "mismatch") .. "), importing...")
                    end
                    local ok, err = self:UpdateLoadoutTalents(configID, buildData.talentCode)
                    if ok then
                        if self:IsDebugMode() then
                            self:LogInfo("EnsureLoadouts: '" .. loadoutName .. "' updated successfully")
                        end
                        self:SetLoadoutConfigID(specID, contentType, configID)
                    else
                        self:LogError("EnsureLoadouts: failed to update '" .. loadoutName .. "': " .. (err or "unknown"))
                    end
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
eventFrame:RegisterEvent("CONFIG_COMMIT_FAILED")

eventFrame:SetScript("OnEvent", function(self, event, ...)
    if event == "TRAIT_CONFIG_UPDATED" then
        if state == STATE_APPLYING then
            CancelCommitTimer()
            local ct = pendingContentType
            SetState(STATE_IDLE)
            if addon.OnTalentApplySuccess then
                addon:OnTalentApplySuccess(ct)
            end
        end
    elseif event == "CONFIG_COMMIT_FAILED" then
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
