#!/bin/bash
python3 main.py \
  --csv-timeseries debug_timeseries.csv \
  --csv-final debug_final.csv \
  --plot \
  --plot-dir debug_plots \
  --duration 600 \
  --player-interval 0.25 \
  --matchmaking-interval 0.5 \
  --time-factor 40.0 \
  --avg-concurrent 1500 \
  --region-name NA \
  --mode-bias-preset conquest-heavy \
  --prime-peak-mult 1.6


