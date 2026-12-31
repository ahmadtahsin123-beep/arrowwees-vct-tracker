"""GraphQL documents for GRID Open Access APIs (api-op.grid.gg).

These queries use only fields returned to the free Open Access plan. Fields
such as team rating, player age/nationality/photo and player real name are
permission-denied on Open Access and are never requested.
"""

TITLES_QUERY = """
query VctTitles {
  titles {
    id
    name
    nameShortened
  }
}
"""

DISCOVER_SERIES_QUERY = """
query VctDiscoverSeries($startGte: String!, $startLte: String!, $titleId: ID!, $after: String) {
  allSeries(
    filter: {
      startTimeScheduled: { gte: $startGte, lte: $startLte }
      titleIds: { in: [$titleId] }
      types: [ESPORTS]
    }
    orderBy: StartTimeScheduled
    orderDirection: ASC
    first: 50
    after: $after
  ) {
    totalCount
    pageInfo {
      hasNextPage
      endCursor
    }
    edges {
      node {
        id
        startTimeScheduled
        updatedAt
        format {
          name
          nameShortened
        }
        title {
          id
          name
          nameShortened
        }
        tournament {
          id
          name
          nameShortened
        }
        teams {
          baseInfo {
            id
            name
            nameShortened
            logoUrl
          }
          scoreAdvantage
        }
        streams {
          url
        }
      }
    }
  }
}
"""

SERIES_STATE_QUERY = """
query VctSeriesState($id: ID!) {
  seriesState(id: $id) {
    id
    version
    format
    started
    finished
    forfeited
    valid
    updatedAt
    startedAt
    duration
    teams {
      id
      name
      won
      score
    }
    games {
      id
      sequenceNumber
      started
      finished
      forfeited
      paused
      startedAt
      duration
      map {
        name
      }
      teams {
        id
        name
        side
        won
        score
        money
        loadoutValue
        netWorth
        players {
          id
          name
          character {
            name
          }
          kills
          deaths
          killAssistsGiven
          firstKill
          ... on GamePlayerStateValorant {
            headshots
            damageDealt
            damageTaken
            netWorth
          }
        }
      }
    }
  }
}
"""

# Older GRID series (data versions below 3.29 / 3.48) do not return newer
# fields. These two fallback queries only ask for fields that exist in those
# versions. The bot tries the full query first for 2025+ series and falls
# back when GRID reports "only available from version".
SERIES_STATE_MID_QUERY = """
query VctSeriesStateMid($id: ID!) {
  seriesState(id: $id) {
    id
    version
    format
    started
    finished
    teams {
      id
      name
      won
      score
    }
    games {
      id
      sequenceNumber
      started
      finished
      map {
        name
      }
      teams {
        id
        name
        side
        won
        score
        money
        loadoutValue
        netWorth
        players {
          id
          name
          character {
            name
          }
          kills
          deaths
          killAssistsGiven
          firstKill
          ... on GamePlayerStateValorant {
            headshots
            damageDealt
            damageTaken
            netWorth
          }
        }
      }
    }
  }
}
"""

SERIES_STATE_LEGACY_QUERY = """
query VctSeriesStateLegacy($id: ID!) {
  seriesState(id: $id) {
    id
    version
    teams {
      id
      name
      won
      score
    }
    games {
      id
      sequenceNumber
      map {
        name
      }
      teams {
        id
        name
        won
        score
        players {
          id
          name
          character {
            name
          }
          kills
          deaths
          killAssistsGiven
        }
      }
    }
  }
}
"""

TEAM_SEARCH_QUERY = """
query VctTeamSearch($titleId: ID!, $name: String!, $first: Int!) {
  teams(first: $first, filter: { titleId: $titleId, name: { contains: $name } }) {
    edges {
      node {
        id
        name
        nameShortened
        logoUrl
        colorPrimary
        colorSecondary
        updatedAt
      }
    }
  }
}
"""

TEAM_BY_ID_QUERY = """
query VctTeam($id: ID!) {
  team(id: $id) {
    id
    name
    nameShortened
    logoUrl
    colorPrimary
    colorSecondary
    updatedAt
  }
}
"""

TEAM_ROSTER_QUERY = """
query VctTeamRoster($titleId: ID!, $teamId: ID!, $first: Int!) {
  players(first: $first, filter: { titleId: $titleId, teamIdFilter: { id: $teamId } }) {
    totalCount
    edges {
      node {
        id
        nickname
        team {
          id
          name
          nameShortened
        }
        roles {
          name
        }
      }
    }
  }
}
"""

PLAYER_SEARCH_QUERY = """
query VctPlayerSearch($titleId: ID!, $nickname: String!, $first: Int!) {
  players(first: $first, filter: { titleId: $titleId, nickname: { contains: $nickname } }) {
    edges {
      node {
        id
        nickname
        team {
          id
          name
          nameShortened
        }
        roles {
          name
        }
      }
    }
  }
}
"""

PLAYER_BY_ID_QUERY = """
query VctPlayer($id: ID!) {
  player(id: $id) {
    id
    nickname
    team {
      id
      name
      nameShortened
    }
    roles {
      name
    }
    updatedAt
  }
}
"""

TOURNAMENT_SEARCH_QUERY = """
query VctTournamentSearch($titleId: ID!, $name: String!, $first: Int!) {
  tournaments(first: $first, filter: { titleId: $titleId, name: { contains: $name } }) {
    edges {
      node {
        id
        name
        nameShortened
        startDate
        endDate
        prizePool {
          amount
        }
        teams {
          id
          name
          nameShortened
        }
        children {
          id
          name
          nameShortened
        }
      }
    }
  }
}
"""

TOURNAMENT_DATE_QUERY = """
query VctTournamentsByDate($titleId: ID!, $startGte: Date!, $first: Int!) {
  tournaments(first: $first, filter: { titleId: $titleId, startDate: { gte: $startGte } }) {
    edges {
      node {
        id
        name
        nameShortened
        startDate
        endDate
        prizePool {
          amount
        }
        teams {
          id
          name
          nameShortened
        }
        children {
          id
          name
          nameShortened
        }
      }
    }
  }
}
"""

TOURNAMENT_BY_ID_QUERY = """
query VctTournament($id: ID!) {
  tournament(id: $id) {
    id
    name
    nameShortened
    startDate
    endDate
    prizePool {
      amount
    }
    teams {
      id
      name
      nameShortened
    }
    children {
      id
      name
      nameShortened
    }
  }
}
"""

TOURNAMENT_SERIES_QUERY = """
query VctTournamentSeries($titleId: ID!, $name: String!, $startGte: String, $startLte: String, $first: Int!) {
  allSeries(
    filter: {
      titleIds: { in: [$titleId] }
      tournament: { name: { contains: $name } }
      startTimeScheduled: { gte: $startGte, lte: $startLte }
    }
    orderBy: StartTimeScheduled
    orderDirection: ASC
    first: $first
  ) {
    edges {
      node {
        id
        startTimeScheduled
        format {
          name
          nameShortened
        }
        tournament {
          id
          name
          nameShortened
        }
        teams {
          baseInfo {
            id
            name
            nameShortened
            logoUrl
          }
        }
      }
    }
  }
}
"""
