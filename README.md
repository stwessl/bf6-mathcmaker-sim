# BF6 Matchmaking Simulator

A Python-based simulator for Battlefield 6 matchmaking that prioritizes maximizing server fill rates by intelligently matching players to existing servers or creating new ones based on their custom playlists.

## Features

- **Real-time Simulation**: Configurable duration simulating prime time matchmaking with player arrival patterns
- **Custom Playlists**: Players can search with combinations of game modes and maps
- **Party Support**: Parties of up to 4 players matched atomically to servers
- **Progress-Aware Backfill**: Prioritizes servers based on match progress (early/mid/end game)
- **Popularity-Aware Creation**: New servers created for most demanded game mode/map combinations
- **Hold-Before-Create**: Delays new server creation to enable micro-batching
- **Micro-Batching**: Matches multiple players/parties to servers in each matchmaking cycle
- **Smart Matching**: Algorithm prioritizes server fill rate and matches players from finished games
- **Multiple Game Modes**: Supports all BF6 game modes with correct player capacities
- **Comprehensive Testing**: Full unit test suite covering all scenarios

## Statistics (Conquest-Heavy Mode Bias)

The following results show simulation performance across different population levels over 2-hour **prime time periods** with **conquest-heavy mode bias** (50% Conquest, 20% Rush, 15% Team Deathmatch, 10% Escalation, 5% Strikepoint). The simulation models typical gaming peak hours with configurable average concurrent player counts, allowing analysis of matchmaking performance under various server population scenarios:

### High Population (10,000 avg concurrent players)

![High Population Dashboard](plots/dashboard.png)

**Key Metrics:**
- **Players generated**: 357,022
- **Total matches made**: 103,733
- **Rematch efficiency**: 68.0%
- **Final server count**: 237
- **Average fill rate**: 92.4%
- **Average wait time**: 43.4 seconds

### Mid Population (5,000 avg concurrent players)

![Mid Population Dashboard](plots_mid/dashboard.png)

**Key Metrics:**
- **Players generated**: 217,501
- **Total matches made**: 96,923
- **Rematch efficiency**: 75.8%
- **Final server count**: 372
- **Average fill rate**: 96.1%
- **Average wait time**: 45.4 seconds

### Low Population (2,000 avg concurrent players)

![Low Population Dashboard](plots_low/dashboard.png)

**Key Metrics:**
- **Players generated**: 121,517
- **Total matches made**: 759,402
- **Rematch efficiency**: 62.6%
- **Final server count**: 18
- **Average fill rate**: 77.1%
- **Average wait time**: 3.4 seconds

## Game Modes & Capacities

| Game Mode | Player Capacity |
|-----------|----------------|
| Conquest | 64 players |
| Escalation | 64 players |
| Rush | 32 players |
| Team Deathmatch | 32 players |
| Strikepoint | 16 players |

## How It Works

### Matchmaking Algorithm

The algorithm follows this enhanced priority order:

1. **Finished Game Matching**: Match players from recently completed games with players currently searching, using playlist compatibility
2. **Micro-Batching Backfill**: Greedily assign solos and parties to existing servers, prioritizing by occupancy, available slots, and match progress (EARLY > MID > END)
3. **Hold-Before-Create**: Delay new server creation if insufficient demand or recent arrival
4. **Popularity-Aware Seeding**: Group remaining demand by (mode, map) popularity and seed new servers with batches rather than singletons
5. **Party Atomic Matching**: Parties of 2-4 players are matched as units, never split across servers

### Simulation Flow

- Players and parties (2-4 players) are generated continuously with random playlist preferences
- Matchmaking runs periodically to batch-match players/parties to servers
- Games track progress (early/mid/end) and backfill prioritizes based on stage
- Games have random durations and complete naturally
- Players from finished games re-enter matchmaking as solos with their original preferences
- Statistics are tracked throughout the simulation

## Installation

```bash
# Clone or download the project
cd matchmaking-sim

# Core functionality uses only Python standard library
# Plotting features require additional packages:
pip install pandas matplotlib seaborn

# Or on Ubuntu/Debian systems:
sudo apt install python3-pandas python3-matplotlib python3-seaborn
```

## Usage

### Basic Usage

```bash
python main.py
```

### Command Line Options

```bash
python main.py --help
```

