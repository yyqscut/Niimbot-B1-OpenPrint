# Notice

## No firmware in this repository

This repository contains no vendor firmware image and no patched image. `patch/b1_308_patch.py`
reads an image you supply and writes a modified copy to your disk. Nothing is uploaded, and
the copy stays local unless you share it.

Firmware images are the vendor's copyrighted work. A modified image is a derivative of that
work. Redistributing either one is a different act from patching your own device, and in many
places it needs permission the vendor has not given. That is why the patch ships as a script.

## Scope of the MIT license

`LICENSE` covers the code in this repository. It does not cover firmware, label artwork, the
vendor's application, or any image produced by running the patch script.

## Risk

Flashing replaces the running firmware. A failed, interrupted, or mismatched transfer can
leave the printer unable to boot, and recovery is not documented here. You need an
unmodified image to roll back. Do this on hardware you own and can afford to lose.

## Legal

Rules on circumventing a consumable check and on modifying firmware for interoperability
differ by country. Some uses are permitted, some are not, and selling modified hardware or
images is usually treated more harshly than modifying your own. Check your local rules.

## Trademarks

NIIMBOT and 精臣 belong to Wuhan Jingchen Intelligent Identification Technology. This project
is independent and not affiliated with or endorsed by the vendor.

## Privacy

Before posting logs, remove the device serial number, roll barcode, and personal file paths.
`samples.csv` keeps only run timing and progress, with timestamps rounded to milliseconds.
