from typing import List, Optional, Tuple, Dict
from models import Player, Server, GameMode, Map, Playlist, Party
import random
import string
import math
import time


class Matchmaker:
    """Handles matchmaking logic for players searching for games."""

    def __init__(self,
                 early_cutoff: float = 0.33,
                 mid_cutoff: float = 0.66,
                 disallow_endgame_backfill: bool = False,
                 endgame_backfill_weight: float = 0.1,
                 endgame_party_backfill_weight: float = 0.05,
                 creation_hold_seconds: float = 3.0,
                 min_seed_size: int = 2,
                 max_batch_assignments: int = 128,
                 party_max_size: int = 4,
                 party_probability: float = 0.25,
                 party_size_range: tuple = (2, 4),
                 alpha: float = 2.0,
                 fit_penalty: float = 0.5,
                 stage_weights: Dict[str, float] = None,
                 min_fill_target_for_creation: float = 0.8,
                 server_creation_cooldown_seconds: float = 20.0,
                 patience_mean_virtual: float = 30.0,
                 time_factor: float = 1.0,
                 region_name: str = 'NA',
                 leave_scale_start: float = 0.7,
                 leave_scale_end: float = 1.3):
        self.servers: List[Server] = []
        self.searching_players: List[Player] = []
        self.finished_game_players: List[Player] = []  # Players from completed games
        self.searching_parties: List[Party] = []
        self.server_id_counter = 0
        self.server_progress: Dict[str, str] = {}  # server_id -> 'EARLY'/'MID'/'END'
        self.arrival_times: Dict[str, float] = {}  # player_id/party_id -> arrival time
        self.patience_deadlines: Dict[str, float] = {}  # player_id/party_id -> deadline time

        # Configuration knobs
        self.early_cutoff = early_cutoff
        self.mid_cutoff = mid_cutoff
        self.disallow_endgame_backfill = disallow_endgame_backfill
        self.endgame_backfill_weight = endgame_backfill_weight
        self.endgame_party_backfill_weight = endgame_party_backfill_weight
        self.creation_hold_seconds = creation_hold_seconds
        self.min_seed_size = min_seed_size
        self.max_batch_assignments = max_batch_assignments
        self.party_max_size = party_max_size
        self.party_probability = party_probability
        self.party_size_range = party_size_range
        self.alpha = alpha
        self.fit_penalty = fit_penalty
        self.stage_weights = stage_weights if stage_weights is not None else {'PRE': 1.1, 'EARLY': 1.1, 'MID': 1.0, 'END': 0.7}
        self.min_fill_target_for_creation = min_fill_target_for_creation
        self.server_creation_cooldown_seconds = server_creation_cooldown_seconds
        self.last_created_at: Dict[Tuple[str, str], float] = {}  # (mode, map) -> last creation timestamp
        self.patience_mean_virtual = patience_mean_virtual
        self.time_factor = time_factor
        self.region_name = region_name
        self.leave_scale_start = leave_scale_start
        self.leave_scale_end = leave_scale_end
        self.leave_scale_func = None  # Will be set by simulator

        # Stats counters
        self.servers_created = 0
        self.held_creations = 0
        self.batched_assignments = 0
        self.assignments_to_endgame = 0
        self.parties_matched = 0
        self.party_members_matched = 0
        self.abandoned_players = 0
        self.abandoned_parties = 0

    def set_server_progress(self, progress: Dict[str, str]) -> None:
        """Update server progress stages."""
        self.server_progress = progress.copy()

    def set_leave_scale_func(self, func) -> None:
        """Set the leave scale function."""
        self.leave_scale_func = func

    def add_searching_player(self, player: Player, leave_scale: float = 1.0) -> None:
        """Add a player to the matchmaking queue."""
        import time
        now = time.time()
        self.searching_players.append(player)
        self.arrival_times[player.id] = now
        # Scale patience by current leave rate
        effective_mean = self.patience_mean_virtual / leave_scale
        self.patience_deadlines[player.id] = now + random.expovariate(1.0 / effective_mean) / max(self.time_factor, 1e-6)

    def add_finished_game_players(self, players: List[Player], leave_scale: float = 1.0) -> None:
        """Add players from a finished game to the matchmaking queue."""
        import time
        now = time.time()
        for player in players:
            # Scale patience by current leave rate
            effective_mean = self.patience_mean_virtual / leave_scale
            self.patience_deadlines[player.id] = now + random.expovariate(1.0 / effective_mean) / max(self.time_factor, 1e-6)
        self.finished_game_players.extend(players)

    def add_searching_party(self, party: Party, leave_scale: float = 1.0) -> None:
        """Add a party to the matchmaking queue."""
        import time
        now = time.time()
        self.searching_parties.append(party)
        self.arrival_times[party.id] = now
        # Scale patience by current leave rate
        effective_mean = self.patience_mean_virtual / leave_scale
        self.patience_deadlines[party.id] = now + random.expovariate(1.0 / effective_mean) / max(self.time_factor, 1e-6)

    def _generate_server_id(self) -> str:
        """Generate a unique server ID."""
        self.server_id_counter += 1
        return f"server_{self.server_id_counter}"

    def _find_matching_servers(self, playlist: Playlist, required_slots: int = 1, region: str = None) -> List[Server]:
        """Find servers that match the playlist and have enough available slots."""
        matching_servers = []
        for server in self.servers:
            if server.can_add_players(required_slots) and playlist.matches_server(server.game_mode, server.map):
                if region is None or server.region == region:
                    matching_servers.append(server)
        return matching_servers

    def _select_best_server(self, matching_servers: List[Server]) -> Optional[Server]:
        """Select the best server from matching options, prioritizing fill rate."""
        if not matching_servers:
            return None

        def score(server):
            # Primary: highest occupancy ratio
            occupancy = server.current_player_count / server.capacity
            # Secondary: lowest available slots (prefer fuller servers)
            available = server.available_slots
            # Tertiary: prefer EARLY/MID over END
            stage = self.server_progress.get(server.id, 'UNKNOWN')
            stage_score = {'EARLY': 0, 'MID': 1, 'END': 2, 'UNKNOWN': 3}.get(stage, 3)
            return (occupancy, -available, -stage_score)  # higher occupancy, lower available, lower stage_score (EARLY first)

        return max(matching_servers, key=score)

    def _server_score(self, server: Server, party_size: int) -> float:
        """Calculate composite score for server desirability considering party fit."""
        # Base occupancy score (higher is better)
        occupancy = server.current_player_count / server.capacity
        occupancy_score = occupancy ** self.alpha

        # Fit penalty: penalize servers where adding party would leave many empty slots
        # Lower leftover slots after adding party is better (negative because lower leftover = higher score)
        leftover_after = server.available_slots - party_size
        if leftover_after < 0:  # Can't fit party
            fit_score = -1000
        else:
            fit_score = -leftover_after * self.fit_penalty

        # Stage bonus: prefer PRE/EARLY over MID/END (additive bonus)
        stage = self.server_progress.get(server.id, 'PRE')  # Default to 'PRE' for not-started servers
        stage_bonus = self.stage_weights.get(stage, 1.0) - 1.0  # Convert to additive bonus/penalty

        return occupancy_score + fit_score + stage_bonus

    def _consolidate_prestart_servers(self) -> None:
        """Consolidate players from pre-start servers to reduce empty/small servers."""
        from collections import defaultdict

        # Group pre-start servers by (mode, map)
        prestart_by_combo = defaultdict(list)
        for server in self.servers:
            if server.id not in self.server_progress:  # Pre-start server
                combo_key = (server.game_mode, server.map)
                prestart_by_combo[combo_key].append(server)

        for combo_key, servers in prestart_by_combo.items():
            if len(servers) <= 1:
                continue  # Nothing to consolidate

            # Collect all players from these servers
            all_players = []
            for server in servers:
                all_players.extend(server.players)
                # Clear players from server
                server.players.clear()

            # Sort servers by capacity (largest first) to maximize consolidation
            servers.sort(key=lambda s: s.capacity, reverse=True)

            # Greedily assign players to fill as few servers as possible
            player_index = 0
            for server in servers:
                while player_index < len(all_players) and server.can_add_players():
                    server.add_player(all_players[player_index])
                    player_index += 1
                if server.current_player_count == 0:
                    # Remove empty server
                    self.servers.remove(server)

            # If we still have unassigned players (shouldn't happen), put them back in the first server
            for i in range(player_index, len(all_players)):
                if servers and servers[0].can_add_players():
                    servers[0].add_player(all_players[i])

    def _choose_popular_template(self, playlist: Playlist) -> Tuple[GameMode, Map]:
        """Choose the most popular (game_mode, map) combination for new server creation."""
        from collections import defaultdict
        demand = defaultdict(int)

        # Count demand from solo players
        for player in self.searching_players + self.finished_game_players:
            for mode in player.playlist.game_modes & playlist.game_modes:  # intersection
                for map_ in player.playlist.maps & playlist.maps:
                    demand[(mode, map_)] += 1

        # Count demand from parties (weighted by size)
        for party in self.searching_parties:
            for mode in party.playlist.game_modes & playlist.game_modes:
                for map_ in party.playlist.maps & playlist.maps:
                    demand[(mode, map_)] += party.size

        if demand:
            # Choose the most demanded combination
            best = max(demand, key=demand.get)
            return best
        else:
            # Fallback to random from playlist
            mode = random.choice(list(playlist.game_modes))
            map_ = random.choice(list(playlist.maps))
            return (mode, map_)

    def _create_new_server(self, game_mode: GameMode, map: Map, region: str) -> Server:
        """Create a new server with the specified configuration."""
        server_id = self._generate_server_id()
        server = Server(server_id, game_mode, map, region)
        self.servers.append(server)
        return server

    def _try_match_players_from_finished_games(self) -> List[Tuple[Player, Player, Server]]:
        """Try to match players from finished games with searching players."""
        matches = []

        # Create a copy to avoid modification during iteration
        finished_players = self.finished_game_players.copy()
        searching_players = self.searching_players.copy()

        # For each finished game player, find a searching player with compatible playlist
        for finished_player in finished_players:
            for searching_player in searching_players:
                # Check if playlists are compatible (have at least one mode and one map in common)
                common_modes = finished_player.playlist.game_modes & searching_player.playlist.game_modes
                common_maps = finished_player.playlist.maps & searching_player.playlist.maps

                if common_modes and common_maps:
                    # Find or create a server that matches both players' preferences
                    # Prioritize existing servers that match both
                    potential_servers = []
                    for server in self.servers:
                        if (server.can_add_players(2) and
                            server.game_mode in common_modes and
                            server.map in common_maps and
                            server.region == finished_player.region):
                            potential_servers.append(server)

                    if potential_servers:
                        # Select the server with most players
                        server = max(potential_servers, key=lambda s: s.current_player_count)
                    else:
                        # Create new server with random compatible mode and map
                        game_mode = random.choice(list(common_modes))
                        map_choice = random.choice(list(common_maps))
                        server = self._create_new_server(game_mode, map_choice, finished_player.region)

                    # Add both players to the server
                    server.add_player(finished_player)
                    server.add_player(searching_player)

                    # Remove from queues (safely handle concurrent modifications)
                    try:
                        self.finished_game_players.remove(finished_player)
                    except ValueError:
                        pass  # Player already removed

                    try:
                        self.searching_players.remove(searching_player)
                    except ValueError:
                        pass  # Player already removed

                    matches.append((finished_player, searching_player, server))
                    break  # Move to next finished player

        return matches

    def _prune_impatient_entities(self, now: float) -> None:
        """Remove players and parties that have exceeded their patience deadline."""
        # Prune expired searching players
        expired_players = [p for p in self.searching_players if self.patience_deadlines.get(p.id, float('inf')) <= now]
        for player in expired_players:
            try:
                self.searching_players.remove(player)
            except ValueError:
                pass  # Already removed
            self.arrival_times.pop(player.id, None)  # Safe delete
            self.patience_deadlines.pop(player.id, None)  # Safe delete
            self.abandoned_players += 1

        # Prune expired finished game players
        expired_finished = [p for p in self.finished_game_players if self.patience_deadlines.get(p.id, float('inf')) <= now]
        for player in expired_finished:
            try:
                self.finished_game_players.remove(player)
            except ValueError:
                pass  # Already removed
            self.arrival_times.pop(player.id, None)  # Safe delete (finished players may not have arrival times)
            self.patience_deadlines.pop(player.id, None)  # Safe delete
            self.abandoned_players += 1

        # Prune expired parties
        expired_parties = [p for p in self.searching_parties if self.patience_deadlines.get(p.id, float('inf')) <= now]
        for party in expired_parties:
            try:
                self.searching_parties.remove(party)
            except ValueError:
                pass  # Already removed
            self.arrival_times.pop(party.id, None)  # Safe delete
            self.patience_deadlines.pop(party.id, None)  # Safe delete
            self.abandoned_parties += 1

    def _match_remaining_players(self) -> List[Tuple[Player, Server]]:
        """Match remaining searching players and unmatched finished game players to existing or new servers."""
        import time
        matches = []
        current_time = time.time()

        # Prune impatient entities first
        self._prune_impatient_entities(current_time)

        # Consolidate pre-start servers to reduce fragmentation
        self._consolidate_prestart_servers()

        # Snapshot remaining entities
        remaining_players = self.searching_players.copy() + self.finished_game_players.copy()
        remaining_parties = self.searching_parties.copy()

        # Pass 1: Greedily backfill existing servers with solos and parties
        # Sort servers by composite score (higher is better)
        # Use max party size for conservative fit evaluation
        sorted_servers = sorted(self.servers,
                               key=lambda s: self._server_score(s, self.party_max_size),
                               reverse=True)

        assigned_player_ids = set()
        assigned_party_ids = set()

        for server in sorted_servers:
            if server.available_slots == 0:
                continue
            # Check if backfill allowed for this server
            stage = self.server_progress.get(server.id, 'UNKNOWN')
            if stage == 'END' and self.disallow_endgame_backfill:
                continue
            # Try to assign parties first (atomically)
            for party in remaining_parties:
                if party.id in assigned_party_ids:
                    continue
                if (party.playlist.matches_server(server.game_mode, server.map) and
                    server.can_add_players(party.size) and
                    party.region == server.region):
                    for member in party.members:
                        server.add_player(member)
                    matches.extend([(member, server) for member in party.members])
                    assigned_party_ids.add(party.id)
                    self.parties_matched += 1
                    self.party_members_matched += party.size
                    self.batched_assignments += party.size
                    if stage == 'END':
                        self.assignments_to_endgame += party.size

            # Then assign solos
            for player in remaining_players:
                if player.id in assigned_player_ids:
                    continue
                if (player.playlist.matches_server(server.game_mode, server.map) and
                    server.can_add_players() and
                    player.region == server.region):
                    server.add_player(player)
                    matches.append((player, server))
                    assigned_player_ids.add(player.id)
                    self.batched_assignments += 1
                    if stage == 'END':
                        self.assignments_to_endgame += 1

        # Remove assigned entities from queues
        self.searching_players[:] = [p for p in self.searching_players if p.id not in assigned_player_ids]
        self.finished_game_players[:] = [p for p in self.finished_game_players if p.id not in assigned_player_ids]
        self.searching_parties[:] = [p for p in self.searching_parties if p.id not in assigned_party_ids]

        # Update remaining
        remaining_players = [p for p in remaining_players if p.id not in assigned_player_ids]
        remaining_parties = [p for p in remaining_parties if p.id not in assigned_party_ids]

        # Pass 2: Group remaining demand by (mode, map) and seed new servers
        from collections import defaultdict
        demand_groups = defaultdict(list)  # (mode, map) -> list of entities (players or parties)

        for player in remaining_players:
            for mode in player.playlist.game_modes:
                for map_ in player.playlist.maps:
                    demand_groups[(mode, map_)].append(('solo', player))

        for party in remaining_parties:
            for mode in party.playlist.game_modes:
                for map_ in party.playlist.maps:
                    demand_groups[(mode, map_)].append(('party', party))

        # Sort groups by total demand descending (parties weighted by size)
        def demand_size(entity):
            if entity[0] == 'solo':
                return 1
            else:
                return entity[1].size

        sorted_groups = sorted(demand_groups.items(), key=lambda x: sum(demand_size(e) for e in x[1]), reverse=True)

        for (mode, map_), entities in sorted_groups:
            if not entities:
                continue

            # Get server capacity for this mode
            server_capacity = mode.value

            # Check hold policy
            oldest_wait = min((current_time - self.arrival_times.get(
                e[1].id if e[0] == 'solo' else e[1].id, current_time)) for e in entities)
            seed_size = sum(demand_size(e) for e in entities)
            min_required = max((e[1].size if e[0] == 'party' else 1) for e in entities) if entities else 0
            effective_min_seed = max(self.min_seed_size, min_required)

            # Check fill target: predicted seed must meet minimum fill percentage
            min_seed_for_fill = int(server_capacity * self.min_fill_target_for_creation)
            if seed_size < min_seed_for_fill:
                self.held_creations += 1
                continue  # Insufficient demand for good fill rate

            # Check cooldown: prevent rapid server creation for same (mode, map)
            combo_key = (str(mode), str(map_))
            last_created = self.last_created_at.get(combo_key, 0)
            if current_time - last_created < self.server_creation_cooldown_seconds:
                self.held_creations += 1
                continue  # Cooldown active

            if oldest_wait < self.creation_hold_seconds and seed_size < effective_min_seed:
                self.held_creations += 1
                continue  # Hold creation

            # Create server and assign entities atomically
            server = self._create_new_server(mode, map_, self.region_name)
            assigned_entities = []
            total_assigned = 0

            for entity_type, entity in entities:
                if entity_type == 'solo':
                    if entity.id not in assigned_player_ids and server.can_add_players():
                        server.add_player(entity)
                        matches.append((entity, server))
                        assigned_entities.append(('solo', entity))
                        assigned_player_ids.add(entity.id)
                        self.batched_assignments += 1
                    else:
                        break
                else:  # party
                    if entity.id not in assigned_party_ids and server.can_add_players(entity.size):
                        for member in entity.members:
                            server.add_player(member)
                        matches.extend([(member, server) for member in entity.members])
                        assigned_entities.append(('party', entity))
                        assigned_party_ids.add(entity.id)
                        self.parties_matched += 1
                        self.party_members_matched += entity.size
                        self.batched_assignments += entity.size
                    else:
                        break

            self.servers_created += 1
            # Track creation timestamp for cooldown
            self.last_created_at[combo_key] = current_time

            # Remove assigned entities
            for entity_type, entity in assigned_entities:
                if entity_type == 'solo':
                    if entity in self.searching_players:
                        self.searching_players.remove(entity)
                    elif entity in self.finished_game_players:
                        self.finished_game_players.remove(entity)
                else:
                    self.searching_parties.remove(entity)

        return matches

    def match_players(self) -> Dict[str, List]:
        """
        Run the matchmaking algorithm.

        Returns a dictionary with match results:
        - 'finished_game_matches': List of (finished_player, searching_player, server) tuples
        - 'regular_matches': List of (player, server) tuples
        """
        # First priority: Match players from finished games with searching players
        finished_game_matches = self._try_match_players_from_finished_games()

        # Second priority: Match remaining searching players and unmatched finished game players
        regular_matches = self._match_remaining_players()

        return {
            'finished_game_matches': finished_game_matches,
            'regular_matches': regular_matches
        }

    def get_server_stats(self) -> Dict[str, float]:
        """Get statistics about current servers."""
        if not self.servers:
            return {
                'total_servers': 0,
                'average_fill_rate': 0.0,
                'min_fill_rate': 0.0,
                'max_fill_rate': 0.0,
                'median_fill_rate': 0.0,
                'total_players': 0,
                'average_wait_time': 0.0
            }

        fill_rates = [server.fill_rate for server in self.servers]
        sorted_fill_rates = sorted(fill_rates)

        total_players = sum(server.current_player_count for server in self.servers)
        average_fill_rate = sum(fill_rates) / len(self.servers)
        min_fill_rate = sorted_fill_rates[0]
        max_fill_rate = sorted_fill_rates[-1]
        median_fill_rate = sorted_fill_rates[len(sorted_fill_rates) // 2]

        # Calculate average wait time for players in queue
        current_time = time.time()
        all_wait_times = []

        # Solo players waiting
        for player in self.searching_players + self.finished_game_players:
            wait_time = current_time - self.arrival_times.get(player.id, current_time)
            all_wait_times.append(wait_time)

        # Parties waiting
        for party in self.searching_parties:
            wait_time = current_time - self.arrival_times.get(party.id, current_time)
            all_wait_times.append(wait_time)

        average_wait_time = sum(all_wait_times) / len(all_wait_times) if all_wait_times else 0.0

        return {
            'total_servers': len(self.servers),
            'average_fill_rate': average_fill_rate,
            'min_fill_rate': min_fill_rate,
            'max_fill_rate': max_fill_rate,
            'median_fill_rate': median_fill_rate,
            'total_players': total_players,
            'average_wait_time': average_wait_time,
            'servers_created': self.servers_created,
            'held_creations': self.held_creations,
            'batched_assignments': self.batched_assignments,
            'assignments_to_endgame': self.assignments_to_endgame,
            'parties_matched': self.parties_matched,
            'party_members_matched': self.party_members_matched,
            'abandoned_players': self.abandoned_players,
            'abandoned_parties': self.abandoned_parties
        }

    def remove_server(self, server: Server) -> None:
        """Remove a server (when game ends)."""
        try:
            self.servers.remove(server)
        except ValueError:
            pass  # Server not found, ignore