Options:
- `--duration SECONDS`: Simulation duration in seconds (default: 120)
- `--player-interval SECONDS`: Interval between player generation (default: 0.5)
- `--matchmaking-interval SECONDS`: Interval between matchmaking runs (default: 1.0)
- `--fast`: Use faster simulation settings (0.1s player interval, 0.5s matchmaking)
- `--slow`: Use slower simulation settings (2.0s player interval, 3.0s matchmaking)
- `--csv-timeseries PATH`: Write periodic stats to CSV file
- `--csv-final PATH`: Write final summary to CSV file
- `--plot`: Generate PNG plots from timeseries CSV data after simulation
- `--plot-dir PATH`: Directory to save plot PNGs (default: derived from timeseries CSV path)
- `--time-factor FLOAT`: Time acceleration factor for simulation speed (default: 1.0)
- `--patience-mean FLOAT`: Mean patience time in virtual seconds for queue abandonment (default: 30.0)
- `--midgame-quit-mean FLOAT`: Mean time in virtual seconds for mid-game quitting (default: 180.0)
- `--region-name STRING`: Region name for the simulation (default: NA)
- `--avg-concurrent FLOAT`: **REQUIRED** - Total average concurrent players to generate during simulation
- `--prime-peak-mult FLOAT`: Peak multiplier for bell-shaped arrivals vs mean (default: 1.5)
- `--leave-scale-start FLOAT`: Leave rate scale factor at simulation start (default: 0.7)
- `--leave-scale-end FLOAT`: Leave rate scale factor at simulation end (default: 1.3)

### Examples

```bash
# Run with default settings (2 minutes)
python main.py

# Run faster simulation
python main.py --fast --duration 60

# Run slower simulation with custom intervals
python main.py --player-interval 2.0 --matchmaking-interval 3.0

# Generate CSVs and plots
python main.py \
  --csv-timeseries runs/run1_timeseries.csv \
  --csv-final runs/run1_final.csv \
  --plot \
  --plot-dir runs/run1_plots

# Generate plots in default directory
python main.py \
  --csv-timeseries simulation_data.csv \
  --plot

# Prime time simulation examples (2-hour periods)
# High population prime time simulation
python main.py \
  --duration 7200 \
  --avg-concurrent 10000 \
  --time-factor 80.0 \
  --region-name NA \
  --prime-peak-mult 2.0 \
  --csv-timeseries high_pop_timeseries.csv \
  --csv-final high_pop_final.csv \
  --plot

# Mid population simulation with custom patience settings
python main.py \
  --duration 7200 \
  --avg-concurrent 5000 \
  --time-factor 80.0 \
  --patience-mean 45.0 \
  --midgame-quit-mean 240.0 \
  --region-name EU \
  --csv-timeseries mid_pop_timeseries.csv \
  --plot

# Low population simulation with adjusted leave rates
python main.py \
  --duration 7200 \
  --avg-concurrent 2000 \
  --time-factor 80.0 \
  --leave-scale-start 0.5 \
  --leave-scale-end 1.5 \
  --csv-timeseries low_pop_timeseries.csv \
  --plot

# Run with Conquest-heavy mode bias (more players prefer Conquest)
python main.py \
  --avg-concurrent 5000 \
  --mode-bias-preset conquest-heavy \
  --duration 7200 \
  --csv-timeseries conquest_heavy_timeseries.csv
```

### Quick Debug Runner

For faster testing and debugging, use `run_debug.sh`:

```bash
./run_debug.sh
```

This script runs a shorter simulation (10 minutes virtual time) with lower load settings, making it ideal for:
- Quick validation of changes
- Debugging thread issues
- Testing plot generation
- Verifying simulation behavior

The debug runner generates output files prefixed with `debug_`:
- `debug_timeseries.csv`
- `debug_final.csv`
- `debug_plots/` directory with all plots

## Running Tests

```bash
python -m unittest test_matchmaker.py -v
```

## Project Structure

```
matchmaking-sim/
├── models.py          # Data models (GameMode, Map, Player, Server, Playlist, Party)
├── matchmaker.py      # Matchmaking algorithm implementation
├── simulator.py       # Real-time simulation engine
├── test_matchmaker.py # Unit tests
├── main.py           # Entry point script
├── run.sh            # Production simulation runner script
├── run_debug.sh      # Fast debug runner script
└── README.md         # This file
```

## Algorithm Details

### Playlist Matching

Players search with custom playlists containing:
- One or more game modes
- One or more maps (10 placeholder maps: Map1-Map10)

A playlist matches a server if:
- The server's game mode is in the player's selected modes
- The server's map is in the player's selected maps

### Server Selection

When multiple servers match a player's/party's preferences, the algorithm selects the best one based on:
1. Highest occupancy ratio
2. Lowest available slots (prefer fuller servers)
3. Match progress stage (EARLY > MID > END)

Backfill to END games can be disabled or weighted down via configuration.

### Finished Game Integration

