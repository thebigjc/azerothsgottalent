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
