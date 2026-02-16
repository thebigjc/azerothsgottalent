local ADDON_NAME, addon = ...

local PRINT_PREFIX = "|cff00ccff[ATT]|r "
local talentsReady = false

local function DebugPrint(...)
    if addon:IsDebugMode() then
        print(PRINT_PREFIX .. string.format(...))
    end
end

local function GetSpecLabel(specID)
    local _, specName, _, _, _, className = GetSpecializationInfoByID(specID)
    return (specName or "Unknown") .. " " .. (className or "Unknown")
end

local function LookupGeneralBuild(specID, contentType)
    local specData = addon.TalentData[specID]
    if not specData or not specData.general then
        return nil
    end
    return specData.general[contentType]
end

local function LookupEncounterBuild(specID, encounterID)
    local specData = addon.TalentData[specID]
    if not specData or not specData.encounters then
        return nil
    end
    return specData.encounters[encounterID]
end

local function OnContentDetected(contentType, specID)
    if not addon:IsEnabled() then
        DebugPrint("Addon disabled, ignoring %s detection", contentType)
        return
    end

    if not talentsReady then
        DebugPrint("Talent system not ready yet")
        return
    end

    if addon:IsSuppressed(specID, contentType) then
        DebugPrint("Suppressed for %s / %s", GetSpecLabel(specID), contentType)
        return
    end

    local buildData = LookupGeneralBuild(specID, contentType)
    if not buildData or not buildData.talentCode or buildData.talentCode == "" then
        DebugPrint("No talent data for specID %d / %s", specID, contentType)
        return
    end

    local talentCode = buildData.talentCode

    if addon:HasMatchingBuild(talentCode) then
        DebugPrint("Already using the recommended %s build", contentType)
        return
    end

    DebugPrint("Recommending %s build for %s (sample: %s, popularity: %s%%)",
        contentType,
        GetSpecLabel(specID),
        tostring(buildData.sampleSize or "?"),
        tostring(buildData.popularity or "?"))

    if addon:IsAutoApply() then
        if InCombatLockdown() then
            DebugPrint("In combat, queueing auto-apply")
            addon:QueueCombatSwitch(talentCode, contentType)
        else
            DebugPrint("Auto-applying %s build", contentType)
            local ok, err = addon:ApplyTalentString(talentCode, contentType)
            if not ok then
                print(PRINT_PREFIX .. "Failed to apply build: " .. (err or "unknown error"))
            end
        end
    else
        addon:ShowTalentPrompt(contentType, specID, talentCode)
    end
end

function addon:OnTalentApplySuccess(contentType)
    local specID = GetSpecializationInfo(GetSpecialization() or 0)
    if specID and contentType then
        local buildData = LookupGeneralBuild(specID, contentType)
        if buildData then
            self:SetLastApplied(specID, contentType, buildData.talentCode)
        end
    end
    print(PRINT_PREFIX .. "Talent build applied successfully.")
    DebugPrint("State returned to IDLE after successful apply")
end

function addon:OnTalentApplyFailed(contentType, reason)
    print(PRINT_PREFIX .. "Failed to apply talents: " .. (reason or "unknown"))
    DebugPrint("State returned to IDLE after failed apply")
end

local coreFrame = CreateFrame("Frame")
coreFrame:RegisterEvent("ADDON_LOADED")
coreFrame:RegisterEvent("TRAIT_CONFIG_LIST_UPDATED")

coreFrame:SetScript("OnEvent", function(self, event, ...)
    if event == "ADDON_LOADED" then
        local loadedAddon = ...
        if loadedAddon == ADDON_NAME then
            addon:InitDB()
            addon:InitSettings()
            addon:SetContentDetectorCallback(OnContentDetected)
            DebugPrint("Addon loaded, waiting for talent system")
            self:UnregisterEvent("ADDON_LOADED")
        end
    elseif event == "TRAIT_CONFIG_LIST_UPDATED" then
        if not talentsReady then
            talentsReady = true
            DebugPrint("Talent system ready")
        end
    end
end)
