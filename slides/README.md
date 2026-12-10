# slides/

| File | Content |
|------|---------|
| `midterm.pptx` | midterm presentation (week 7-8) |
| `final.pptx`   | final presentation (17 slides, speaker notes with the presenter of each slide) |
| `build_final_slides.py` | generates `final.pptx` from the midterm deck (same theme and style) and the figures in `plots/` |

Rebuild after `reproduce_all.sh` (python-pptx is not needed for anything else in the project):

```bash
python3 -m pip install python-pptx      # or a venv
mkdir -p /tmp/slide_figs
for f in matrix/fig_topology matrix/fig_pdr matrix/fig_pdr_conn matrix/fig_nrl matrix/fig_delay_p95 \
         matrix/fig_pdr_time_n50_s0 energy/fig_mj_comm_per_pkt burst/fig_burst_position_n50_s0; do
  cp plots/$f.png /tmp/slide_figs/
done
python3 slides/build_final_slides.py slides/midterm.pptx /tmp/slide_figs slides/final.pptx
```

The numbers written on the slides are taken from `plots/*/kpis_summary.csv`,
`plots/energy/energy_summary.csv`, `plots/burst/burst_vs_cbr.csv` and `NOTES.md`; update them in
the script if the results change.

Presenters: Lupu (slides 1-2, 4, 8, 12), Filimon (3, 5, 10, 15-16), Ermilios (6-7, 9, 11, 13-14).
