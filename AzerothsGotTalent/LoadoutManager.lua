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

function addon:FindOrCreateLoadout(name)
    local specID = PlayerUtil.GetCurrentSpecID()
    if not specID then
        return nil
    end

    local configIDs = C_ClassTalents.GetConfigIDsBySpecID(specID)
    if configIDs then
        for _, configID in ipairs(configIDs) do
            local configInfo = C_Traits.GetConfigInfo(configID)
            if configInfo and configInfo.name == name then
                return configID
            end
        end
    end

    local newConfigID = C_ClassTalents.RequestNewConfig(name)
    if not newConfigID then
        return nil
    end

    return newConfigID
end

function addon:GetCurrentTalentString()
    local configID = C_ClassTalents.GetActiveConfigID()
    if not configID then
        return nil
    end

    local configInfo = C_Traits.GetConfigInfo(configID)
    if not configInfo or not configInfo.treeIDs or #configInfo.treeIDs == 0 then
        return nil
    end
    local treeID = configInfo.treeIDs[1]

    local treeNodes = C_Traits.GetTreeNodes(treeID)
    local parts = {}
    for _, treeNodeID in ipairs(treeNodes) do
        local nodeInfo = C_Traits.GetNodeInfo(configID, treeNodeID)
        if nodeInfo and nodeInfo.ID and nodeInfo.ID ~= 0 then
            local activeRank = nodeInfo.activeRank or 0
            local activeEntryID = nodeInfo.activeEntry and nodeInfo.activeEntry.entryID or 0
            parts[#parts + 1] = treeNodeID .. ":" .. activeRank .. ":" .. activeEntryID
        end
    end

    return table.concat(parts, ";")
end

function addon:HasMatchingBuild(talentCode)
    if not talentCode or talentCode == "" then
        return false
    end

    local importResult, err = self:ImportTalentString(talentCode)
    if not importResult then
        return false
    end

    local configID = importResult.configID
    local entries = importResult.entries

    for _, entry in ipairs(entries) do
        if entry.ranksPurchased > 0 then
            local nodeInfo = C_Traits.GetNodeInfo(configID, entry.nodeID)
            if not nodeInfo or nodeInfo.ID == 0 then
                return false
            end

            local currentRank = nodeInfo.activeRank or 0
            if currentRank < entry.ranksPurchased then
                return false
            end

            if entry.selectionEntryID then
                local activeEntryID = nodeInfo.activeEntry and nodeInfo.activeEntry.entryID or 0
                if activeEntryID ~= entry.selectionEntryID then
                    return false
                end
            end
        end
    end

    return true
end

function addon:UpdateLoadoutTalents(configID, importString)
    local importResult, err = self:ImportTalentString(importString)
    if not importResult then
        return false, err
    end

    local configInfo = C_Traits.GetConfigInfo(configID)
    if not configInfo or not configInfo.treeIDs or #configInfo.treeIDs == 0 then
        return false, "Invalid config or no talent tree"
    end
    local treeID = configInfo.treeIDs[1]

    local entries = importResult.entries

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

    local saved = C_ClassTalents.SaveConfig(configID)
    if not saved then
        return false, "SaveConfig failed for configID " .. tostring(configID)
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
        return
    end

    for contentType, loadoutName in pairs(LOADOUT_NAMES) do
        local buildData = specData.general[contentType]
        if buildData and buildData.talentCode and buildData.talentCode ~= "" then
            local configID = self:FindOrCreateLoadout(loadoutName)
            if configID then
                local ok, err = self:UpdateLoadoutTalents(configID, buildData.talentCode)
                if ok then
                    self:SetLoadoutConfigID(specID, contentType, configID)
                else
                    print("|cff00ccff[AGT]|r Failed to update " .. loadoutName .. " loadout: " .. (err or "unknown error"))
                end
            else
                print("|cff00ccff[AGT]|r Could not create " .. loadoutName .. " loadout (slots may be full).")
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
