import time
import random
import threading
import csv
import math
import traceback
from typing import Dict, List, Any, Optional, Tuple, Set
from models import Player, GameMode, Map, Playlist, Party
from matchmaker import Matchmaker


class Simulator:
    """Real-time matchmaking simulator that runs for 2 minutes."""

    def __init__(self,
                 player_generation_interval: float = 0.5,  # seconds
                 matchmaking_interval: float = 1.0,       # seconds
                 game_duration_range: tuple = (30, 120),  # seconds
                 early_cutoff: float = 0.33,
                 mid_cutoff: float = 0.66,
                 disallow_endgame_backfill: bool = False,
                 endgame_backfill_weight: float = 0.1,
                 endgame_party_backfill_weight: float = 0.05,
                 creation_hold_seconds: float = 6.0,
                 min_seed_size: int = 6,
                 max_batch_assignments: int = 512,
                 party_max_size: int = 4,
                 party_probability: float = 0.25,
                 party_size_range: tuple = (2, 4),
                 csv_timeseries_path: Optional[str] = None,
                 csv_final_path: Optional[str] = None,
                 time_factor: float = 1.0,
                 patience_mean_virtual: float = 30.0,
                 midgame_quit_mean_virtual: float = 180.0,
                 region_name: str = 'NA',
                 avg_concurrent: float = 1000.0,
                 prime_peak_mult: float = 1.5,
                 leave_scale_start: float = 0.7,
                 leave_scale_end: float = 1.3,
                 mode_bias_preset: str = 'balanced'):
        self.matchmaker = Matchmaker(
            early_cutoff=early_cutoff,
            mid_cutoff=mid_cutoff,
            disallow_endgame_backfill=disallow_endgame_backfill,
            endgame_backfill_weight=endgame_backfill_weight,
            endgame_party_backfill_weight=endgame_party_backfill_weight,
            creation_hold_seconds=creation_hold_seconds,
            min_seed_size=min_seed_size,
            max_batch_assignments=max_batch_assignments,
            party_max_size=party_max_size,
            party_probability=party_probability,
            party_size_range=party_size_range,
            patience_mean_virtual=patience_mean_virtual,
            time_factor=time_factor,
            region_name=region_name,
            leave_scale_start=leave_scale_start,
            leave_scale_end=leave_scale_end
        )
        self.player_generation_interval = player_generation_interval
        self.matchmaking_interval = matchmaking_interval
        self.game_duration_range = game_duration_range
        self.csv_timeseries_path = csv_timeseries_path
        self.csv_final_path = csv_final_path
        self.time_factor = time_factor
        self.patience_mean_virtual = patience_mean_virtual
        self.midgame_quit_mean_virtual = midgame_quit_mean_virtual
        self.region_name = region_name
        self.avg_concurrent = avg_concurrent
        self.prime_peak_mult = prime_peak_mult
        self.leave_scale_start = leave_scale_start
        self.leave_scale_end = leave_scale_end
        self.mode_bias_preset = mode_bias_preset
        self.mode_bias_weights = self._get_mode_bias_weights(mode_bias_preset)

        # Set leave scale function for matchmaker
        self.matchmaker.set_leave_scale_func(self._leave_scale)

        # Statistics
        self.total_players_generated = 0
        self.total_matches_made = 0
        self.finished_game_rematches = 0
        self.midgame_quits = 0
        self.simulation_start_time = 0
        self.simulation_duration = 120  # 2 minutes in seconds

        # Active games tracking (server_id -> (start_time, end_time))
        self.active_games: Dict[str, Tuple[float, float]] = {}

        # Player ID counter
        self.player_id_counter = 0

        # Control flags
        self.running = False
        self.stop_event = threading.Event()

        # Thread health monitoring
        self.thread_exceptions: Dict[str, str] = {}
        self.thread_failed = threading.Event()
        self._thread_lock = threading.Lock()

        # CSV writers and file handles
        self.timeseries_writer = None
        self.timeseries_file = None
        self.final_writer = None
        self.final_file = None

    def _generate_player_id(self) -> str:
        """Generate a unique player ID."""
        self.player_id_counter += 1
        return f"player_{self.player_id_counter}"

    def _scaled_wait(self, seconds: float) -> bool:
        """Wait for the specified time, scaled by time_factor."""
        return self.stop_event.wait(seconds / max(self.time_factor, 1e-6))

    def _virtual_elapsed_s(self) -> float:
        """Get elapsed time in virtual seconds (scaled by time_factor)."""
        return (time.time() - self.simulation_start_time) * self.time_factor

    def _leave_scale(self, progress: float) -> float:
        """Get leave scale factor at given progress (0-1)."""
        return self.leave_scale_start + (self.leave_scale_end - self.leave_scale_start) * progress

    def _run_thread(self, name: str, target):
        """Wrapper for thread execution that captures exceptions."""
        try:
            target()
        except Exception:
            with self._thread_lock:
                self.thread_exceptions[name] = traceback.format_exc()
            self.thread_failed.set()
            self.stop_event.set()

    def _open_csv_writers(self):
        """Open CSV writers and write headers if files don't exist."""
        if self.csv_timeseries_path:
            self.timeseries_file = open(self.csv_timeseries_path, 'w', newline='')
            self.timeseries_writer = csv.writer(self.timeseries_file)
            self.timeseries_writer.writerow([
                'elapsed_s', 'total_players_generated', 'total_matches_made', 'finished_game_rematches',
                'total_servers', 'total_players', 'average_fill_rate', 'median_fill_rate', 'min_fill_rate', 'max_fill_rate',
                'average_wait_time', 'solo_queue', 'party_queue', 'party_members_waiting', 'active_games',
                'servers_created', 'held_creations', 'batched_assignments', 'assignments_to_endgame',
                'parties_matched', 'party_members_matched', 'queue_abandoned_players', 'queue_abandoned_parties', 'midgame_quits'
            ])

        if self.csv_final_path:
            self.final_file = open(self.csv_final_path, 'w', newline='')
            self.final_writer = csv.writer(self.final_file)
            self.final_writer.writerow([
                'simulation_duration', 'total_players_generated', 'total_matches_made', 'finished_game_rematches',
                'final_servers', 'final_average_fill_rate', 'final_median_fill_rate', 'final_min_fill_rate', 'final_max_fill_rate',
                'final_total_players', 'final_servers_created', 'final_held_creations', 'final_batched_assignments',
                'final_assignments_to_endgame', 'final_parties_matched', 'final_party_members_matched',
                'final_queue_abandoned_players', 'final_queue_abandoned_parties', 'final_midgame_quits'
            ])

    def _close_csv_writers(self):
        """Close CSV writers and flush files."""
        if self.timeseries_file:
            self.timeseries_file.close()
            self.timeseries_file = None
            self.timeseries_writer = None
        if self.final_file:
            self.final_file.close()
            self.final_file = None
            self.final_writer = None

    def _get_mode_bias_weights(self, preset: str) -> Dict[GameMode, float]:
        """Get mode bias weights for the given preset."""
        if preset == 'balanced':
            # All modes have equal weight
            return {mode: 1.0 for mode in GameMode}
        elif preset == 'conquest-heavy':
            return {
                GameMode.CONQUEST: 0.5,
                GameMode.RUSH: 0.2,
                GameMode.TEAM_DEATHMATCH: 0.15,
                GameMode.ESCALATION: 0.1,
                GameMode.STRIKEPOINT: 0.05
            }
        elif preset == 'tdm-heavy':
            return {
                GameMode.TEAM_DEATHMATCH: 0.5,
                GameMode.RUSH: 0.2,
                GameMode.CONQUEST: 0.15,
                GameMode.ESCALATION: 0.1,
                GameMode.STRIKEPOINT: 0.05
            }
        else:
            # Default to balanced
            return {mode: 1.0 for mode in GameMode}

    def _weighted_sample_modes(self, modes: List[GameMode], weights: Dict[GameMode, float], k: int) -> Set[GameMode]:
        """Sample k modes without replacement using weighted probabilities."""
        selected = []
        pool = list(modes)
        w = [weights.get(m, 1.0) for m in pool]
        
        for _ in range(min(k, len(pool))):
            total = sum(w)
            if total <= 0:
                idx = random.randrange(len(pool))
            else:
                r = random.random() * total
                cum = 0.0
                idx = 0
                for i, wi in enumerate(w):
                    cum += wi
                    if cum >= r:
                        idx = i
                        break
            selected.append(pool.pop(idx))
            w.pop(idx)
        
        return set(selected)

    def _generate_random_playlist(self) -> Playlist:
        """Generate a random playlist for a player."""
        all_modes = list(GameMode)
        all_maps = Map.get_all_maps()

        # Randomly select 1-3 game modes using weighted sampling
        num_modes = random.randint(1, min(3, len(all_modes)))
        selected_modes = self._weighted_sample_modes(all_modes, self.mode_bias_weights, num_modes)

        # Randomly select 1-5 maps
        num_maps = random.randint(1, min(5, len(all_maps)))
        selected_maps = set(random.sample(all_maps, num_maps))

        return Playlist(selected_modes, selected_maps)

    def _generate_new_player(self) -> Player:
        """Generate a new player with random preferences."""
        player_id = self._generate_player_id()
        playlist = self._generate_random_playlist()
        return Player(player_id, playlist, self.region_name)

    def _player_generation_thread(self):
        """Thread that generates new players at regular intervals."""
        import random
        import math

        # Base arrival rate (per virtual second) - avg_concurrent is total players to generate
        lambda_base = self.avg_concurrent / self.simulation_duration

        while not self.stop_event.is_set():
            # Calculate current progress and leave scale
            progress = self._virtual_elapsed_s() / self.simulation_duration
            leave_scale = self._leave_scale(progress)

            # Bell-shaped arrival rate (peaks in middle)
            k = max(0.0, min(self.prime_peak_mult - 1.0, 0.99))
            shape = 1.0 + k * math.cos(2 * math.pi * (progress - 0.5))
            lambda_t = lambda_base * shape

            # Expected arrivals in this interval (virtual time)
            delta_t_virtual = self.player_generation_interval * self.time_factor
            expected_arrivals = lambda_t * delta_t_virtual

            # Generate Poisson arrivals (using inverse transform sampling)
            num_arrivals = 0
            if expected_arrivals > 0:
                u = random.random()
                p = math.exp(-expected_arrivals)
                s = p
                while u > s:
                    num_arrivals += 1
                    p *= expected_arrivals / num_arrivals
                    s += p

            # Generate the players
            for _ in range(num_arrivals):
                if random.random() < self.matchmaker.party_probability:
                    # Generate a party
                    party_size = random.randint(self.matchmaker.party_size_range[0], min(self.matchmaker.party_size_range[1], self.matchmaker.party_max_size))
                    members = []
                    for _ in range(party_size):
                        player = self._generate_new_player()
                        members.append(player)
                        self.total_players_generated += 1
                    party = Party.from_members(members)
                    self.matchmaker.add_searching_party(party, leave_scale)
                else:
                    # Generate solo player
                    player = self._generate_new_player()
                    self.matchmaker.add_searching_player(player, leave_scale)
                    self.total_players_generated += 1

            # Wait for next generation interval
            if self._scaled_wait(self.player_generation_interval):
                break

    def _matchmaking_thread(self):
        """Thread that runs matchmaking at regular intervals."""
        while not self.stop_event.is_set():
            # Update server progress stages
            current_time = time.time()
            server_progress = {}
            for server_id, (start_time, end_time) in self.active_games.items():
                elapsed = current_time - start_time
                total = end_time - start_time
                if total > 0:
                    ratio = elapsed / total
                    if ratio < self.matchmaker.early_cutoff:
                        stage = 'EARLY'
                    elif ratio < self.matchmaker.mid_cutoff:
                        stage = 'MID'
                    else:
                        stage = 'END'
                else:
                    stage = 'UNKNOWN'
                server_progress[server_id] = stage
            self.matchmaker.set_server_progress(server_progress)

            # Run matchmaking
            match_results = self.matchmaker.match_players()

            # Update statistics
            finished_game_matches = match_results['finished_game_matches']
            regular_matches = match_results['regular_matches']

            self.finished_game_rematches += len(finished_game_matches)
            self.total_matches_made += len(finished_game_matches) + len(regular_matches)

            # Start games for newly matched servers (if they weren't already active)
            for _, _, server in finished_game_matches:
                if server.id not in self.active_games and server.current_player_count >= 2:  # Minimum players for a game
                    self._start_game(server)

            for _, server in regular_matches:
                if server.id not in self.active_games and server.current_player_count >= 2:
                    self._start_game(server)

            # Wait for next matchmaking interval
            if self._scaled_wait(self.matchmaking_interval):
                break

    def _start_game(self, server):
        """Start a game on the given server."""
        duration_virtual = random.uniform(self.game_duration_range[0], self.game_duration_range[1])
        start_time = time.time()
        end_time = start_time + duration_virtual / max(self.time_factor, 1e-6)
        self.active_games[server.id] = (start_time, end_time)

    def _game_completion_thread(self):
        """Thread that monitors and completes games."""
        import random
        last_quit_check = time.time()
        while not self.stop_event.is_set():
            current_time = time.time()
            completed_games = []

            # Check for completed games
            for server_id, (start_time, end_time) in self.active_games.items():
                if current_time >= end_time:
                    completed_games.append(server_id)

            # Process completed games
            for server_id in completed_games:
                self._complete_game(server_id)

            # Remove completed games
            for server_id in completed_games:
                del self.active_games[server_id]

            # Check for mid-game quits once per virtual second
            virtual_elapsed = current_time - last_quit_check
            if virtual_elapsed >= 1.0 / max(self.time_factor, 1e-6):
                # Calculate current progress and leave scale
                progress = self._virtual_elapsed_s() / self.simulation_duration
                leave_scale = self._leave_scale(progress)

                # Calculate quit probability per virtual second, scaled by leave rate
                p_quit = 1.0 - math.exp(-leave_scale / self.midgame_quit_mean_virtual)

                # Check each active server for quitting players
                for server_id in list(self.active_games.keys()):  # Copy keys to avoid modification during iteration
                    server = None
                    for s in self.matchmaker.servers:
                        if s.id == server_id:
                            server = s
                            break

                    if server:
                        # Check each player in the server
                        players_to_remove = []
                        for player in server.players:
                            if random.random() < p_quit:
                                players_to_remove.append(player)

                        # Remove quitting players
                        for player in players_to_remove:
                            server.remove_player(player)
                            self.midgame_quits += 1

                last_quit_check = current_time

            # Check every real second
            if self._scaled_wait(1.0):
                break

    def _complete_game(self, server_id: str):
        """Complete a game and return players to matchmaking."""
        # Find the server
        server = None
        for s in self.matchmaker.servers:
            if s.id == server_id:
                server = s
                break

        if server:
            # Get players from the finished game
            finished_players = server.players.copy()

            # Remove the server
            self.matchmaker.remove_server(server)

            # Add players back to matchmaking with their original playlists
            progress = self._virtual_elapsed_s() / self.simulation_duration
            leave_scale = self._leave_scale(progress)
            self.matchmaker.add_finished_game_players(finished_players, leave_scale)

    def _print_stats(self):
        """Print current simulation statistics."""
        elapsed = self._virtual_elapsed_s()
        server_stats = self.matchmaker.get_server_stats()

        # Calculate queue stats
        solo_queue = len(self.matchmaker.searching_players) + len(self.matchmaker.finished_game_players)
        party_queue = len(self.matchmaker.searching_parties)
        party_members = sum(party.size for party in self.matchmaker.searching_parties)

        print(f"\n{'='*60}")
        print(f" SIMULATION STATS (Elapsed: {elapsed:.1f}s) ")
        print(f"{'='*60}")

        # Player Generation & Matching
        print("\n📊 PLAYER ACTIVITY:")
        print(f"  Players generated:      {self.total_players_generated}")
        print(f"  Total matches made:     {self.total_matches_made}")
        print(f"  Rematches from games:   {self.finished_game_rematches}")

        # Server Utilization
        print("\n🏠 SERVER UTILIZATION:")
        print(f"  Active servers:         {server_stats['total_servers']}")
        print(f"  Total players in servers: {int(server_stats['total_players'])}")
        print(f"  Fill rates:")
        print(f"    - Average: {server_stats['average_fill_rate']:.1f}%")
        print(f"    - Median:  {server_stats['median_fill_rate']:.1f}%")
        print(f"    - Min:     {server_stats['min_fill_rate']:.1f}%")
        print(f"    - Max:     {server_stats['max_fill_rate']:.1f}%")

        # Queue Status
        print("\n⏳ MATCHMAKING QUEUES:")
        print(f"  Solos waiting:          {solo_queue}")
        print(f"  Parties waiting:        {party_queue} ({party_members} members)")

        # Algorithm Efficiency
        print("\n⚡ ALGORITHM PERFORMANCE:")
        print(f"  Active games:           {len(self.active_games)}")
        print(f"  Servers created:        {int(server_stats.get('servers_created', 0))}")
        print(f"  Held creations:         {int(server_stats.get('held_creations', 0))}")
        print(f"  Batched assignments:    {int(server_stats.get('batched_assignments', 0))}")
        print(f"  Assignments to endgame: {int(server_stats.get('assignments_to_endgame', 0))}")

        # Party Stats
        print("\n👥 PARTY STATISTICS:")
        print(f"  Parties matched:        {int(server_stats.get('parties_matched', 0))}")
        print(f"  Party members matched:  {int(server_stats.get('party_members_matched', 0))}")

        # Churn Stats
        print("\n💔 PLAYER CHURN:")
        print(f"  Queue abandons:")
        print(f"    - Players: {int(server_stats.get('abandoned_players', 0))}")
        print(f"    - Parties: {int(server_stats.get('abandoned_parties', 0))}")
        print(f"  Mid-game quits:         {self.midgame_quits}")

        print(f"{'='*60}")

        # Write to timeseries CSV if configured
        if self.timeseries_writer:
            self.timeseries_writer.writerow([
                elapsed,
                self.total_players_generated,
                self.total_matches_made,
                self.finished_game_rematches,
                server_stats['total_servers'],
                server_stats['total_players'],
                server_stats['average_fill_rate'],
                server_stats['median_fill_rate'],
                server_stats['min_fill_rate'],
                server_stats['max_fill_rate'],
                server_stats.get('average_wait_time', 0.0),
                solo_queue,
                party_queue,
                party_members,
                len(self.active_games),
                server_stats.get('servers_created', 0),
                server_stats.get('held_creations', 0),
                server_stats.get('batched_assignments', 0),
                server_stats.get('assignments_to_endgame', 0),
                server_stats.get('parties_matched', 0),
                server_stats.get('party_members_matched', 0),
                server_stats.get('abandoned_players', 0),
                server_stats.get('abandoned_parties', 0),
                self.midgame_quits
            ])

    def run_simulation(self) -> Dict[str, Any]:
        """
        Run the 2-minute simulation.

        Returns final statistics.
        """
        print("Starting BF6 Matchmaking Simulation (2 minutes)...")

        self.running = True
        self.simulation_start_time = time.time()
        self.stop_event.clear()

        # Open CSV writers
        self._open_csv_writers()

        # Start background threads with exception capture
        threads = [
            threading.Thread(target=self._run_thread, args=("player_generation", self._player_generation_thread), name="player_generation", daemon=False),
            threading.Thread(target=self._run_thread, args=("matchmaking", self._matchmaking_thread), name="matchmaking", daemon=False),
            threading.Thread(target=self._run_thread, args=("game_completion", self._game_completion_thread), name="game_completion", daemon=False)
        ]

        for thread in threads:
            thread.start()

        # Run for specified virtual duration, printing stats every 10 virtual seconds
        stats_interval_virtual = 10
        stats_interval_real = stats_interval_virtual / max(self.time_factor, 1e-6)
        next_stats_time = time.time() + stats_interval_real

        abort_reason = None
        try:
            while self._virtual_elapsed_s() < self.simulation_duration:
                # Check thread health
                if self.thread_failed.is_set() or any(not t.is_alive() for t in threads):
                    print("\n" + "="*60)
                    print("Thread failure detected. Aborting simulation.")
                    print("="*60)
                    if self.thread_exceptions:
                        for name, tb in self.thread_exceptions.items():
                            print(f"\n--- {name} thread crashed ---")
                            print(tb)
                    else:
                        dead_threads = [t.name for t in threads if not t.is_alive()]
                        print(f"\nThreads that died: {', '.join(dead_threads)}")
                    abort_reason = "Thread failure"
                    break

                current_time = time.time()

                if current_time >= next_stats_time:
                    self._print_stats()
                    next_stats_time = current_time + stats_interval_real

                self._scaled_wait(1)  # Check every second

            # Final stats (inside try block, before finally)
            final_server_stats = self.matchmaker.get_server_stats()
            final_stats = {
                'total_players_generated': self.total_players_generated,
                'total_matches_made': self.total_matches_made,
                'finished_game_rematches': self.finished_game_rematches,
                'final_servers': final_server_stats['total_servers'],
                'final_average_fill_rate': final_server_stats['average_fill_rate'],
                'final_median_fill_rate': final_server_stats['median_fill_rate'],
                'final_min_fill_rate': final_server_stats['min_fill_rate'],
                'final_max_fill_rate': final_server_stats['max_fill_rate'],
                'final_average_wait_time': final_server_stats.get('average_wait_time', 0.0),
                'final_total_players': final_server_stats['total_players'],
                'final_servers_created': final_server_stats.get('servers_created', 0),
                'final_held_creations': final_server_stats.get('held_creations', 0),
                'final_batched_assignments': final_server_stats.get('batched_assignments', 0),
                'final_assignments_to_endgame': final_server_stats.get('assignments_to_endgame', 0),
                'final_parties_matched': final_server_stats.get('parties_matched', 0),
                'final_party_members_matched': final_server_stats.get('party_members_matched', 0),
                'final_queue_abandoned_players': final_server_stats.get('abandoned_players', 0),
                'final_queue_abandoned_parties': final_server_stats.get('abandoned_parties', 0),
                'final_midgame_quits': self.midgame_quits,
                'simulation_duration': time.time() - self.simulation_start_time
            }
            if abort_reason:
                final_stats['abort_reason'] = abort_reason

            # Write final stats to CSV if configured (before closing writers)
            if self.final_writer:
                self.final_writer.writerow([
                    final_stats['simulation_duration'],
                    final_stats['total_players_generated'],
                    final_stats['total_matches_made'],
                    final_stats['finished_game_rematches'],
                    final_stats['final_servers'],
                    final_stats['final_average_fill_rate'],
                    final_stats['final_median_fill_rate'],
                    final_stats['final_min_fill_rate'],
                    final_stats['final_max_fill_rate'],
                    final_stats['final_total_players'],
                    final_stats['final_servers_created'],
                    final_stats['final_held_creations'],
                    final_stats['final_batched_assignments'],
                    final_stats['final_assignments_to_endgame'],
                    final_stats['final_parties_matched'],
                    final_stats['final_party_members_matched'],
                    final_stats['final_queue_abandoned_players'],
                    final_stats['final_queue_abandoned_parties'],
                    final_stats['final_midgame_quits']
                ])
                self.final_file.flush()  # Ensure data is written to disk

        except KeyboardInterrupt:
            print("\nSimulation interrupted by user.")
            final_stats = None
        finally:
            # Stop all threads
            self.stop_event.set()

            # Wait for threads to finish
            for thread in threads:
                thread.join(timeout=5)

            # Close CSV writers
            self._close_csv_writers()

            self.running = False

        # Handle interrupted simulation
        if final_stats is None:
            return {}

        # Print final results (including abort reason if applicable)
        print(f"\n{'='*60}")
        print(" FINAL SIMULATION RESULTS ")
        if abort_reason:
            print(f" (Aborted early: {abort_reason})")
        print(f"{'='*60}")

        # Simulation Overview
        print("\n⏰ SIMULATION OVERVIEW:")
        print(f"  Duration:               {final_stats['simulation_duration']:.1f} seconds")

        # Player Activity
        print("\n📊 PLAYER ACTIVITY:")
        print(f"  Players generated:      {final_stats['total_players_generated']}")
        print(f"  Total matches made:     {final_stats['total_matches_made']}")
        print(f"  Rematches from games:   {final_stats['finished_game_rematches']}")
        if final_stats['total_matches_made'] > 0:
            rematch_rate = (final_stats['finished_game_rematches'] / final_stats['total_matches_made']) * 100
            print(f"  Rematch efficiency:     {rematch_rate:.1f}%")

        # Final Server State
        print("\n🏠 FINAL SERVER STATE:")
        print(f"  Servers created:        {final_stats['final_servers']}")
        print(f"  Players in servers:     {int(final_stats['final_total_players'])}")
        print(f"  Fill rates:")
        print(f"    - Average: {final_stats['final_average_fill_rate']:.1f}%")
        print(f"    - Median:  {final_stats['final_median_fill_rate']:.1f}%")
        print(f"    - Min:     {final_stats['final_min_fill_rate']:.1f}%")
        print(f"    - Max:     {final_stats['final_max_fill_rate']:.1f}%")

        # Algorithm Performance
        print("\n⚡ ALGORITHM PERFORMANCE:")
        print(f"  Servers created:        {int(final_stats['final_servers_created'])}")
        print(f"  Held creations:         {int(final_stats['final_held_creations'])}")
        print(f"  Batched assignments:    {int(final_stats['final_batched_assignments'])}")
        print(f"  Assignments to endgame: {int(final_stats['final_assignments_to_endgame'])}")

        # Party Statistics
        print("\n👥 PARTY STATISTICS:")
        print(f"  Parties matched:        {int(final_stats['final_parties_matched'])}")
        print(f"  Party members matched:  {int(final_stats['final_party_members_matched'])}")

        # Churn Statistics
        print("\n💔 PLAYER CHURN:")
        print(f"  Queue abandons:")
        print(f"    - Players: {int(final_stats['final_queue_abandoned_players'])}")
        print(f"    - Parties: {int(final_stats['final_queue_abandoned_parties'])}")
        print(f"  Mid-game quits:         {int(final_stats['final_midgame_quits'])}")

        print(f"{'='*60}")

        return final_stats
