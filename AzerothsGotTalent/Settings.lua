local _, addon = ...

local ADDON_NAME = "Azeroth's Got Talent"

local DB_DEFAULTS = {
    enabled = true,
    autoApply = false,
    suppressions = {},
    debugMode = false,
}

local CHAR_DB_DEFAULTS = {
    lastApplied = {},
    attLoadouts = {},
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
    return specLoadouts[loadoutKey]
end

function addon:SetLoadoutConfigID(specID, loadoutKey, configID)
    if not self.charDB then
        return
    end
    if not self.charDB.attLoadouts[specID] then
        self.charDB.attLoadouts[specID] = {}
    end
    self.charDB.attLoadouts[specID][loadoutKey] = configID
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

SLASH_AZEROTHSGOTTALENT1 = "/agt"
SlashCmdList["AZEROTHSGOTTALENT"] = function(msg)
    local cmd = strtrim(msg):lower()
    if cmd == "reset" then
        addon:ClearSuppressions()
        print("|cff00ccff[AGT]|r Suppressions cleared.")
    else
        if addon.settingsCategory then
            Settings.OpenToCategory(addon.settingsCategory:GetID())
        else
            print("|cff00ccff[AGT]|r Settings not yet initialized.")
        end
    end
end
