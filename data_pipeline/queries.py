from __future__ import annotations

ZONE_ENCOUNTERS_QUERY = """
query ZoneEncounters($zoneId: Int!) {
  worldData {
    zone(id: $zoneId) {
      id
      name
      encounters {
        id
        name
      }
    }
  }
}
"""

ENCOUNTER_RANKINGS_QUERY = """
query EncounterRankings(
  $encounterId: Int!,
  $className: String!,
  $specName: String!,
  $metric: CharacterRankingMetricType,
  $page: Int
) {
  worldData {
    encounter(id: $encounterId) {
      characterRankings(
        className: $className,
        specName: $specName,
        metric: $metric,
        page: $page,
        includeCombatantInfo: true
      )
    }
  }
}
"""

TALENT_IMPORT_CODE_QUERY = """
query TalentImportCode($reportCode: String!) {
  reportData {
    report(code: $reportCode) {
      masterData {
        actors(type: "Player") {
          id
          name
          subType
        }
      }
      fights(killType: Kills) {
        id
        encounterID
      }
    }
  }
}
"""

FIGHT_TALENT_CODE_QUERY = """
query FightTalentCode($reportCode: String!, $fightId: Int!, $actorId: Int!) {
  reportData {
    report(code: $reportCode) {
      fights(fightIDs: [$fightId]) {
        talentImportCode(actorID: $actorId)
      }
    }
  }
}
"""

RATE_LIMIT_QUERY = """
query RateLimit {
  rateLimitData {
    limitPerHour
    pointsSpentThisHour
    pointsResetIn
  }
}
"""
