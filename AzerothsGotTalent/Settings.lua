local _, addon = ...

local ADDON_NAME = "Azeroth's Got Talent"

local LOG_MAX_ENTRIES = 100

local DB_DEFAULTS = {
    enabled = true,
    autoApply = false,
    suppressions = {},
    debugMode = false,
    errorLog = {},
}

local CHAR_DB_DEFAULTS = {
    lastApplied = {},
    attLoadouts = {},
    appliedExports = {},
}

function addon:InitDB()
    if not AzerothsGotTalentDB then
        AzerothsGotTalentDB = {}
    end
    for k, v in pairs(DB_DEFAULTS) do
        if AzerothsGotTalentDB[k] == nil then
            if type(v) == "table" then
                AzerothsGotTalentDB[k] = {}
            else
                AzerothsGotTalentDB[k] = v
            end
        end
    end
    self.db = AzerothsGotTalentDB

    if not AzerothsGotTalentCharDB then
        AzerothsGotTalentCharDB = {}
    end
    for k, v in pairs(CHAR_DB_DEFAULTS) do
        if AzerothsGotTalentCharDB[k] == nil then
            if type(v) == "table" then
                AzerothsGotTalentCharDB[k] = {}
            else
                AzerothsGotTalentCharDB[k] = v
            end
        end
    end
    self.charDB = AzerothsGotTalentCharDB
end

function addon:IsEnabled()
    return self.db and self.db.enabled
end

function addon:IsAutoApply()
    return self.db and self.db.autoApply
end

function addon:IsDebugMode()
    return self.db and self.db.debugMode
end

function addon:SuppressPrompt(specID, contentType)
    if not self.db then
        return
    end
    local key = tostring(specID) .. ":" .. contentType
    self.db.suppressions[key] = true
end

function addon:IsSuppressed(specID, contentType)
    if not self.db then
        return false
    end
    local key = tostring(specID) .. ":" .. contentType
    return self.db.suppressions[key] == true
end

function addon:ClearSuppressions()
    if self.db then
        self.db.suppressions = {}
    end
end

local function GetTimestamp()
    return date("%Y-%m-%d %H:%M:%S")
end

