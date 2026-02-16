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
  $page: Int,
  $partition: Int
) {
  worldData {
    encounter(id: $encounterId) {
      characterRankings(
        className: $className,
        specName: $specName,
        metric: $metric,
        page: $page,
        partition: $partition,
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

def build_batch_talent_query(report_code: str, player_fights: list[tuple[int, int]]) -> str:
    """Build a GraphQL query to fetch multiple talent codes in one request.

    Args:
        report_code: The report code
        player_fights: List of (fight_id, actor_id) tuples

    Returns:
        GraphQL query string with aliased fight queries
    """
    if not player_fights:
        return ""

    fight_queries = []
    for i, (fight_id, actor_id) in enumerate(player_fights[:10]):  # Limit to 10 per batch
        alias = f"f{i}"
        fight_queries.append(
            f'{alias}: fights(fightIDs: [{fight_id}]) {{ talentImportCode(actorID: {actor_id}) }}'
        )

    return f"""
    query BatchTalentCodes {{
      reportData {{
        report(code: "{report_code}") {{
          {" ".join(fight_queries)}
        }}
      }}
    }}
    """
