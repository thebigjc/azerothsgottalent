local _, addon = ...

local SERIALIZATION_VERSION = 2
local BITS_PER_CHAR = 6
local BIT_WIDTH_HEADER_VERSION = 8
local BIT_WIDTH_SPEC_ID = 16
local BIT_WIDTH_RANKS_PURCHASED = 6

local BASE64_CHARS = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/"
local B64_TO_NUM = {}
for i = 1, #BASE64_CHARS do
    B64_TO_NUM[BASE64_CHARS:sub(i, i)] = i - 1
end

local ImportStream = {}
ImportStream.__index = ImportStream

function ImportStream:New(exportString)
    local self = setmetatable({}, ImportStream)
    self.dataValues = {}
    for i = 1, #exportString do
        local ch = exportString:sub(i, i)
        local val = B64_TO_NUM[ch]
        if val then
            self.dataValues[#self.dataValues + 1] = val
        end
    end
    self.currentIndex = 1
    self.currentExtractedBits = 0
    self.currentRemainingValue = self.dataValues[1] or 0
    return self
end

function ImportStream:ExtractValue(bitWidth)
    if self.currentIndex > #self.dataValues then
        return nil
    end

    local value = 0
    local bitsNeeded = bitWidth
    local extractedBits = 0

    while bitsNeeded > 0 do
        local remainingBits = BITS_PER_CHAR - self.currentExtractedBits
        local bitsToExtract = math.min(remainingBits, bitsNeeded)
        self.currentExtractedBits = self.currentExtractedBits + bitsToExtract
        local maxStorableValue = bit.lshift(1, bitsToExtract)
        local remainder = self.currentRemainingValue % maxStorableValue
        self.currentRemainingValue = bit.rshift(self.currentRemainingValue, bitsToExtract)
        value = value + bit.lshift(remainder, extractedBits)
        extractedBits = extractedBits + bitsToExtract
        bitsNeeded = bitsNeeded - bitsToExtract

        if bitsToExtract < remainingBits then
            break
        elseif bitsToExtract >= remainingBits then
            self.currentIndex = self.currentIndex + 1
            self.currentExtractedBits = 0
            self.currentRemainingValue = self.dataValues[self.currentIndex] or 0
        end
    end

    return value
end

local function ReadHeader(stream)
    local version = stream:ExtractValue(BIT_WIDTH_HEADER_VERSION)
    if not version then
        return nil, "Failed to read version"
    end

    local specID = stream:ExtractValue(BIT_WIDTH_SPEC_ID)
    if not specID then
        return nil, "Failed to read specID"
    end

    local treeHash = {}
    for i = 1, 16 do
        local hashByte = stream:ExtractValue(8)
        if not hashByte then
            return nil, "Failed to read tree hash"
        end
        treeHash[i] = hashByte
    end

    return {
        version = version,
        specID = specID,
        treeHash = treeHash,
    }
end

local function ReadLoadoutContent(stream, treeID, configID)
    local treeNodes = C_Traits.GetTreeNodes(treeID)
    local loadoutContent = {}

    for i, treeNodeID in ipairs(treeNodes) do
        local nodeSelectedValue = stream:ExtractValue(1)
        local isNodeSelected = nodeSelectedValue == 1
        local isNodePurchased = false
        local isPartiallyRanked = false
        local partialRanksPurchased = 0
        local isChoiceNode = false
        local choiceNodeSelection = 0

        if isNodeSelected then
            local nodePurchasedValue = stream:ExtractValue(1)
            isNodePurchased = nodePurchasedValue == 1
            if isNodePurchased then
                local isPartiallyRankedValue = stream:ExtractValue(1)
                isPartiallyRanked = isPartiallyRankedValue == 1
                if isPartiallyRanked then
                    partialRanksPurchased = stream:ExtractValue(BIT_WIDTH_RANKS_PURCHASED)
                end
                local isChoiceNodeValue = stream:ExtractValue(1)
                isChoiceNode = isChoiceNodeValue == 1
                if isChoiceNode then
                    choiceNodeSelection = stream:ExtractValue(2)
                end
            end
        end

        loadoutContent[i] = {
            isNodeSelected = isNodeSelected,
            isNodeGranted = isNodeSelected and not isNodePurchased,
            isPartiallyRanked = isPartiallyRanked,
            partialRanksPurchased = partialRanksPurchased,
            isChoiceNode = isChoiceNode,
            choiceNodeSelection = choiceNodeSelection + 1,
        }
    end

    return loadoutContent
end

local function ConvertToEntries(configID, treeID, loadoutContent)
    local results = {}
    local treeNodes = C_Traits.GetTreeNodes(treeID)

    for index, treeNodeID in ipairs(treeNodes) do
        local indexInfo = loadoutContent[index]
        if indexInfo and indexInfo.isNodeSelected then
            local nodeInfo = C_Traits.GetNodeInfo(configID, treeNodeID)
            if nodeInfo and nodeInfo.ID and nodeInfo.ID ~= 0 then
                local ranksPurchased = 0
                if not indexInfo.isNodeGranted then
                    if indexInfo.isPartiallyRanked then
                        ranksPurchased = indexInfo.partialRanksPurchased
                    else
                        ranksPurchased = nodeInfo.maxRanks
                    end
                end

                local selectionEntryID = nil
                if indexInfo.isChoiceNode and indexInfo.choiceNodeSelection then
                    selectionEntryID = nodeInfo.entryIDs and nodeInfo.entryIDs[indexInfo.choiceNodeSelection]
                elseif nodeInfo.entryIDs and #nodeInfo.entryIDs > 0 then
                    selectionEntryID = nodeInfo.entryIDs[1]
                end

                if selectionEntryID then
                    results[#results + 1] = {
                        nodeID = nodeInfo.ID,
                        ranksPurchased = ranksPurchased,
                        ranksGranted = indexInfo.isNodeGranted and 1 or 0,
                        selectionEntryID = selectionEntryID,
                    }
                end
            end
        end
    end

    return results
end

function addon:DeserializeTalentString(importString)
    if not importString or importString == "" then
        return nil, "Empty import string"
    end

    local stream = ImportStream:New(importString)

    local header, err = ReadHeader(stream)
    if not header then
        return nil, err
    end

    if header.version < SERIALIZATION_VERSION then
        return nil, "Unsupported serialization version: " .. tostring(header.version)
    end

    return header
end

function addon:ImportTalentString(importString)
    if not importString or importString == "" then
        return nil, "Empty import string"
    end

    local stream = ImportStream:New(importString)

    local header, err = ReadHeader(stream)
    if not header then
        return nil, err
    end

    if header.version < SERIALIZATION_VERSION then
        return nil, "Unsupported serialization version: " .. tostring(header.version)
    end

    local currentSpecID = PlayerUtil.GetCurrentSpecID()
    if header.specID ~= currentSpecID then
        return nil, "Spec mismatch: expected " .. tostring(currentSpecID) .. " got " .. tostring(header.specID)
    end

    local configID = C_ClassTalents.GetActiveConfigID()
    if not configID then
        return nil, "No active config"
    end

    local configInfo = C_Traits.GetConfigInfo(configID)
    if not configInfo or not configInfo.treeIDs or #configInfo.treeIDs == 0 then
        return nil, "No talent tree found"
    end
    local treeID = configInfo.treeIDs[1]

    local loadoutContent = ReadLoadoutContent(stream, treeID, configID)
    local entries = ConvertToEntries(configID, treeID, loadoutContent)

    return {
        header = header,
        entries = entries,
        configID = configID,
        treeID = treeID,
    }
end

function addon:GetSpecIDFromTalentString(importString)
    if not importString or importString == "" then
        return nil
    end

    local stream = ImportStream:New(importString)
    local header = ReadHeader(stream)
    if not header then
        return nil
    end

    return header.specID
end

-- ExportStream: reverse of ImportStream — packs bits into base64 characters
local NUM_TO_B64 = {}
for i = 1, #BASE64_CHARS do
    NUM_TO_B64[i - 1] = BASE64_CHARS:sub(i, i)
end

local ExportStream = {}
ExportStream.__index = ExportStream

function ExportStream:New()
    local self = setmetatable({}, ExportStream)
    self.dataValues = {}
    self.currentValue = 0
    self.currentBits = 0
    return self
end

function ExportStream:AddValue(value, bitWidth)
    local bitsRemaining = bitWidth
    local writeValue = value

    while bitsRemaining > 0 do
        local spaceInCurrent = BITS_PER_CHAR - self.currentBits
        local bitsToWrite = math.min(spaceInCurrent, bitsRemaining)
        local maxStorableValue = bit.lshift(1, bitsToWrite)
        local remainder = writeValue % maxStorableValue
        writeValue = bit.rshift(writeValue, bitsToWrite)
        self.currentValue = self.currentValue + bit.lshift(remainder, self.currentBits)
        self.currentBits = self.currentBits + bitsToWrite
        bitsRemaining = bitsRemaining - bitsToWrite

        if self.currentBits >= BITS_PER_CHAR then
            self.dataValues[#self.dataValues + 1] = self.currentValue
            self.currentValue = 0
            self.currentBits = 0
        end
    end
end

function ExportStream:GetExportString()
    -- Flush any remaining partial character
    if self.currentBits > 0 then
        self.dataValues[#self.dataValues + 1] = self.currentValue
    end

    local parts = {}
    for _, val in ipairs(self.dataValues) do
        parts[#parts + 1] = NUM_TO_B64[val]
    end
    return table.concat(parts)
end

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
