# Pathway recognition status (PAW-4)

**When:** Thursday Dec 3, 2026, ~11:40 PM America/New_York  
**Host:** `pawvigate@10.0.0.245`  
**Rule:** new files only under `/home/pawvigate/Pawvigate_Tests/checkpoint3/`  
**Motors:** not used

## Scripts

| Path | Role |
| --- | --- |
| `/home/pawvigate/Pawvigate_Tests/checkpoint3/pathway_recognize.py` | Classical HSV pavement vs grass (+ boundary heuristic) |
| `/home/pawvigate/Pawvigate_Tests/checkpoint3/PATHWAY_README.md` | How to run |

Uses **system** `python3` (Pillow + NumPy). Capture via `rpicam-still`. No OpenCV / no ML models.

## How to run

```bash
python3 /home/pawvigate/Pawvigate_Tests/checkpoint3/pathway_recognize.py --selftest
python3 /home/pawvigate/Pawvigate_Tests/checkpoint3/pathway_recognize.py --capture
python3 /home/pawvigate/Pawvigate_Tests/checkpoint3/pathway_recognize.py --image /path/to.jpg
```

Outputs land in `/home/pawvigate/Pawvigate_Tests/checkpoint3/captures/pathway/`:
- `ground_raw_*.jpg` or `synthetic_raw_*.jpg`
- `pathway_annotated_*.jpg`
- `pathway_result_*.json`

## Smoke results

### Synthetic self-test — PASS

- Label: **boundary** (left pavement 100%, right grass 100%)
- `boundary_x≈319`, `boundary_side=right`
- Sample annotated: `.../captures/pathway/pathway_annotated_20261203_234044.jpg`
- Sample JSON: `.../captures/pathway/pathway_result_20261203_234044.json`

### Live ground CSI still — captured, scene unusable

- Raw: `.../captures/pathway/ground_raw_20261203_233944.jpg`
- Frame is nearly uniform dark brown (low light / covered / blocked lens) — no pavement or grass visible
- Classifier correctly returns **`unusable` / `low_light_or_blocked`**
- Annotated: `.../captures/pathway/pathway_annotated_20261203_234046.jpg`

## Method (brief)

1. Convert RGB → HSV
2. Grass: green hue band + min S/V
3. Pavement: low saturation gray band
4. Score bottom ROI; left/right split → boundary guess (cyan line)
5. Overlay annotation + JSON metrics

## Limits

- Thresholds are outdoor starting points; need retune on real sidewalk lighting
- Indoor live still tonight was blocked/dark — not a real pathway sample
- Not a lane detector; boundary is a left/right grass-vs-pavement heuristic
- Shadow, wet pavement, yellow leaves, mulch will confuse HSV
- No motor/control coupling yet (visual-only)

## Next

Outdoor daylight capture with the ground cam over a sidewalk edge; retune HSV if needed; then wire label into sidewalk-following / safety logic as a **new** script.
