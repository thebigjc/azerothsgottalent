local _, addon = ...

local AUTO_DISMISS_TIMEOUT = 30
local POPUP_NAME = "AGT_SWITCH_TALENTS"
local GENERAL_CHOICE_POPUP = "AGT_GENERAL_CHOICE"

local pendingSwitch = nil
local pendingGeneralChoice = nil

local function ApplyBuildSafe(talentCode, contentType)
    if InCombatLockdown() then
        addon:QueueCombatSwitch(talentCode, contentType)
    else
        addon:ApplyTalentString(talentCode, contentType)
    end
end

local function GetContentLabel(contentType)
    if contentType == "mythicplus" then
        return "Mythic+"
    elseif contentType == "raid" then
        return "Raid"
    end
    return contentType
end

StaticPopupDialogs[POPUP_NAME] = {
    text = "Switch to %s talents for %s?",
    button1 = "Switch",
    button2 = "Cancel",
    button3 = "Don't Ask Again",
    OnAccept = function()
        if pendingSwitch then
            local ps = pendingSwitch
            pendingSwitch = nil
            ApplyBuildSafe(ps.talentCode, ps.contentType)
        end
    end,
    OnCancel = function()
        pendingSwitch = nil
    end,
    OnAlt = function()
        if pendingSwitch and addon.SuppressPrompt then
            addon:SuppressPrompt(pendingSwitch.specID, pendingSwitch.contentType)
        end
        pendingSwitch = nil
    end,
    timeout = AUTO_DISMISS_TIMEOUT,
    OnTimeout = function()
        pendingSwitch = nil
    end,
    whileDead = false,
    hideOnEscape = true,
    preferredIndex = 3,
}

local function DismissGeneralChoice()
    if not pendingGeneralChoice then
        return
    end
    local pg = pendingGeneralChoice
    -- Mark current targets as handled so the prompt does not reappear.
    -- Store the current export so HasMatchingBuild can detect if the user
    -- later changes their talents (and re-prompt accordingly).
    local activeConfigID = C_ClassTalents.GetActiveConfigID()
    local export = activeConfigID and C_Traits.GenerateImportString(activeConfigID)
    if export == "" then export = nil end
    if pg.raidCode then
        addon:SetLastApplied(pg.specID, "raid", pg.raidCode)
        if export then
            addon:SetAppliedExport(pg.specID, "raid", pg.raidCode, export)
        end
    end
    if pg.mplusCode then
        addon:SetLastApplied(pg.specID, "mythicplus", pg.mplusCode)
        if export then
            addon:SetAppliedExport(pg.specID, "mythicplus", pg.mplusCode, export)
        end
    end
    pendingGeneralChoice = nil
end

StaticPopupDialogs[GENERAL_CHOICE_POPUP] = {
    text = "Your %s talents don't match a recommended build.\nChoose a build:",
    button1 = "Raid Build",
    button2 = "Keep Current",
    button3 = "M+ Build",
    OnAccept = function()
        if pendingGeneralChoice then
            local pg = pendingGeneralChoice
            pendingGeneralChoice = nil
            ApplyBuildSafe(pg.raidCode, "raid")
        end
    end,
    OnCancel = function()
        DismissGeneralChoice()
    end,
    OnAlt = function()
        if pendingGeneralChoice then
            local pg = pendingGeneralChoice
            pendingGeneralChoice = nil
            ApplyBuildSafe(pg.mplusCode, "mythicplus")
        end
    end,
    timeout = AUTO_DISMISS_TIMEOUT,
    OnTimeout = function()
        DismissGeneralChoice()
    end,
    whileDead = false,
    hideOnEscape = true,
    preferredIndex = 3,
}

function addon:ShowTalentPrompt(contentType, specID, talentCode, encounterName)
    if StaticPopup_Visible(POPUP_NAME) then
        StaticPopup_Hide(POPUP_NAME)
    end

    local _, specName, _, _, _, _, className = GetSpecializationInfoByID(specID)
    local contentLabel = encounterName or GetContentLabel(contentType)
    local specLabel = (specName or "Unknown") .. " " .. (className or "Unknown")

    pendingSwitch = {
        contentType = contentType,
        specID = specID,
        talentCode = talentCode,
    }

    StaticPopup_Show(POPUP_NAME, contentLabel, specLabel)
end

function addon:ShowGeneralChoicePrompt(specID, raidCode, mplusCode)
    if StaticPopup_Visible(GENERAL_CHOICE_POPUP) then
        StaticPopup_Hide(GENERAL_CHOICE_POPUP)
    end

    local _, specName, _, _, _, _, className = GetSpecializationInfoByID(specID)
    local label = (specName or "Unknown") .. " " .. (className or "Unknown")

    pendingGeneralChoice = {
        specID = specID,
        raidCode = raidCode,
        mplusCode = mplusCode,
    }

    StaticPopup_Show(GENERAL_CHOICE_POPUP, label)
end

function addon:HideTalentPrompt()
    if StaticPopup_Visible(POPUP_NAME) then
        StaticPopup_Hide(POPUP_NAME)
    end
    pendingSwitch = nil
end

local combatQueue = nil

function addon:QueueCombatSwitch(talentCode, contentType)
    combatQueue = {
        talentCode = talentCode,
        contentType = contentType,
    }
end

local combatFrame = CreateFrame("Frame")
combatFrame:RegisterEvent("PLAYER_REGEN_ENABLED")
combatFrame:SetScript("OnEvent", function()
    if combatQueue then
        local cq = combatQueue
        combatQueue = nil
        addon:ApplyTalentString(cq.talentCode, cq.contentType)
    end
end)
