# What we found on one B1

One printer, hardware 3.01, firmware reporting 3.08, one 40 × 60 mm roll. Everything below
comes from that unit. Treat it as a starting point, not a specification.

## Symptom 1: blank labels after the roll counter passed its limit

The printer reported 151 labels used against a limit of 150. After that, jobs completed,
the paper advanced, and nothing appeared on the label. Self-test printed fine, so the head,
paper and mechanics were healthy.

What changed the outcome was a set of 15 float constants in the print-energy path, listed
in `patch/README.md`. With all fifteen raised, the same roll produced visible output again.
No counter or tag data was modified, and the printer still reported the roll as exhausted.

We did not run a stock-firmware control on the no-chip case, so we cannot say which single
constant is responsible, or whether the effect generalises to a healthy roll at default
density. On the test unit, density 5 output looked the same before and after.

## Symptom 2: slow printing when the app re-sends density

The printer was already at density 5. Two runs used the same image, cable and roll, and
transferred in 36 ms each. The only difference was one extra density command before the
second job.

| Run | Extra density command | Print phase | Whole job |
| --- | --- | ---: | ---: |
| A | no | 39.66 mm/s | 2.305 s |
| B | yes | 7.68 mm/s | 4.416 s |
| C | yes, after patch | 22.96 mm/s | 2.668 s |

The phone app sends that command before each job, which is why USB prints were fast while
phone prints stayed slow. The printer is not throttled by Bluetooth throughput here, the
image arrives in 36 ms; it switches to a slower per-line profile.

The profile difference came down to one byte, `0x7d` to `0x28`. 125 / 40 = 3.125, and the
measured ratio is 2.99. This is the strongest evidence in the whole write-up, because the
predicted and measured ratios agree.

## How to reproduce the measurement

`analyze.py` fits print progress against elapsed time over the 5–95% range and converts
percentage points per second to mm/s using a 20 mm image at 8 rows per mm. `samples.csv`
holds the 78 observations behind the table above.

To repeat the comparison on another unit, print the same image twice, changing only whether
a density command is sent beforehand. Record progress with the probe and keep the roll and
image fixed.

## Limits

- One unit, one roll, one image. No repeat runs, so no error bars.
- No stock-firmware control for the blank-print fix, and no long print run to check head
  temperature or fading.
- Phone Bluetooth timing was not measured. Only the printer-side print phase was.
- The semantics of the 15 coefficients are not fully reversed. Their names here describe
  where they sit, not what the vendor calls them.
- Firmware 3.08 may not be the version on your unit. Anchors in the patch script will not
  match a different build, and that is intentional.

## Why the patch ships as a script

An image built from vendor firmware is a derivative of it, so this repository carries the
patch logic and not the binary. You supply the image, the script checks it and writes the
modified copy locally.
