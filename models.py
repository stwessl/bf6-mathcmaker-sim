from enum import Enum
from typing import List, Set
from dataclasses import dataclass


class GameMode(Enum):
    """Game modes with their player capacities."""
    CONQUEST = 64
    ESCALATION = 64
    RUSH = 32
    TEAM_DEATHMATCH = 32
    STRIKEPOINT = 16


@dataclass(frozen=True)
class Map:
    """Represents a game map."""
    name: str

    def __hash__(self):
        return hash(self.name)

    def __eq__(self, other):
        if not isinstance(other, Map):
            return NotImplemented
        return self.name == other.name

    @classmethod
    def get_all_maps(cls) -> List['Map']:
        """Return all available maps (10 placeholder maps)."""
        return [
            cls("Map1"), cls("Map2"), cls("Map3"), cls("Map4"), cls("Map5"),
            cls("Map6"), cls("Map7"), cls("Map8"), cls("Map9"), cls("Map10")
        ]


@dataclass
class Playlist:
    """A player's search preferences."""
    game_modes: Set[GameMode]
    maps: Set[Map]

    def matches_server(self, server_game_mode: GameMode, server_map: Map) -> bool:
        """Check if this playlist matches a server's configuration."""
        return server_game_mode in self.game_modes and server_map in self.maps


@dataclass
class Player:
    """Represents a player in the matchmaking system."""
    id: str
    playlist: Playlist
    region: str


@dataclass
class Party:
    """Represents a party of players searching together."""
    id: str
    members: List[Player]
    region: str

    @property
    def size(self) -> int:
        """Number of players in the party."""
        return len(self.members)

    @property
    def playlist(self) -> Playlist:
        """Playlist for the party: intersection of members' playlists."""
        if not self.members:
            return Playlist(set(), set())

        common_modes = set.intersection(*(p.playlist.game_modes for p in self.members))
        common_maps = set.intersection(*(p.playlist.maps for p in self.members))

        if not common_modes or not common_maps:
            # Fallback to leader's playlist
            leader = self.members[0]
            return leader.playlist

        return Playlist(common_modes, common_maps)

    @classmethod
    def from_members(cls, members: List[Player]) -> 'Party':
        """Create a party from a list of players."""
        party_id = f"party_{members[0].id}"  # Use first member's id as base
        region = members[0].region  # All members should be from same region
        return cls(id=party_id, members=members, region=region)


@dataclass
class Server:
    """Represents a game server."""
    id: str
    game_mode: GameMode
    map: Map
    players: List[Player]
    capacity: int
    region: str

    def __init__(self, id: str, game_mode: GameMode, map: Map, region: str):
        self.id = id
        self.game_mode = game_mode
        self.map = map
        self.players = []
        self.capacity = game_mode.value
        self.region = region

    @property
    def current_player_count(self) -> int:
        """Current number of players in the server."""
        return len(self.players)

    @property
    def available_slots(self) -> int:
        """Number of available slots in the server."""
        return self.capacity - self.current_player_count

    def can_add_players(self, count: int = 1) -> bool:
        """Check if the server can accommodate the specified number of players."""
        return self.available_slots >= count

    def add_player(self, player: Player) -> bool:
        """Add a player to the server if there's space."""
        if self.can_add_players():
            self.players.append(player)
            return True
        return False

    def remove_player(self, player: Player) -> bool:
        """Remove a player from the server."""
        try:
            self.players.remove(player)
            return True
        except ValueError:
            return False

    @property
    def fill_rate(self) -> float:
        """Server fill rate as a percentage."""
        return (self.current_player_count / self.capacity) * 100 if self.capacity > 0 else 0
