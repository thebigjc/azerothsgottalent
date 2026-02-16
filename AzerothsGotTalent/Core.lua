local ADDON_NAME, addon = ...

local PRINT_PREFIX = "|cff00ccff[AGT]|r "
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

local function HandleGeneralBuild(specID, contentType)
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
            -- Try loadout-based switching first (loadout was populated by EnsureLoadouts)
            local configID = addon:GetLoadoutConfigID(specID, contentType)
            if configID then
                local ok, err = addon:SwitchToLoadout(configID)
                if ok then
                    addon:OnTalentApplySuccess(contentType)
                    return
                end
                DebugPrint("Loadout switch failed (%s), falling back to direct apply", err or "unknown")
            end
            -- Fall back to direct talent application
            local ok, err = addon:ApplyTalentStringDirect(talentCode, contentType)
            if not ok then
                print(PRINT_PREFIX .. "Failed to apply build: " .. (err or "unknown error"))
            end
        end
    else
        addon:ShowTalentPrompt(contentType, specID, talentCode)
    end
end

local function HandleEncounterBuild(specID, encounterID)
    local encounterBuild = LookupEncounterBuild(specID, encounterID)
    if not encounterBuild then
        -- Fall back to general build for this encounter's content type
        local info = addon.EncounterInfo and addon.EncounterInfo[encounterID]
        local fallbackType = info and info.type or "raid"
        DebugPrint("No encounter build for specID %d / encounter %s, falling back to %s",
            specID, tostring(encounterID), fallbackType)
        HandleGeneralBuild(specID, fallbackType)
        return
    end

    local suppressKey = "encounter:" .. tostring(encounterID)
    if addon:IsSuppressed(specID, suppressKey) then
        DebugPrint("Suppressed for %s / encounter %s", GetSpecLabel(specID), tostring(encounterID))
        return
    end

    local talentCode = encounterBuild.talentCode
    if not talentCode or talentCode == "" then
        DebugPrint("No talent code for specID %d / encounter %s", specID, tostring(encounterID))
        return
    end

    if addon:HasMatchingBuild(talentCode) then
        DebugPrint("Already using the recommended encounter build for %s", tostring(encounterID))
        return
    end

    local info = addon.EncounterInfo and addon.EncounterInfo[encounterID]
    local encounterName = info and info.name
    local contentType = info and info.type or "raid"

    DebugPrint("Recommending encounter build for %s / %s (sample: %s, popularity: %s%%)",
        GetSpecLabel(specID),
        encounterName or tostring(encounterID),
        tostring(encounterBuild.sampleSize or "?"),
        tostring(encounterBuild.popularity or "?"))

    if addon:IsAutoApply() then
        if InCombatLockdown() then
            DebugPrint("In combat, queueing auto-apply")
            addon:QueueCombatSwitch(talentCode, contentType)
        else
            DebugPrint("Auto-applying encounter build for %s", encounterName or tostring(encounterID))
            -- Try loadout-based switching: create/update the encounter-specific loadout
            local configID, loadoutErr = addon:EnsureEncounterLoadout(specID, contentType, talentCode)
            if configID then
                local ok, err = addon:SwitchToLoadout(configID)
                if ok then
                    addon:OnTalentApplySuccess(contentType)
                    return
                end
                DebugPrint("Loadout switch failed (%s), falling back to direct apply", err or "unknown")
            else
                DebugPrint("Encounter loadout failed (%s), falling back to direct apply", loadoutErr or "unknown")
            end
            -- Fall back to direct talent application
            local ok, err = addon:ApplyTalentStringDirect(talentCode, contentType)
            if not ok then
                print(PRINT_PREFIX .. "Failed to apply build: " .. (err or "unknown error"))
            end
        end
    else
        addon:ShowTalentPrompt(contentType, specID, talentCode, encounterName)
    end
end

local function HandleGeneralChoice(specID)
    if addon:IsSuppressed(specID, "general_choice") then
        DebugPrint("Suppressed for %s / general_choice", GetSpecLabel(specID))
        return
    end

    local raidBuild = LookupGeneralBuild(specID, "raid")
    local mplusBuild = LookupGeneralBuild(specID, "mythicplus")

    local raidCode = raidBuild and raidBuild.talentCode
    local mplusCode = mplusBuild and mplusBuild.talentCode

    if not raidCode and not mplusCode then
        DebugPrint("No general builds for specID %d", specID)
        return
    end

    -- If current talents match either general build, no prompt needed
    if raidCode and addon:HasMatchingBuild(raidCode) then
        DebugPrint("Already using the recommended raid build")
        return
    end
    if mplusCode and addon:HasMatchingBuild(mplusCode) then
        DebugPrint("Already using the recommended M+ build")
        return
    end

    DebugPrint("Talents don't match any recommended build for %s", GetSpecLabel(specID))
    addon:ShowGeneralChoicePrompt(specID, raidCode, mplusCode)
end

local function OnContentDetected(contentType, specID, encounterID)
    if not addon:IsEnabled() then
        DebugPrint("Addon disabled, ignoring %s detection", contentType)
        return
    end

    if not talentsReady then
        DebugPrint("Talent system not ready yet")
        return
    end

    if contentType == "general_choice" then
        HandleGeneralChoice(specID)
    elseif encounterID then
        HandleEncounterBuild(specID, encounterID)
    else
        HandleGeneralBuild(specID, contentType)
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
            -- Check talents on login after a short delay to ensure all data is loaded
            C_Timer.After(1, function()
                local specID = GetSpecializationInfo(GetSpecialization() or 0)
                if specID then
                    addon:EnsureLoadouts(specID)
                    OnContentDetected("general_choice", specID, nil)
                end
            end)
        end
    end
end)
