# Paired comparisons

Per-task differences (arm B minus arm A), 4000-resample bootstrap 95% CI (seed 1), exact two-sided sign test with ties dropped. Token effects are ratios: exp(log-token difference).

| comparison | metric | mean diff [95% CI] | better/worse/equal | p |
|---|---|---|---|---|
| G1 vs G0 | rsr_adj | -0.009 [-0.024, +0.002] | 3/6/12 | 0.51 |
| G1 vs G0 | tokens | ×1.27 [×1.03, ×1.54] | 14/7/0 | 0.19 |
| G2 vs G0 | rsr_adj | -0.006 [-0.020, +0.007] | 5/5/11 | 1.00 |
| G2 vs G0 | tokens | ×2.09 [×1.76, ×2.47] | 20/1/0 | 0.00 |
| G3 vs G0 | rsr_adj | -0.010 [-0.023, +0.001] | 3/5/13 | 0.73 |
| G3 vs G0 | tokens | ×2.51 [×2.15, ×2.93] | 21/0/0 | 0.00 |
| G4 vs G0 | rsr_adj | -0.015 [-0.033, -0.001] | 2/6/13 | 0.29 |
| G4 vs G0 | tokens | ×3.13 [×2.65, ×3.70] | 21/0/0 | 0.00 |
| G5 vs G0 | rsr_adj | -0.013 [-0.031, +0.002] | 5/6/10 | 1.00 |
| G5 vs G0 | tokens | ×4.10 [×3.41, ×4.97] | 21/0/0 | 0.00 |
| M2 vs M1 | rsr_adj | -0.006 [-0.011, -0.001] | 3/9/9 | 0.15 |
| M2 vs M1 | tokens | ×2.10 [×1.91, ×2.32] | 21/0/0 | 0.00 |
| G5 vs G0 (d1_rental) | rsr_adj | +0.003 [+0.000, +0.009] | 1/0/6 | 1.00 |
| G5 vs G0 (d1_rental) | tokens | ×6.15 [×4.48, ×7.98] | 7/0/0 | 0.02 |
| G5 vs G0 (d2_interpreter) | rsr_adj | -0.024 [-0.062, +0.012] | 2/3/2 | 1.00 |
| G5 vs G0 (d2_interpreter) | tokens | ×3.09 [×2.46, ×4.08] | 7/0/0 | 0.02 |
| G5 vs G0 (d3_etl) | rsr_adj | -0.019 [-0.051, +0.009] | 2/3/2 | 1.00 |
| G5 vs G0 (d3_etl) | tokens | ×3.61 [×3.04, ×4.33] | 7/0/0 | 0.02 |
