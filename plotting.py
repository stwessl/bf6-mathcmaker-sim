"""
BF6 Matchmaking Simulator - Plotting Module

Generates static PNG graphs from timeseries CSV data produced by the simulator.
"""

import os
from typing import Optional, List

# Check for required dependencies
try:
    import pandas as pd
    import matplotlib.pyplot as plt
    import seaborn as sns
    DEPENDENCIES_AVAILABLE = True
except ImportError as e:
    DEPENDENCIES_AVAILABLE = False
    MISSING_DEPENDENCY = str(e)


def plot_timeseries(csv_path: str, output_dir: Optional[str] = None) -> List[str]:
    """
    Generate PNG plots from timeseries CSV data.

    Args:
        csv_path: Path to the timeseries CSV file
        output_dir: Directory to save plots (if None, derived from csv_path)

    Returns:
        List of paths to generated PNG files

    Raises:
        ImportError: If required dependencies (pandas, matplotlib, seaborn) are not installed
        FileNotFoundError: If the CSV file doesn't exist
        ValueError: If the CSV file is empty or invalid
    """
    # Check dependencies
    if not DEPENDENCIES_AVAILABLE:
        raise ImportError(
            f"Plotting dependencies not available: {MISSING_DEPENDENCY}\n"
            "Please install required packages:\n"
            "  pip install pandas matplotlib seaborn\n"
            "Or on Ubuntu/Debian:\n"
            "  sudo apt install python3-pandas python3-matplotlib python3-seaborn"
        )

    # Check if CSV exists
    if not os.path.exists(csv_path):
        raise FileNotFoundError(f"Timeseries CSV not found: {csv_path}")

    # Read CSV data
    df = pd.read_csv(csv_path)

    # Ensure we have data
    if df.empty:
        raise ValueError(f"Timeseries CSV is empty: {csv_path}")

    # Set up output directory
    if output_dir is None:
        # Derive from CSV path: e.g., "run_timeseries.csv" -> "run_timeseries_plots/"
        base_name = os.path.splitext(os.path.basename(csv_path))[0]
        output_dir = f"{base_name}_plots"

    os.makedirs(output_dir, exist_ok=True)

    # Set up matplotlib style
    sns.set_style("whitegrid")
    plt.rcParams['figure.figsize'] = (12, 8)
    plt.rcParams['font.size'] = 10

    generated_files = []

    # 1. Fill Rates Plot
    fig, ax = plt.subplots()
    ax.plot(df['elapsed_s'], df['average_fill_rate'], label='Average', linewidth=2)
    ax.plot(df['elapsed_s'], df['median_fill_rate'], label='Median', linewidth=2)
    ax.plot(df['elapsed_s'], df['min_fill_rate'], label='Minimum', linewidth=2, alpha=0.7)
    ax.plot(df['elapsed_s'], df['max_fill_rate'], label='Maximum', linewidth=2, alpha=0.7)
    ax.set_xlabel('Elapsed Time (seconds)')
    ax.set_ylabel('Fill Rate (%)')
    ax.set_title('Server Fill Rates Over Time')
    ax.legend()
    ax.grid(True, alpha=0.3)
    fill_rates_path = os.path.join(output_dir, 'fill_rates.png')
    fig.savefig(fill_rates_path, dpi=150, bbox_inches='tight')
    plt.close(fig)
    generated_files.append(fill_rates_path)

    # 2. Queues Plot
    fig, ax = plt.subplots()
    ax.plot(df['elapsed_s'], df['solo_queue'], label='Solo Players', linewidth=2)
    ax.plot(df['elapsed_s'], df['party_queue'], label='Parties', linewidth=2)
    ax.plot(df['elapsed_s'], df['party_members_waiting'], label='Party Members', linewidth=2, linestyle='--')
    ax.set_xlabel('Elapsed Time (seconds)')
    ax.set_ylabel('Queue Size')
    ax.set_title('Matchmaking Queues Over Time')
    ax.legend()
    ax.grid(True, alpha=0.3)
    queues_path = os.path.join(output_dir, 'queues.png')
    fig.savefig(queues_path, dpi=150, bbox_inches='tight')
    plt.close(fig)
    generated_files.append(queues_path)

    # 3. Servers and Games Plot
    fig, ax = plt.subplots()
    ax.plot(df['elapsed_s'], df['total_servers'], label='Total Servers', linewidth=2)
    ax.plot(df['elapsed_s'], df['active_games'], label='Active Games', linewidth=2, color='orange')
    ax.set_xlabel('Elapsed Time (seconds)')
    ax.set_ylabel('Count')
    ax.set_title('Servers and Active Games Over Time')
    ax.legend()
    ax.grid(True, alpha=0.3)
    servers_games_path = os.path.join(output_dir, 'servers_and_games.png')
    fig.savefig(servers_games_path, dpi=150, bbox_inches='tight')
    plt.close(fig)
    generated_files.append(servers_games_path)

    # 4. Cumulative Plot
    fig, ax = plt.subplots()
    ax.plot(df['elapsed_s'], df['total_players_generated'], label='Players Generated', linewidth=2)
    ax.plot(df['elapsed_s'], df['total_matches_made'], label='Matches Made', linewidth=2)
    ax.plot(df['elapsed_s'], df['finished_game_rematches'], label='Rematches', linewidth=2, linestyle='--')
    ax.set_xlabel('Elapsed Time (seconds)')
    ax.set_ylabel('Cumulative Count')
    ax.set_title('Cumulative Player Activity Over Time')
    ax.legend()
    ax.grid(True, alpha=0.3)
    cumulative_path = os.path.join(output_dir, 'cumulative.png')
    fig.savefig(cumulative_path, dpi=150, bbox_inches='tight')
    plt.close(fig)
    generated_files.append(cumulative_path)

    # 5. Efficiency Plot
    fig, axes = plt.subplots(2, 2, figsize=(15, 10))
    fig.suptitle('Algorithm Efficiency Metrics Over Time')

    # Top-left: Server creation metrics
    axes[0, 0].plot(df['elapsed_s'], df['servers_created'], label='Servers Created', linewidth=2)
    axes[0, 0].plot(df['elapsed_s'], df['total_servers'], label='Total Active Servers', linewidth=2, linestyle='--', alpha=0.7)
    axes[0, 0].plot(df['elapsed_s'], df['held_creations'], label='Held Creations', linewidth=2, linestyle=':', alpha=0.7)
    axes[0, 0].set_title('Server Creation & Activity')
    axes[0, 0].legend()
    axes[0, 0].grid(True, alpha=0.3)

    # Top-right: Assignment metrics
    axes[0, 1].plot(df['elapsed_s'], df['batched_assignments'], label='Batched Assignments', linewidth=2)
    axes[0, 1].plot(df['elapsed_s'], df['assignments_to_endgame'], label='Endgame Assignments', linewidth=2, linestyle='--')
    axes[0, 1].set_title('Player Assignments')
    axes[0, 1].legend()
    axes[0, 1].grid(True, alpha=0.3)

    # Bottom-left: Party metrics
    axes[1, 0].plot(df['elapsed_s'], df['parties_matched'], label='Parties Matched', linewidth=2)
    axes[1, 0].plot(df['elapsed_s'], df['party_members_matched'], label='Party Members', linewidth=2, linestyle='--')
    axes[1, 0].set_title('Party Statistics')
    axes[1, 0].legend()
    axes[1, 0].grid(True, alpha=0.3)

    # Bottom-right: Average wait time
    axes[1, 1].plot(df['elapsed_s'], df['average_wait_time'], label='Avg Wait Time', linewidth=2, color='red')
    axes[1, 1].set_title('Average Wait Time')
    axes[1, 1].set_ylabel('Seconds')
    axes[1, 1].legend()
    axes[1, 1].grid(True, alpha=0.3)

    plt.tight_layout()
    efficiency_path = os.path.join(output_dir, 'efficiency.png')
    fig.savefig(efficiency_path, dpi=150, bbox_inches='tight')
    plt.close(fig)
    generated_files.append(efficiency_path)

    # 6. Current Player Counts Plot
    fig, ax = plt.subplots()
    ax.plot(df['elapsed_s'], df['total_players'], label='In Servers', linewidth=2, color='blue')
    ax.plot(df['elapsed_s'], df['solo_queue'] + df['party_members_waiting'], label='In Matchmaking Queue', linewidth=2, color='orange')
    ax.plot(df['elapsed_s'], df['total_players'] + df['solo_queue'] + df['party_members_waiting'], label='Total Current Players', linewidth=2, color='green', linestyle='--')
    ax.set_xlabel('Elapsed Time (seconds)')
    ax.set_ylabel('Player Count')
    ax.set_title('Current Player Counts Over Time')
    ax.legend()
    ax.grid(True, alpha=0.3)
    player_counts_path = os.path.join(output_dir, 'player_counts.png')
    fig.savefig(player_counts_path, dpi=150, bbox_inches='tight')
    plt.close(fig)
    generated_files.append(player_counts_path)

    # 7. Dashboard (2x3 grid combining all plots)
    fig, axes = plt.subplots(2, 3, figsize=(18, 10))
    fig.suptitle('BF6 Matchmaking Simulator - Dashboard', fontsize=16)

    # Row 1
    # Fill rates (mini version)
    axes[0, 0].plot(df['elapsed_s'], df['average_fill_rate'], label='Avg', linewidth=1.5)
    axes[0, 0].plot(df['elapsed_s'], df['median_fill_rate'], label='Median', linewidth=1.5, linestyle='--')
    axes[0, 0].set_title('Fill Rates (%)')
    axes[0, 0].legend(fontsize=8)
    axes[0, 0].grid(True, alpha=0.3)

    # Queues
    axes[0, 1].plot(df['elapsed_s'], df['solo_queue'], label='Solos', linewidth=1.5)
    axes[0, 1].plot(df['elapsed_s'], df['party_queue'], label='Parties', linewidth=1.5)
    axes[0, 1].set_title('Queue Sizes')
    axes[0, 1].legend(fontsize=8)
    axes[0, 1].grid(True, alpha=0.3)

    # Servers & Games
    axes[0, 2].plot(df['elapsed_s'], df['total_servers'], label='Servers', linewidth=1.5)
    axes[0, 2].plot(df['elapsed_s'], df['active_games'], label='Games', linewidth=1.5, color='orange')
    axes[0, 2].set_title('Servers & Games')
    axes[0, 2].legend(fontsize=8)
    axes[0, 2].grid(True, alpha=0.3)

    # Row 2
    # Cumulative
    axes[1, 0].plot(df['elapsed_s'], df['total_players_generated'], label='Generated', linewidth=1.5)
    axes[1, 0].plot(df['elapsed_s'], df['total_matches_made'], label='Matched', linewidth=1.5)
    axes[1, 0].set_title('Cumulative Activity')
    axes[1, 0].legend(fontsize=8)
    axes[1, 0].grid(True, alpha=0.3)

    # Current player counts
    axes[1, 1].plot(df['elapsed_s'], df['total_players'], label='In Servers', linewidth=1.5, color='blue')
    axes[1, 1].plot(df['elapsed_s'], df['solo_queue'] + df['party_members_waiting'], label='In Queue', linewidth=1.5, color='orange')
    axes[1, 1].plot(df['elapsed_s'], df['total_players'] + df['solo_queue'] + df['party_members_waiting'], label='Total', linewidth=1.5, color='green', linestyle='--')
    axes[1, 1].set_title('Current Players')
    axes[1, 1].legend(fontsize=8)
    axes[1, 1].grid(True, alpha=0.3)

    # Rematch rate
    rematch_rate = (df['finished_game_rematches'] / df['total_matches_made'].replace(0, 1)) * 100
    axes[1, 2].plot(df['elapsed_s'], rematch_rate, linewidth=1.5, color='green')
    axes[1, 2].set_title('Rematch Rate (%)')
    axes[1, 2].grid(True, alpha=0.3)

    plt.tight_layout()
    dashboard_path = os.path.join(output_dir, 'dashboard.png')
    fig.savefig(dashboard_path, dpi=150, bbox_inches='tight')
    plt.close(fig)
    generated_files.append(dashboard_path)

    return generated_files