When games complete:
1. All players from the finished game enter the matchmaking queue
2. These players are prioritized for matching with currently searching players
3. If compatible playlists are found, both players join a new/existing server together
4. This maximizes server utilization by quickly filling servers with experienced players

## Statistics Tracked

The simulator tracks:
- Total players generated
- Total matches made
- Rematches from finished games (efficiency metric)
- Parties matched and party member matches
- Servers created, held creations, batched assignments
- Assignments to endgame servers
- Server count and average fill rate
- Players/parties currently in matchmaking queue

## Configuration

### Command Line Parameters

The simulation behavior can be extensively configured via command line arguments:

**Core Simulation Parameters:**
- **`avg-concurrent`**: Controls the average number of concurrent players during prime time (REQUIRED)
- **`duration`**: Total simulation time in seconds (default: 120, use 7200 for 2-hour prime time)
- **`time-factor`**: Acceleration factor for faster simulation (80.0x recommended for prime time runs)

**Player Behavior:**
- **`patience-mean`**: Average time players wait before abandoning matchmaking queue (default: 30.0s)
- **`midgame-quit-mean`**: Average time before players quit mid-game (default: 180.0s)
- **`leave-scale-start/end`**: Scale factors for player departure rates over simulation time (0.7 → 1.3)
- **`mode-bias-preset`**: Preset for game mode selection bias (default: balanced)
  - `balanced`: All game modes have equal selection probability (uniform distribution)
  - `conquest-heavy`: Conquest (50%), Rush (20%), Team Deathmatch (15%), Escalation (10%), Strikepoint (5%)
  - `tdm-heavy`: Team Deathmatch (50%), Rush (20%), Conquest (15%), Escalation (10%), Strikepoint (5%)
  
  Note: Players still select 1-3 game modes per playlist, but modes are weighted according to the preset. This affects initial playlist generation only; map selection remains uniform.

**Timing & Performance:**
- **`player-interval`**: How often new players are generated (default: 0.5s)
- **`matchmaking-interval`**: How often matchmaking runs execute (default: 1.0s)
- **`prime-peak-mult`**: Multiplier for peak vs average player arrivals (default: 1.5)

**Output & Analysis:**
- **`region-name`**: Simulation region identifier (default: NA)
- **`csv-timeseries/csv-final`**: File paths for periodic and final statistics
- **`plot/plot-dir`**: Enable PNG chart generation and output directory

### Internal Algorithm Parameters

Additional parameters can be adjusted in `simulator.py`:
- Player generation rate and party probability/size
- Matchmaking frequency and batch processing
- Game duration ranges (30-120 seconds)
- Playlist preference randomization
- Match progress cutoffs (early/mid/end game phases)
- Hold-before-create delay and minimum seed size
- Endgame backfill settings and weight factors
- Maximum batch assignments per matchmaking cycle

## Thread Health Monitoring

The simulator includes robust thread health monitoring to detect and handle failures:

- **Exception Capture**: All background threads are wrapped with exception handlers that capture full stack traces
- **Liveness Monitoring**: The main loop continuously monitors thread liveness every second
- **Graceful Abort**: If any thread fails or dies unexpectedly, the simulation:
  - Immediately stops all threads
  - Prints detailed error information including stack traces
  - Writes final statistics to CSV files
  - Exits cleanly with clear error messages

This prevents silent failures that could cause metrics to drop to zero mid-simulation. When a thread failure is detected, you'll see output like:

```
============================================================
Thread failure detected. Aborting simulation.
============================================================

--- player_generation thread crashed ---
Traceback (most recent call last):
  ...
```

## Output

The simulator provides real-time statistics every 10 seconds and final statistics upon completion, showing:
- Player and party generation/matching rates
- Server utilization metrics and creation stats
- Efficiency of finished game rematching and batching
- Progress-aware and popularity-aware performance

### Plotting Output

When `--plot` is enabled with `--csv-timeseries`, the following PNG plots are generated:

- **fill_rates.png**: Server fill rate metrics (average, median, min, max) over time
- **queues.png**: Matchmaking queue sizes (solo players, parties, party members) over time
- **servers_and_games.png**: Total servers and active games over time
- **player_counts.png**: Current player counts (in servers, in matchmaking queue, total) over time
- **cumulative.png**: Cumulative player activity (generated, matched, rematches) over time
- **efficiency.png**: Algorithm efficiency metrics (server creation, assignments, parties, wait time) in a 2x2 grid
- **dashboard.png**: Compact 2x3 overview combining all key metrics

Plots are saved to the specified `--plot-dir` or a default directory derived from the timeseries CSV filename.

## License

This project is open source and available under standard terms.
