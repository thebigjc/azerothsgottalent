local _, addon = ...

local CONTENT_MYTHICPLUS = "mythicplus"
local CONTENT_RAID = "raid"
local DIFFICULTY_MYTHIC_KEYSTONE = 8

local lastPromptedKey = nil
local contentDetectorCallback = nil

local function GetPromptKey(specID, contentType, encounterID)
    if encounterID then
        return specID .. ":" .. contentType .. ":" .. encounterID
    end
    return specID .. ":" .. contentType
end

local function GetCurrentSpecID()
    return GetSpecializationInfo(GetSpecialization() or 0)
end

local function NotifyContentDetected(contentType, encounterID)
    local specID = GetCurrentSpecID()
    if not specID then
        return
    end

    local key = GetPromptKey(specID, contentType, encounterID)
    if key == lastPromptedKey then
        return
    end
    lastPromptedKey = key

    if contentDetectorCallback then
        contentDetectorCallback(contentType, specID, encounterID)
    end
end

local function EvaluateCurrentZone()
    local _, _, difficultyID, _, _, _, _, instanceID = GetInstanceInfo()
    local instanceType = select(2, GetInstanceInfo())

    if instanceType == "party" and difficultyID == DIFFICULTY_MYTHIC_KEYSTONE then
        NotifyContentDetected(CONTENT_MYTHICPLUS)
    elseif instanceType == "raid" then
        NotifyContentDetected(CONTENT_RAID)
    end
end

function addon:SetContentDetectorCallback(callback)
    contentDetectorCallback = callback
end

function addon:ResetContentDetectorState()
    lastPromptedKey = nil
end

local function ScanForBoss()
    for i = 1, 5 do
        local name = UnitName("boss" .. i)
        if name and addon.EncounterByName and addon.EncounterByName[name] then
            return addon.EncounterByName[name]
        end
    end
    return nil
end

local eventFrame = CreateFrame("Frame")
eventFrame:RegisterEvent("CHALLENGE_MODE_START")
eventFrame:RegisterEvent("ZONE_CHANGED_NEW_AREA")
eventFrame:RegisterEvent("PLAYER_ENTERING_WORLD")
eventFrame:RegisterEvent("ENCOUNTER_START")
eventFrame:RegisterEvent("ACTIVE_PLAYER_SPECIALIZATION_CHANGED")
eventFrame:RegisterEvent("READY_CHECK")

eventFrame:SetScript("OnEvent", function(self, event, ...)
    if event == "CHALLENGE_MODE_START" then
        local specID = GetCurrentSpecID()
        if specID then
            lastPromptedKey = nil
            NotifyContentDetected(CONTENT_MYTHICPLUS)
        end
    elseif event == "ZONE_CHANGED_NEW_AREA" or event == "PLAYER_ENTERING_WORLD" then
        EvaluateCurrentZone()
    elseif event == "ENCOUNTER_START" then
        local _, _, difficultyID = ...
        local instanceType = select(2, GetInstanceInfo())
        if instanceType == "raid" then
            NotifyContentDetected(CONTENT_RAID)
        end
    elseif event == "READY_CHECK" then
        local encounterID = ScanForBoss()
        if encounterID then
            NotifyContentDetected(CONTENT_RAID, encounterID)
        else
            NotifyContentDetected(CONTENT_RAID)
        end
    elseif event == "ACTIVE_PLAYER_SPECIALIZATION_CHANGED" then
        lastPromptedKey = nil
        EvaluateCurrentZone()
    end
end)
