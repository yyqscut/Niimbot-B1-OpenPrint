# NIIMBOT B1 OpenPrint

[简体中文](README.zh-CN.md) · [Sample measurements](samples.csv) · [USB probe](b1_probe.py) · [Firmware patch](patch/README.md) · [MIT license](LICENSE)

Tools and notes for the NIIMBOT B1. Check printer status over USB, reproduce the measured print-speed difference, or rebuild the 3.08 patch from an image you supply.

**Try it without hardware.** Download the repository, open a terminal in the extracted folder and run the following with Python 3.10 or newer.

```sh
python analyze.py
python -m unittest -v
```

Both commands run offline using only the standard library. No firmware image is included, and running the analysis does not touch the printer.

## What changed when we resent the density setting?

The printer already had density set to 5. Leaving it alone in A and sending 5 again in B produced very different results, even though each image transfer took 36 ms. Run C repeated B after a separate firmware timing adjustment.

![Print speed and whole-job time for three USB runs](results.svg)

| Run | Before print start | Estimated print speed | Job time |
| --- | --- | ---: | ---: |
| A | Keep the existing density | 39.66 mm/s | 2.305 s |
| B | Send the same density again | 7.68 mm/s | 4.416 s |
| C | Repeat B after tuning | 22.96 mm/s | 2.668 s |

Comparing **B with C**, the active print phase ran roughly **3×** as fast. The whole job took **39.6% less time** because startup and paper feed still took time.

One B1 with hardware 3.01 and modified firmware reporting 3.08 produced these measurements. Each condition was run once with the same roll and the same 384 × 160 dot image. No stock firmware control or phone Bluetooth timing was recorded. Results may differ on other units.

## Reproduce the patch

Run B showed that the printer enters a slower per-line profile when a density command arrives before the job. Two data changes bring it back: fifteen print-energy coefficients set to 400.0, and one per-line delay byte from 125 to 40. The delay ratio is 3.125 and the measured speed ratio is 2.99, which is what ties that byte to the slowdown.

No instructions change, and the tag and counter are untouched.

```sh
python patch/b1_308_patch.py --input B1_3.08.bin --output B1_3.08_patched.bin
python tools/flash_b1.py --image B1_3.08_patched.bin --confirm-flash
```

Bring your own image. The script checks every anchor first and refuses a different build. Offsets, rationale and rollback are in [patch/README.md](patch/README.md), and the experiment is written up in [docs/FINDINGS.md](docs/FINDINGS.md).

**Flashing can brick the printer.** Keep the unmodified image so you can flash it back.

## Check your B1

Connect an idle B1 with a USB data cable. Close other programs using its serial port.

```sh
python -m pip install pyserial
python b1_probe.py
```

Use `python b1_probe.py --port COM5` if you need to select a device manually. Replace `COM5` with your B1's actual port. Auto-detection expects USB ID `3513:0002`.

The probe opens a serial connection and requests the model, hardware, firmware, density, lid, paper and RFID read status. It never requests the device serial number or tag contents, changes settings or prints a label. Other models and unknown heartbeat formats cause it to stop.

**Paper present** and **RFID read** are separate signals. A failed tag read alone cannot establish whether a roll has a chip. A completed job also cannot confirm visible print. In a separate check with the core removed, the same roll produced visible text after we corrected the orientation of the thermal surface. Other paper types remain untested.

## Reproduce the calculation

`python analyze.py samples.csv` reads 78 observations. To use another CSV, keep the header and use a 20 mm test image. Each row contains the run ID, seconds since page submission, print progress (%), feed progress (%), completed pages and whole-job seconds. Keep the last value constant within each run.

The script fits print progress against elapsed time by least squares over the inclusive 5–95% interval. Multiply percentage points per second by 20 mm and divide by 100 to get mm/s. The calculation assumes eight rows per millimetre. The three fits use 5, 25 and 9 points respectively.

The job clock starts at the print-start command and ends at the final acknowledgement. It includes image transfer and paper feed but excludes connection and the density command. Published timestamps are rounded to milliseconds, shifting some speed estimates by up to 0.01 mm/s from the original logs.

## References

- [MultiMote / niimbluelib](https://github.com/MultiMote/niimbluelib) documents the wider NIIMBOT protocol ecosystem.
- [ThreeDaPrint / niimbot](https://github.com/ThreeDaPrint/niimbot) describes separate work on B1 firmware 5.22. Its firmware targets a different version.

Independent community project. NIIMBOT has no affiliation with this repository. Please omit serial numbers, roll barcodes and personal file paths when reporting a problem. No firmware image is hosted here, and the patch script only processes images you already have. See [NOTICE.md](NOTICE.md) for licensing and risk.
