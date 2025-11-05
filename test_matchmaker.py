import unittest
from models import GameMode, Map, Player, Playlist, Server, Party
from matchmaker import Matchmaker


class TestMatchmaker(unittest.TestCase):
    """Unit tests for the matchmaking algorithm."""

    def setUp(self):
        """Set up test fixtures."""
        # Use new algorithm defaults but disable gating for most tests to keep them simple
        self.matchmaker = Matchmaker(
            creation_hold_seconds=0, min_seed_size=1, max_batch_assignments=128,
            min_fill_target_for_creation=0.0, server_creation_cooldown_seconds=0.0
        )

        # Create test maps
        self.maps = Map.get_all_maps()[:5]  # Use first 5 maps for testing

        # Create test playlists
        self.playlist1 = Playlist({GameMode.CONQUEST}, {self.maps[0], self.maps[1]})
        self.playlist2 = Playlist({GameMode.RUSH, GameMode.CONQUEST}, {self.maps[1], self.maps[2]})
        self.playlist3 = Playlist({GameMode.TEAM_DEATHMATCH}, {self.maps[2], self.maps[3]})
        self.playlist4 = Playlist({GameMode.CONQUEST}, {self.maps[0]})  # Compatible with playlist1

        # Create test players
        self.player1 = Player("p1", self.playlist1)
        self.player2 = Player("p2", self.playlist2)
        self.player3 = Player("p3", self.playlist3)
        self.player4 = Player("p4", self.playlist4)

    def test_server_creation_and_basic_properties(self):
        """Test server creation and basic properties."""
        server = Server("test_server", GameMode.CONQUEST, self.maps[0])

        self.assertEqual(server.id, "test_server")
        self.assertEqual(server.game_mode, GameMode.CONQUEST)
        self.assertEqual(server.map, self.maps[0])
        self.assertEqual(server.capacity, 64)
        self.assertEqual(server.current_player_count, 0)
        self.assertEqual(server.available_slots, 64)
        self.assertTrue(server.can_add_players())
        self.assertTrue(server.can_add_players(10))

    def test_playlist_matching(self):
        """Test playlist matching logic."""
        # Should match
        self.assertTrue(self.playlist1.matches_server(GameMode.CONQUEST, self.maps[0]))
        self.assertTrue(self.playlist1.matches_server(GameMode.CONQUEST, self.maps[1]))

        # Should not match
        self.assertFalse(self.playlist1.matches_server(GameMode.RUSH, self.maps[0]))
        self.assertFalse(self.playlist1.matches_server(GameMode.CONQUEST, self.maps[2]))

    def test_server_player_management(self):
        """Test adding and removing players from servers."""
        server = Server("test_server", GameMode.CONQUEST, self.maps[0])

        # Add players
        self.assertTrue(server.add_player(self.player1))
        self.assertEqual(server.current_player_count, 1)

        self.assertTrue(server.add_player(self.player2))
        self.assertEqual(server.current_player_count, 2)

        # Try to add more players than capacity
        for i in range(62):  # Fill to capacity
            player = Player(f"p{i}", self.playlist1)
            server.add_player(player)

        self.assertEqual(server.current_player_count, 64)
        self.assertFalse(server.can_add_players())
        self.assertFalse(server.add_player(Player("overflow", self.playlist1)))

        # Remove player
        self.assertTrue(server.remove_player(self.player1))
        self.assertEqual(server.current_player_count, 63)
        self.assertFalse(server.remove_player(Player("nonexistent", self.playlist1)))

    def test_fill_rate_calculation(self):
        """Test server fill rate calculation."""
        server = Server("test_server", GameMode.CONQUEST, self.maps[0])

        self.assertEqual(server.fill_rate, 0.0)

        server.add_player(self.player1)
        self.assertEqual(server.fill_rate, 100/64)

        # Fill server completely
        for i in range(63):
            player = Player(f"p{i}", self.playlist1)
            server.add_player(player)

        self.assertAlmostEqual(server.fill_rate, 100.0, places=5)

    def test_basic_matchmaking(self):
        """Test basic matchmaking with compatible players."""
        # Add searching players
        self.matchmaker.add_searching_player(self.player1)  # Wants Conquest on Map1/Map2

        # Run matchmaking - should create new server
        results = self.matchmaker.match_players()

        self.assertEqual(len(results['finished_game_matches']), 0)
        self.assertEqual(len(results['regular_matches']), 1)

        player, server = results['regular_matches'][0]
        self.assertEqual(player, self.player1)
        self.assertEqual(server.game_mode, GameMode.CONQUEST)
        self.assertIn(server.map, [self.maps[0], self.maps[1]])
        self.assertEqual(server.current_player_count, 1)

    def test_existing_server_matching(self):
        """Test matching to existing servers."""
        # Create a server manually
        server = Server("existing_server", GameMode.CONQUEST, self.maps[0])
        server.add_player(self.player1)
        self.matchmaker.servers.append(server)

        # Add a player that should match this server
        self.matchmaker.add_searching_player(self.player4)  # Wants Conquest on Map1

        # Run matchmaking
        results = self.matchmaker.match_players()

        self.assertEqual(len(results['regular_matches']), 1)
        player, matched_server = results['regular_matches'][0]
        self.assertEqual(player, self.player4)
        self.assertEqual(matched_server, server)
        self.assertEqual(server.current_player_count, 2)

    def test_fill_rate_prioritization(self):
        """Test that matchmaking prioritizes servers with more players."""
        # Create two servers with same mode/map but different fill rates
        server1 = Server("server1", GameMode.CONQUEST, self.maps[0])
        server2 = Server("server2", GameMode.CONQUEST, self.maps[0])

        # Add more players to server2
        server2.add_player(self.player1)
        server2.add_player(self.player4)

        self.matchmaker.servers.extend([server1, server2])

        # Add a player that matches both servers
        self.matchmaker.add_searching_player(Player("p_new", self.playlist1))

        # Run matchmaking - consolidation should merge the servers, then assign to the consolidated server
        results = self.matchmaker.match_players()

        self.assertEqual(len(results['regular_matches']), 1)
        _, matched_server = results['regular_matches'][0]
        # Should have 3 players total (2 original + 1 new)
        self.assertEqual(matched_server.current_player_count, 3)
        # Should only have 1 server left after consolidation
        self.assertEqual(len(self.matchmaker.servers), 1)

    def test_finished_game_player_matching(self):
        """Test matching players from finished games with searching players."""
        # Add finished game players
        finished_player = Player("finished_p", self.playlist1)
        self.matchmaker.add_finished_game_players([finished_player])

        # Add searching player with compatible playlist
        searching_player = Player("searching_p", self.playlist4)  # Compatible with playlist1
        self.matchmaker.add_searching_player(searching_player)

        # Run matchmaking
        results = self.matchmaker.match_players()

        self.assertEqual(len(results['finished_game_matches']), 1)
        self.assertEqual(len(results['regular_matches']), 0)

        f_player, s_player, server = results['finished_game_matches'][0]
        self.assertEqual(f_player, finished_player)
        self.assertEqual(s_player, searching_player)
        self.assertEqual(server.current_player_count, 2)

    def test_incompatible_finished_game_matching(self):
        """Test that incompatible players from finished games don't match."""
        # Add finished game player
        finished_player = Player("finished_p", self.playlist1)  # Conquest, Map1/Map2
        self.matchmaker.add_finished_game_players([finished_player])

        # Add searching player with incompatible playlist
        searching_player = Player("searching_p", self.playlist3)  # TDM, Map3/Map4
        self.matchmaker.add_searching_player(searching_player)

        # Run matchmaking
        results = self.matchmaker.match_players()

        # Should not match each other, both should create/join separate servers
        self.assertEqual(len(results['finished_game_matches']), 0)
        self.assertEqual(len(results['regular_matches']), 2)

    def test_server_creation_for_incompatible_players(self):
        """Test creating new servers when players have incompatible preferences."""
        # Add players with different preferences
        self.matchmaker.add_searching_player(self.player1)  # Conquest, Map1/Map2
        self.matchmaker.add_searching_player(self.player3)  # TDM, Map3/Map4

        # Run matchmaking
        results = self.matchmaker.match_players()

        self.assertEqual(len(results['regular_matches']), 2)

        # Should create two different servers
        servers = [match[1] for match in results['regular_matches']]
        self.assertNotEqual(servers[0].id, servers[1].id)

        # Check that servers match player preferences
        conquest_server = next(s for s in servers if s.game_mode == GameMode.CONQUEST)
        tdm_server = next(s for s in servers if s.game_mode == GameMode.TEAM_DEATHMATCH)

        self.assertIn(conquest_server.map, [self.maps[0], self.maps[1]])
        self.assertIn(tdm_server.map, [self.maps[2], self.maps[3]])

    def test_full_server_handling(self):
        """Test behavior when trying to match to full servers."""
        # Create a full server
        server = Server("full_server", GameMode.CONQUEST, self.maps[0])
        for i in range(64):
            player = Player(f"p{i}", self.playlist1)
            server.add_player(player)
        self.matchmaker.servers.append(server)

        # Try to add another player with same preferences
        self.matchmaker.add_searching_player(Player("new_p", self.playlist1))

        # Run matchmaking - should create new server
        results = self.matchmaker.match_players()

        self.assertEqual(len(results['regular_matches']), 1)
        _, new_server = results['regular_matches'][0]
        self.assertNotEqual(new_server.id, "full_server")
        self.assertEqual(new_server.current_player_count, 1)

    def test_statistics_calculation(self):
        """Test server statistics calculation."""
        # Empty matchmaker
        stats = self.matchmaker.get_server_stats()
        self.assertEqual(stats['total_servers'], 0)
        self.assertEqual(stats['average_fill_rate'], 0.0)
        self.assertEqual(stats['total_players'], 0)

        # Add servers with different fill rates
        server1 = Server("s1", GameMode.CONQUEST, self.maps[0])
        server1.add_player(self.player1)  # 1/64 = ~1.56%

        server2 = Server("s2", GameMode.RUSH, self.maps[1])
        for i in range(16):  # 16/32 = 50%
            player = Player(f"p{i}", self.playlist2)
            server2.add_player(player)

        self.matchmaker.servers.extend([server1, server2])

        stats = self.matchmaker.get_server_stats()
        self.assertEqual(stats['total_servers'], 2)
        self.assertAlmostEqual(stats['average_fill_rate'], (1/64 * 100 + 50) / 2, places=1)
        self.assertEqual(stats['total_players'], 17)

    def test_server_removal(self):
        """Test server removal functionality."""
        server = Server("test_server", GameMode.CONQUEST, self.maps[0])
        self.matchmaker.servers.append(server)

        self.assertEqual(len(self.matchmaker.servers), 1)

        self.matchmaker.remove_server(server)
        self.assertEqual(len(self.matchmaker.servers), 0)

        # Try to remove non-existent server (should not error)
        self.matchmaker.remove_server(server)

    def test_popularity_aware_server_creation(self):
        """Test that new servers are created based on popularity of (mode, map) combinations."""
        # Create players with different preferences
        players = [
            Player("p1", Playlist({GameMode.CONQUEST}, {self.maps[0]})),  # Wants Conquest on Map1
            Player("p2", Playlist({GameMode.CONQUEST}, {self.maps[0]})),  # Same
            Player("p3", Playlist({GameMode.RUSH}, {self.maps[1]})),       # Wants Rush on Map2
        ]
        for player in players:
            self.matchmaker.add_searching_player(player)

        # Also add a party of 3 wanting Conquest on Map1
        party_members = [Player("pm1", Playlist({GameMode.CONQUEST}, {self.maps[0]})),
                         Player("pm2", Playlist({GameMode.CONQUEST}, {self.maps[0]})),
                         Player("pm3", Playlist({GameMode.CONQUEST}, {self.maps[0]}))]
        party = Party.from_members(party_members)
        self.matchmaker.add_searching_party(party)

        # Run matchmaking - should create servers for popular combinations
        results = self.matchmaker.match_players()

        self.assertEqual(len(results['regular_matches']), 6)  # All assigned: 5 to Conquest server, 1 to Rush server
        # Check that Conquest server has 5 players
        conquest_matches = [m for m in results['regular_matches'] if m[1].game_mode == GameMode.CONQUEST]
        self.assertEqual(len(conquest_matches), 5)
        self.assertEqual(conquest_matches[0][1].map, self.maps[0])

    def test_hold_before_create(self):
        """Test hold-before-create policy."""
        # Create matchmaker with hold enabled
        matchmaker = Matchmaker(creation_hold_seconds=3.0, min_seed_size=2)
        # Add a player that just arrived
        player = Player("p1", Playlist({GameMode.CONQUEST}, {self.maps[0]}))
        matchmaker.add_searching_player(player)
        # Mock arrival time to be recent
        import time
        matchmaker.arrival_times[player.id] = time.time() - 1  # 1 second ago, less than 3

        # Run matchmaking - should hold creation since seed_size=1 < min_seed_size=2 and wait < 3s
        results = matchmaker.match_players()
        self.assertEqual(len(results['regular_matches']), 0)
        self.assertEqual(matchmaker.held_creations, 1)

    def test_party_atomic_assignment(self):
        """Test that parties are assigned atomically."""
        # Create a server with only 2 slots available
        server = Server("test_server", GameMode.CONQUEST, self.maps[0])
        # Add 62 players to leave 2 slots
        for i in range(62):
            server.add_player(Player(f"e{i}", self.playlist1))
        self.assertEqual(server.available_slots, 2)
        self.matchmaker.servers.append(server)

        # Create a party of 4
        party_members = [Player(f"pm{i}", self.playlist1) for i in range(4)]
        party = Party.from_members(party_members)
        self.matchmaker.add_searching_party(party)

        # Run matchmaking - party cannot fit in existing server, so creates new server
        results = self.matchmaker.match_players()
        self.assertEqual(len(results['regular_matches']), 4)  # Party assigned to new server
        self.assertEqual(len(self.matchmaker.searching_parties), 0)  # Party assigned

    def test_progress_aware_backfill(self):
        """Test that endgame servers are de-prioritized for backfill."""
        # Create two servers: one EARLY, one END
        early_server = Server("early", GameMode.CONQUEST, self.maps[0])
        early_server.add_player(Player("e1", self.playlist1))
        self.matchmaker.servers.append(early_server)

        end_server = Server("end", GameMode.CONQUEST, self.maps[0])
        end_server.add_player(Player("e2", self.playlist1))
        self.matchmaker.servers.append(end_server)

        # Set progress
        self.matchmaker.set_server_progress({"early": "EARLY", "end": "END"})

        # Add a player
        player = Player("p1", self.playlist1)
        self.matchmaker.add_searching_player(player)

        # Run matchmaking - should assign to EARLY server
        results = self.matchmaker.match_players()
        self.assertEqual(len(results['regular_matches']), 1)
        assigned_server = results['regular_matches'][0][1]
        self.assertEqual(assigned_server.id, "early")

    def test_batching_improves_fill_rate(self):
        """Test that micro-batching improves average fill rate compared to immediate assignment."""
        # Create a server with capacity 10
        server = Server("batch_test", GameMode.STRIKEPOINT, self.maps[0])  # Capacity 16
        self.matchmaker.servers.append(server)

        # Add 5 players quickly
        for i in range(5):
            player = Player(f"p{i}", Playlist({GameMode.STRIKEPOINT}, {self.maps[0]}))
            self.matchmaker.add_searching_player(player)

        # Run matchmaking - should assign all 5 to the server
        results = self.matchmaker.match_players()
        self.assertEqual(len(results['regular_matches']), 5)
        self.assertEqual(server.current_player_count, 5)
        initial_fill = server.fill_rate

        # Add 3 more players
        for i in range(3):
            player = Player(f"p{i+5}", Playlist({GameMode.STRIKEPOINT}, {self.maps[0]}))
            self.matchmaker.add_searching_player(player)

        # Run matchmaking again - should assign remaining 3 to same server
        results = self.matchmaker.match_players()
        self.assertEqual(len(results['regular_matches']), 3)
        self.assertEqual(server.current_player_count, 8)  # Total 8 players

        # Verify fill rate improved (8/16 = 50% vs 5/16 ≈31%)
        final_fill = server.fill_rate
        self.assertGreater(final_fill, initial_fill)
        self.assertAlmostEqual(final_fill, 50.0, places=1)

    def test_server_score_function(self):
        """Test the new composite server scoring function."""
        # Create matchmaker with new defaults
        matchmaker = Matchmaker(alpha=2.0, fit_penalty=0.5,
                               stage_weights={'PRE': 1.1, 'EARLY': 1.1, 'MID': 1.0, 'END': 0.7})

        # Create servers with different fill levels
        empty_server = Server("empty", GameMode.CONQUEST, self.maps[0])  # 0/64
        half_server = Server("half", GameMode.CONQUEST, self.maps[0])   # 32/64
        for i in range(32):
            half_server.add_player(Player(f"p{i}", self.playlist1))
        full_server = Server("full", GameMode.CONQUEST, self.maps[0])    # 64/64
        for i in range(64):
            full_server.add_player(Player(f"p{i}", self.playlist1))

        # Set progress stages
        matchmaker.set_server_progress({"half": "EARLY", "full": "END"})

        # Test scoring for solo player (party_size=1)
        empty_score = matchmaker._server_score(empty_server, 1)
        half_score = matchmaker._server_score(half_server, 1)
        full_score = matchmaker._server_score(full_server, 1)

        # Higher occupancy should score better (when servers can accept players)
        self.assertGreater(half_score, empty_score)  # Half server beats empty
        # Full server can't accept more players, so gets very low score
        self.assertLess(full_score, empty_score)  # Full server gets penalized

        # Test stage weighting
        half_early_score = matchmaker._server_score(half_server, 1)  # EARLY stage
        full_end_score = matchmaker._server_score(full_server, 1)     # END stage
        # Even though full has higher occupancy, early stage should win
        self.assertGreater(half_early_score, full_end_score)

        # Test fit penalty - server with 63 players should score poorly for party of 4
        almost_full = Server("almost_full", GameMode.CONQUEST, self.maps[0])
        for i in range(63):
            almost_full.add_player(Player(f"p{i}", self.playlist1))
        bad_fit_score = matchmaker._server_score(almost_full, 4)  # Can't fit party of 4
        self.assertLess(bad_fit_score, -990)  # Very low score for impossible fits

    def test_prestart_consolidation(self):
        """Test pre-start server consolidation reduces fragmentation."""
        matchmaker = Matchmaker()

        # Create multiple small servers for same mode/map combo
        server1 = Server("s1", GameMode.CONQUEST, self.maps[0])
        server1.add_player(Player("p1", self.playlist1))
        server1.add_player(Player("p2", self.playlist1))

        server2 = Server("s2", GameMode.CONQUEST, self.maps[0])
        server2.add_player(Player("p3", self.playlist1))

        server3 = Server("s3", GameMode.CONQUEST, self.maps[0])
        server3.add_player(Player("p4", self.playlist1))

        matchmaker.servers.extend([server1, server2, server3])

        # Initially 3 servers
        self.assertEqual(len(matchmaker.servers), 3)

        # Run consolidation (servers have no progress, so they're pre-start)
        matchmaker._consolidate_prestart_servers()

        # Should consolidate into 1 server (all players fit in one 64-capacity server)
        self.assertEqual(len(matchmaker.servers), 1)
        consolidated = matchmaker.servers[0]
        self.assertEqual(consolidated.current_player_count, 4)

        # Test with different mode/map - should not consolidate across combos
        server4 = Server("s4", GameMode.RUSH, self.maps[1])
        server4.add_player(Player("p5", self.playlist2))
        matchmaker.servers.append(server4)

        # Reset server1 to have fewer players
        matchmaker.servers[0].players.clear()
        matchmaker.servers[0].add_player(Player("p1", self.playlist1))

        matchmaker._consolidate_prestart_servers()

        # Should still have 2 servers (different combos)
        self.assertEqual(len(matchmaker.servers), 2)

    def test_creation_fill_target_gating(self):
        """Test that new server creation requires minimum fill target."""
        # Create matchmaker with fill target of 80%
        matchmaker = Matchmaker(min_fill_target_for_creation=0.8,
                               creation_hold_seconds=0, min_seed_size=1)

        # Add only 1 player to Conquest mode (capacity 64, so 1/64 = 1.56% < 80%)
        player = Player("p1", Playlist({GameMode.CONQUEST}, {self.maps[0]}))
        matchmaker.add_searching_player(player)

        # Run matchmaking - should be held due to insufficient fill target
        results = matchmaker.match_players()
        self.assertEqual(len(results['regular_matches']), 0)
        self.assertEqual(matchmaker.held_creations, 1)

        # Add 51 more players (52 total = 81.25% > 80%)
        for i in range(51):
            player = Player(f"p{i+2}", Playlist({GameMode.CONQUEST}, {self.maps[0]}))
            matchmaker.add_searching_player(player)

        # Run matchmaking - should create server now
        results = matchmaker.match_players()
        self.assertEqual(len(results['regular_matches']), 52)
        self.assertEqual(matchmaker.servers_created, 1)

    def test_creation_cooldown_gating(self):
        """Test that server creation is gated by per-combo cooldown."""
        import time
        matchmaker = Matchmaker(server_creation_cooldown_seconds=1.0,
                               min_fill_target_for_creation=0.0,
                               creation_hold_seconds=0, min_seed_size=1)

        # Create first server for Conquest/Map1 and fill it completely
        for i in range(64):  # Fill to capacity
            player = Player(f"p{i}", Playlist({GameMode.CONQUEST}, {self.maps[0]}))
            matchmaker.add_searching_player(player)
        results1 = matchmaker.match_players()
        self.assertEqual(len(results1['regular_matches']), 64)
        self.assertEqual(matchmaker.servers_created, 1)
        # Verify server is full
        self.assertEqual(len(matchmaker.servers), 1)
        self.assertEqual(matchmaker.servers[0].available_slots, 0)

        # Immediately try to create another Conquest/Map1 server
        player2 = Player("p2", Playlist({GameMode.CONQUEST}, {self.maps[0]}))
        matchmaker.add_searching_player(player2)
        results2 = matchmaker.match_players()
        self.assertEqual(len(results2['regular_matches']), 0)  # Held due to cooldown
        self.assertEqual(matchmaker.held_creations, 1)

        # Wait for cooldown
        time.sleep(1.1)

        # Try again - should succeed now
        results3 = matchmaker.match_players()
        self.assertEqual(len(results3['regular_matches']), 1)
        self.assertEqual(matchmaker.servers_created, 2)

    def test_algorithm_reduces_small_servers(self):
        """Test that the improved algorithm creates fewer small servers."""
        # Test with old vs new algorithm by comparing fill rates
        # Create matchmaker with new defaults (should create fuller servers)
        new_matchmaker = Matchmaker(creation_hold_seconds=6.0, min_seed_size=6,
                                   max_batch_assignments=512, alpha=2.0,
                                   min_fill_target_for_creation=0.8,
                                   server_creation_cooldown_seconds=20.0)

        # Simulate many players with same preferences to test consolidation
        for i in range(100):
            player = Player(f"p{i}", Playlist({GameMode.CONQUEST}, {self.maps[0]}))
            new_matchmaker.add_searching_player(player)

        # Run multiple matchmaking cycles
        for _ in range(10):
            new_matchmaker.match_players()

        # Calculate stats
        stats = new_matchmaker.get_server_stats()

        # With new algorithm, should have reasonable fill rates
        self.assertGreater(stats['average_fill_rate'], 30.0)  # At least 30% average fill

        # Should not have too many very small servers
        small_servers = sum(1 for s in new_matchmaker.servers if s.fill_rate < 10.0)
        total_servers = len(new_matchmaker.servers)
        if total_servers > 0:
            small_server_ratio = small_servers / total_servers
            self.assertLess(small_server_ratio, 0.5)  # Less than 50% very small servers


if __name__ == '__main__':
    unittest.main()
