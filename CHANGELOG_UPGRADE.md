# EyePowerTracker update notes

## Sloan letter inventory correction

- Replaced the previous 11-letter set (`C D E F H L N O P T Z`) with the ten Sloan letters (`C D H K N O R S V Z`).
- Added bitmap definitions for `K`, `R`, `S`, and `V`; removed non-Sloan letters `E`, `F`, `L`, `P`, and `T` from the letter-mode target and answer inventory.
- Updated the visual-acuity instructions to tell users who normally need prescription correction to wear their usual glasses/contact lenses and record that condition.
- Added explicit wording that the current 5×5 renderer is a digital approximation, not a clinically validated Snellen/Sloan chart or a glasses-prescription test.
- Added an automated test asserting the exact ten-letter inventory and rejecting `E`.

## Validation status

- Python syntax compilation: passed.
- Standalone Sloan inventory, grid shape, SVG render, and legacy-letter rejection checks: passed.
- Django system checks and Django test suite: not run because Django is not installed in the execution environment and package installation was unavailable.

## Clinical limitation

This update corrects the letter inventory only. It does not certify the bitmap glyph geometry, angular sizing, spacing, luminance, display calibration, or clinical validity. Obtain review against a recognized clinical standard before clinical use.