function addon:LogError(msg)
    local entry = GetTimestamp() .. " [ERROR] " .. msg
    print("|cff00ccff[AGT]|r |cffff4444" .. msg .. "|r")
    if self.db then
        local log = self.db.errorLog
        log[#log + 1] = entry
        while #log > LOG_MAX_ENTRIES do
            table.remove(log, 1)
        end
    end
end

function addon:LogWarn(msg)
    local entry = GetTimestamp() .. " [WARN] " .. msg
    print("|cff00ccff[AGT]|r |cffffcc00" .. msg .. "|r")
    if self.db then
        local log = self.db.errorLog
        log[#log + 1] = entry
        while #log > LOG_MAX_ENTRIES do
            table.remove(log, 1)
        end
    end
end

function addon:LogInfo(msg)
    local entry = GetTimestamp() .. " [INFO] " .. msg
    print("|cff00ccff[AGT]|r " .. msg)
    if self.db then
        local log = self.db.errorLog
        log[#log + 1] = entry
        while #log > LOG_MAX_ENTRIES do
            table.remove(log, 1)
        end
    end
end

function addon:SetLastApplied(specID, contentType, talentCode)
    if not self.charDB then
        return
    end
    local key = tostring(specID) .. ":" .. contentType
    self.charDB.lastApplied[key] = talentCode
end

function addon:GetLastApplied(specID, contentType)
    if not self.charDB then
        return nil
    end
    local key = tostring(specID) .. ":" .. contentType
    return self.charDB.lastApplied[key]
end

function addon:GetLoadoutConfigID(specID, loadoutKey)
    if not self.charDB then
        return nil
    end
    local specLoadouts = self.charDB.attLoadouts[specID]
    if not specLoadouts then
        return nil
    end
    local data = specLoadouts[loadoutKey]
    if type(data) == "table" then
        return data.configID
    end
    return data -- backward compat with old number format
end

function addon:GetLoadoutTalentCode(specID, loadoutKey)
    if not self.charDB then
        return nil
    end
    local specLoadouts = self.charDB.attLoadouts[specID]
    if not specLoadouts then
        return nil
    end
    local data = specLoadouts[loadoutKey]
    if type(data) == "table" then
        return data.talentCode
    end
    return nil
end

function addon:SetLoadoutConfigID(specID, loadoutKey, configID, talentCode)
    if not self.charDB then
        return
    end
    if not self.charDB.attLoadouts[specID] then
        self.charDB.attLoadouts[specID] = {}
    end
    self.charDB.attLoadouts[specID][loadoutKey] = {
        configID = configID,
        talentCode = talentCode,
    }
end

-- Store the active config's GenerateImportString export at the moment a
-- build is applied (or dismissed).  On future checks, comparing the current
-- export against this stored value is immune to tree-version differences
-- (both use the same tree).
function addon:SetAppliedExport(specID, contentType, talentCode, exportStr)
    if not self.charDB then
        return
    end
    if not self.charDB.appliedExports[specID] then
        self.charDB.appliedExports[specID] = {}
    end
    self.charDB.appliedExports[specID][contentType] = {
        talentCode = talentCode,
        export = exportStr,
    }
end

function addon:GetAppliedExport(specID, contentType)
    if not self.charDB then
        return nil, nil
    end
    local specData = self.charDB.appliedExports[specID]
    if not specData then
        return nil, nil
    end
    local data = specData[contentType]
    if type(data) == "table" then
        return data.talentCode, data.export
    end
    return nil, nil
end

function addon:InitSettings()
    local category = Settings.RegisterVerticalLayoutCategory(ADDON_NAME)

    local enabledSetting = Settings.RegisterAddOnSetting(category, ADDON_NAME .. "_Enabled", "enabled", self.db, Settings.VarType.Boolean, "Enable Addon", DB_DEFAULTS.enabled)
    Settings.CreateCheckbox(category, enabledSetting, "Enable or disable talent switching prompts.")

    local autoApplySetting = Settings.RegisterAddOnSetting(category, ADDON_NAME .. "_AutoApply", "autoApply", self.db, Settings.VarType.Boolean, "Auto-Apply Builds", DB_DEFAULTS.autoApply)
    Settings.CreateCheckbox(category, autoApplySetting, "Automatically apply talent builds without prompting.")

    local debugSetting = Settings.RegisterAddOnSetting(category, ADDON_NAME .. "_Debug", "debugMode", self.db, Settings.VarType.Boolean, "Debug Mode", DB_DEFAULTS.debugMode)
    Settings.CreateCheckbox(category, debugSetting, "Print debug messages to the chat window.")

    Settings.RegisterAddOnCategory(category)
    self.settingsCategory = category
end

-- Copyable log viewer frame (created on first use)
local logFrame

local function GetOrCreateLogFrame()
    if logFrame then
        return logFrame
    end

    logFrame = CreateFrame("Frame", "AGTLogFrame", UIParent, "BasicFrameTemplateWithInset")
    logFrame:SetSize(600, 400)
    logFrame:SetPoint("CENTER")
    logFrame:SetMovable(true)
    logFrame:EnableMouse(true)
    logFrame:RegisterForDrag("LeftButton")
    logFrame:SetScript("OnDragStart", logFrame.StartMoving)
    logFrame:SetScript("OnDragStop", logFrame.StopMovingOrSizing)
    logFrame:SetFrameStrata("DIALOG")
    tinsert(UISpecialFrames, "AGTLogFrame")

    logFrame.TitleText:SetText("AGT Error Log")

    local scrollFrame = CreateFrame("ScrollFrame", nil, logFrame, "UIPanelScrollFrameTemplate")
    scrollFrame:SetPoint("TOPLEFT", logFrame.InsetBorderTop or logFrame, "TOPLEFT", 8, -30)
    scrollFrame:SetPoint("BOTTOMRIGHT", logFrame, "BOTTOMRIGHT", -28, 40)

    local editBox = CreateFrame("EditBox", nil, scrollFrame)
    editBox:SetMultiLine(true)
    editBox:SetAutoFocus(false)
    editBox:SetFontObject(GameFontHighlightSmall)
    editBox:SetWidth(scrollFrame:GetWidth() or 540)
    editBox:SetScript("OnEscapePressed", function(self) self:ClearFocus() end)
    scrollFrame:SetScrollChild(editBox)
    logFrame.editBox = editBox

    -- Hint text at the bottom
    local hint = logFrame:CreateFontString(nil, "OVERLAY", "GameFontDisableSmall")
    hint:SetPoint("BOTTOMLEFT", logFrame, "BOTTOMLEFT", 12, 12)
    hint:SetText("Ctrl+A to select all, Ctrl+C to copy")

    -- Clear log button
    local clearBtn = CreateFrame("Button", nil, logFrame, "UIPanelButtonTemplate")
    clearBtn:SetSize(80, 22)
    clearBtn:SetPoint("BOTTOMRIGHT", logFrame, "BOTTOMRIGHT", -8, 8)
    clearBtn:SetText("Clear Log")
    clearBtn:SetScript("OnClick", function()
        if addon.db then
            addon.db.errorLog = {}
        end
        editBox:SetText("")
        print("|cff00ccff[AGT]|r Log cleared.")
    end)

    return logFrame
end

local function ShowLogFrame()
    local frame = GetOrCreateLogFrame()

    if not addon.db or not addon.db.errorLog or #addon.db.errorLog == 0 then
        frame.editBox:SetText("No log entries.")
    else
        frame.editBox:SetText(table.concat(addon.db.errorLog, "\n"))
    end

    frame:Show()
    frame.editBox:HighlightText()
    frame.editBox:SetFocus()
end

SLASH_AZEROTHSGOTTALENT1 = "/agt"
SlashCmdList["AZEROTHSGOTTALENT"] = function(msg)
    local cmd = strtrim(msg):lower()
    if cmd == "reset" then
        addon:ClearSuppressions()
        addon:LogInfo("Suppressions cleared.")
    elseif cmd == "errors" or cmd == "log" then
        ShowLogFrame()
    elseif cmd == "clearlog" then
        if addon.db then
            addon.db.errorLog = {}
        end
        print("|cff00ccff[AGT]|r Log cleared.")
    else
        if addon.settingsCategory then
            Settings.OpenToCategory(addon.settingsCategory:GetID())
        else
            print("|cff00ccff[AGT]|r Settings not yet initialized.")
        end
    end
end
