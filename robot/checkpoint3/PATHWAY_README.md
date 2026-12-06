# Pathway recognition (pavement vs grass)

Classical HSV classifier on the **ground CSI** camera. No motors, no ML models.

## Run (on the Pi)

```bash
# Synthetic pavement|grass self-test (no camera)
python3 /home/pawvigate/Pawvigate_Tests/checkpoint3/pathway_recognize.py --selftest

# Fresh live still + annotate
python3 /home/pawvigate/Pawvigate_Tests/checkpoint3/pathway_recognize.py --capture

# Or classify an existing image
python3 /home/pawvigate/Pawvigate_Tests/checkpoint3/pathway_recognize.py \
  --image /path/to/ground.jpg
```

Uses **system** `python3` (Pillow + NumPy). The pawvigate venv does not currently include those packages.

## Outputs

Under `/home/pawvigate/Pawvigate_Tests/checkpoint3/captures/pathway/`:

- `ground_raw_*.jpg` — CSI still
- `pathway_annotated_*.jpg` — color overlay (green=grass, blue=pavement, cyan boundary guess)
- `pathway_result_*.json` — label + ROI percentages

## Limits

- Thresholds are starting points; indoor floors may look like pavement.
- Lighting changes outdoors will need retuning.
- Boundary is a simple left/right grass-vs-pavement heuristic, not a full lane detector.
