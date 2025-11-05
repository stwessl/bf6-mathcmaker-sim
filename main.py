#!/usr/bin/env python3
"""
BF6 Matchmaking Simulator - Main Entry Point

This script runs a 2-minute real-time simulation of the BF6 matchmaking system.
The simulator generates players with random playlists, matches them to servers,
and tracks statistics to maximize server fill rates.
"""

import sys
import argparse
from simulator import Simulator

# Optional plotting dependency
try:
    from plotting import plot_timeseries, DEPENDENCIES_AVAILABLE
    PLOTTING_AVAILABLE = True
except ImportError:
    PLOTTING_AVAILABLE = False
    DEPENDENCIES_AVAILABLE = False


def main():
    """Main entry point for the matchmaking simulator."""
    parser = argparse.ArgumentParser(
        description="BF6 Matchmaking Simulator",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python main.py                    # Run with default settings
  python main.py --fast             # Run faster simulation (shorter intervals)
  python main.py --slow             # Run slower simulation (longer intervals)
  python main.py --duration 60      # Run for 1 minute instead of 2
        """
    )

    parser.add_argument(
        '--duration',
        type=int,
        default=120,
        help='Simulation duration in seconds (default: 120)'
    )

    parser.add_argument(
        '--player-interval',
        type=float,
        default=0.5,
        help='Interval between player generation in seconds (default: 0.5)'
    )

    parser.add_argument(
        '--matchmaking-interval',
        type=float,
        default=1.0,
        help='Interval between matchmaking runs in seconds (default: 1.0)'
    )

    parser.add_argument(
        '--fast',
        action='store_true',
        help='Use faster simulation settings (0.1s player interval, 0.5s matchmaking)'
    )

    parser.add_argument(
        '--slow',
        action='store_true',
        help='Use slower simulation settings (2.0s player interval, 3.0s matchmaking)'
    )

    parser.add_argument(
        '--csv-timeseries',
        type=str,
        help='Path to write periodic stats CSV (optional)'
    )

    parser.add_argument(
        '--csv-final',
        type=str,
        help='Path to write final summary CSV (optional)'
    )

    parser.add_argument(
        '--plot',
        action='store_true',
        help='Generate PNG plots from timeseries CSV data after simulation'
    )

    parser.add_argument(
        '--plot-dir',
        type=str,
        help='Directory to save plot PNGs (default: derived from timeseries CSV path)'
    )

    parser.add_argument(
        '--time-factor',
        type=float,
        default=1.0,
        help='Time acceleration factor (default: 1.0, higher values speed up simulation)'
    )

    parser.add_argument(
        '--patience-mean',
        type=float,
        default=30.0,
        help='Mean patience time in virtual seconds for queue abandonment (default: 30.0)'
    )

    parser.add_argument(
        '--midgame-quit-mean',
        type=float,
        default=180.0,
        help='Mean time in virtual seconds for mid-game quitting (default: 180.0)'
    )

    parser.add_argument(
        '--region-name',
        type=str,
        default='NA',
        help='Region name for the simulation (default: NA)'
    )

    parser.add_argument(
        '--avg-concurrent',
        type=float,
        required=True,
        help='Total players to generate during simulation (REQUIRED)'
    )

    parser.add_argument(
        '--prime-peak-mult',
        type=float,
        default=1.5,
        help='Peak multiplier for bell-shaped arrivals vs mean (default: 1.5)'
    )

    parser.add_argument(
        '--leave-scale-start',
        type=float,
        default=0.7,
        help='Leave rate scale at simulation start (default: 0.7)'
    )

    parser.add_argument(
        '--leave-scale-end',
        type=float,
        default=1.3,
        help='Leave rate scale at simulation end (default: 1.3)'
    )

    parser.add_argument(
        '--mode-bias-preset',
        type=str,
        choices=['balanced', 'conquest-heavy', 'tdm-heavy'],
        default='balanced',
        help='Preset for game mode selection bias (default: balanced)'
    )

    args = parser.parse_args()

    # Apply preset configurations
    if args.fast:
        args.player_interval = 0.1
        args.matchmaking_interval = 0.5
    elif args.slow:
        args.player_interval = 2.0
        args.matchmaking_interval = 3.0

    print("BF6 Matchmaking Simulator")
    print("=" * 50)
    print(f"Simulation duration: {args.duration} seconds")
    print(f"Player generation interval: {args.player_interval} seconds")
    print(f"Matchmaking interval: {args.matchmaking_interval} seconds")
    print(f"Time acceleration factor: {args.time_factor}")
    print(f"Queue patience mean: {args.patience_mean} virtual seconds")
    print(f"Mid-game quit mean: {args.midgame_quit_mean} virtual seconds")
    print(f"Region: {args.region_name}")
    print(f"Total players to generate: {args.avg_concurrent}")
    print(f"Prime time peak multiplier: {args.prime_peak_mult}")
    print(f"Leave scale start/end: {args.leave_scale_start} -> {args.leave_scale_end}")
    print(f"Mode bias preset: {args.mode_bias_preset}")
    print()

    # Create and run simulator
    simulator = Simulator(
        player_generation_interval=args.player_interval,
        matchmaking_interval=args.matchmaking_interval,
        csv_timeseries_path=args.csv_timeseries,
        csv_final_path=args.csv_final,
        time_factor=args.time_factor,
        patience_mean_virtual=args.patience_mean,
        midgame_quit_mean_virtual=args.midgame_quit_mean,
        region_name=args.region_name,
        avg_concurrent=args.avg_concurrent,
        prime_peak_mult=args.prime_peak_mult,
        leave_scale_start=args.leave_scale_start,
        leave_scale_end=args.leave_scale_end,
        mode_bias_preset=args.mode_bias_preset
    )
    simulator.simulation_duration = args.duration

    try:
        final_stats = simulator.run_simulation()
        print("\nSimulation completed successfully!")

        # Generate plots if requested
        if args.plot:
            if not DEPENDENCIES_AVAILABLE:
                print("Warning: Plotting dependencies not available. Install pandas, matplotlib, and seaborn to enable plotting.")
            elif not args.csv_timeseries:
                print("Warning: --plot requires --csv-timeseries to be specified.")
            else:
                try:
                    print("Generating plots...")
                    plot_files = plot_timeseries(args.csv_timeseries, args.plot_dir)
                    print(f"Generated {len(plot_files)} plot files:")
                    for plot_file in plot_files:
                        print(f"  - {plot_file}")
                except Exception as e:
                    print(f"Error generating plots: {e}")

        # Print summary
        print(f"\n{'='*60}")
        print(" FINAL SIMULATION SUMMARY ")
        print(f"{'='*60}")

        # Simulation Overview
        print("\n⏰ SIMULATION OVERVIEW:")
        print(f"  Duration:               {final_stats['simulation_duration']:.1f} seconds")

        # Player Activity
        print("\n📊 PLAYER ACTIVITY:")
        print(f"  Players generated:      {final_stats['total_players_generated']}")
        print(f"  Total matches made:     {final_stats['total_matches_made']}")
        print(f"  Rematches from games:   {final_stats['finished_game_rematches']}")

        # Final Server State
        print("\n🏠 FINAL SERVER STATE:")
        print(f"  Server count:           {final_stats['final_servers']}")
        print(f"  Players in servers:     {int(final_stats['final_total_players'])}")
        print(f"  Fill rates:")
        print(f"    - Average: {final_stats['final_average_fill_rate']:.1f}%")
        print(f"    - Median:  {final_stats['final_median_fill_rate']:.1f}%")
        print(f"    - Min:     {final_stats['final_min_fill_rate']:.1f}%")
        print(f"    - Max:     {final_stats['final_max_fill_rate']:.1f}%")
        print(f"  Average wait time:      {final_stats.get('final_average_wait_time', 0.0):.1f} seconds")

        # Algorithm Performance
        print("\n⚡ ALGORITHM PERFORMANCE:")
        print(f"  Servers created:        {int(final_stats.get('final_servers_created', 0))}")
        print(f"  Held creations:         {int(final_stats.get('final_held_creations', 0))}")
        print(f"  Batched assignments:    {int(final_stats.get('final_batched_assignments', 0))}")
        print(f"  Assignments to endgame: {int(final_stats.get('final_assignments_to_endgame', 0))}")

        # Party Statistics
        print("\n👥 PARTY STATISTICS:")
        print(f"  Parties matched:        {int(final_stats.get('final_parties_matched', 0))}")
        print(f"  Party members matched:  {int(final_stats.get('final_party_members_matched', 0))}")

        # Calculate efficiency metrics
        if final_stats['total_matches_made'] > 0:
            rematch_percentage = (final_stats['finished_game_rematches'] / final_stats['total_matches_made']) * 100
            print(f"  Rematch efficiency:     {rematch_percentage:.1f}%")

        print(f"{'='*60}")

        return 0

    except KeyboardInterrupt:
        print("\nSimulation interrupted by user.")
        return 1
    except Exception as e:
        print(f"\nError during simulation: {e}")
        return 1


if __name__ == '__main__':
    sys.exit(main())
