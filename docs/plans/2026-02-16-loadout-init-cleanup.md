# Loadout Initialization Cleanup — Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Make `EnsureLoadouts` compare loadout talents before importing, and add step-by-step debug logging to every decision point.

**Architecture:** Extract `ExportConfigTalents(configID)` from `ExportCurrentTalents()` in ImportExport.lua, then rewrite `EnsureLoadouts` in LoadoutManager.lua to compare-then-update with logging at each step. The body-bit comparison logic (`ExtractBodyBits`) already exists in LoadoutManager.lua.

**Tech Stack:** WoW Lua, C_Traits API, C_ClassTalents API

---

### Task 1: Extract `ExportConfigTalents(configID)` from `ExportCurrentTalents`

**Files:**
- Modify: `AzerothsGotTalent/ImportExport.lua:304-378`

**Step 1: Create `ExportConfigTalents` and wrap `ExportCurrentTalents`**

Replace the current `ExportCurrentTalents` function (lines 304-378) with two functions. The new `ExportConfigTalents` takes an explicit `configID` and does the actual work. `ExportCurrentTalents` becomes a thin wrapper.

```lua
function addon:ExportConfigTalents(configID)
    local configInfo = C_Traits.GetConfigInfo(configID)
    if not configInfo or not configInfo.treeIDs or #configInfo.treeIDs == 0 then
        return nil, "No talent tree found for configID " .. tostring(configID)
    end
    local treeID = configInfo.treeIDs[1]

    local specID = PlayerUtil.GetCurrentSpecID()
    if not specID then
        return nil, "No current spec"
    end

    local treeHash = C_Traits.GetTreeHash(treeID)

    local stream = ExportStream:New()

    -- Header: version, specID, tree hash (128 bits = 16 bytes)
    stream:AddValue(SERIALIZATION_VERSION, BIT_WIDTH_HEADER_VERSION)
    stream:AddValue(specID, BIT_WIDTH_SPEC_ID)

    for i = 1, 16 do
        stream:AddValue(treeHash[i] or 0, 8)
    end

    -- Per-node content: mirrors ReadLoadoutContent format exactly
    local treeNodes = C_Traits.GetTreeNodes(treeID)
    for _, treeNodeID in ipairs(treeNodes) do
        local nodeInfo = C_Traits.GetNodeInfo(configID, treeNodeID)
        local isNodeSelected = nodeInfo and nodeInfo.ID and nodeInfo.ID ~= 0
            and (nodeInfo.activeRank or 0) > 0

        if not isNodeSelected then
            stream:AddValue(0, 1) -- not selected
        else
            stream:AddValue(1, 1) -- selected

            local isGranted = nodeInfo.ranksPurchased == 0
                and (nodeInfo.activeRank or 0) > 0
            local isPurchased = not isGranted

            stream:AddValue(isPurchased and 1 or 0, 1)

            if isPurchased then
                local isPartiallyRanked = nodeInfo.ranksPurchased < nodeInfo.maxRanks
                stream:AddValue(isPartiallyRanked and 1 or 0, 1)
                if isPartiallyRanked then
                    stream:AddValue(nodeInfo.ranksPurchased, BIT_WIDTH_RANKS_PURCHASED)
                end

                local isChoiceNode = nodeInfo.entryIDs and #nodeInfo.entryIDs > 1
                stream:AddValue(isChoiceNode and 1 or 0, 1)
                if isChoiceNode then
                    local choiceIndex = 0
                    local activeEntryID = nodeInfo.activeEntry and nodeInfo.activeEntry.entryID
                    if activeEntryID then
                        for idx, entryID in ipairs(nodeInfo.entryIDs) do
                            if entryID == activeEntryID then
                                choiceIndex = idx - 1
                                break
                            end
                        end
                    end
                    stream:AddValue(choiceIndex, 2)
                end
            end
        end
    end

    return stream:GetExportString()
end

function addon:ExportCurrentTalents()
    local configID = C_ClassTalents.GetActiveConfigID()
    if not configID then
        return nil, "No active config"
    end
    return self:ExportConfigTalents(configID)
end
```

**Step 2: Verify no other callers break**

Callers of `ExportCurrentTalents`: `HasMatchingBuild` in LoadoutManager.lua:128. It calls `self:ExportCurrentTalents()` — unchanged signature, no breakage.

**Step 3: Commit**

```bash
git add AzerothsGotTalent/ImportExport.lua
git commit -m "refactor: extract ExportConfigTalents for arbitrary configID export"
```

---

### Task 2: Add `LoadoutMatchesBuild` helper to LoadoutManager

**Files:**
- Modify: `AzerothsGotTalent/LoadoutManager.lua` (after `HasMatchingBuild`, around line 154)

**Step 1: Add `LoadoutMatchesBuild` function**

This compares a specific loadout's talents against a target talent code, reusing the existing `ExtractBodyBits` helper.

Insert after `HasMatchingBuild` (after line 154):

```lua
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
```

**Step 2: Commit**

```bash
git add AzerothsGotTalent/LoadoutManager.lua
git commit -m "feat: add LoadoutMatchesBuild to compare loadout against target"
```

---

### Task 3: Rewrite `EnsureLoadouts` with compare-then-update and logging

**Files:**
- Modify: `AzerothsGotTalent/LoadoutManager.lua:200-224`

**Step 1: Replace `EnsureLoadouts`**

Replace lines 200-224 with:

```lua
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
```

**Step 2: Commit**

```bash
git add AzerothsGotTalent/LoadoutManager.lua
git commit -m "feat: EnsureLoadouts compares before importing, adds step logging"
```

---

### Task 4: Syntax check

**Step 1: Run luac syntax check on all changed files**

```bash
luac -p AzerothsGotTalent/ImportExport.lua
luac -p AzerothsGotTalent/LoadoutManager.lua
```

Expected: no output (clean parse).

**Step 2: Commit if any fixes were needed**

Only commit if syntax errors were found and fixed.
