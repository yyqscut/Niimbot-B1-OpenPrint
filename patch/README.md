# B1 3.08 patch notes

Two data changes are applied to a B1 3.08 firmware image. No instructions change, no
checks are disabled, and no tag or counter data is touched.

`b1_308_patch.py` applies both. Run it on an image you obtained yourself.

```sh
python patch/b1_308_patch.py --input B1_3.08.bin --output B1_3.08_patched.bin
```

## What changes

| Offset | Virtual address | Before | After | Field |
| --- | --- | ---: | ---: | --- |
| `0x02e0c` | `0x01012e0c` | 74.4 | 400.0 | energy coefficient |
| `0x02e10` | `0x01012e10` | 60.0 | 400.0 | energy coefficient |
| `0x02e14` | `0x01012e14` | 60.8 | 400.0 | energy coefficient |
| `0x02e18` | `0x01012e18` | 120.0 | 400.0 | energy coefficient |
| `0x07604` | `0x01017604` | 20.0 | 400.0 | energy coefficient |
| `0x07618` | `0x01017618` | 50.0 | 400.0 | energy coefficient |
| `0x0761c` | `0x0101761c` | 30.0 | 400.0 | energy coefficient |
| `0x07620` | `0x01017620` | 150.0 | 400.0 | energy coefficient |
| `0x07624` | `0x01017624` | 100.0 | 400.0 | energy coefficient |
| `0x07628` | `0x01017628` | 90.0 | 400.0 | energy coefficient |
| `0x07d50` | `0x01017d50` | 10.0 | 400.0 | energy coefficient |
| `0x07d54` | `0x01017d54` | 30.0 | 400.0 | energy coefficient |
| `0x07d58` | `0x01017d58` | 50.0 | 400.0 | energy coefficient |
| `0x07d5c` | `0x01017d5c` | 120.0 | 400.0 | energy coefficient |
| `0x07d60` | `0x01017d60` | 100.0 | 400.0 | energy coefficient |
| `0x04720` | `0x01014720` | 125 | 40 | slow-profile line delay |

32 bytes change in total. The image stays 125,016 bytes.

### The 15 coefficients

They sit in the print-energy path and look like per-media or per-density scale factors
(a 10–150 range, a few repeated values). We did not recover enough of the calling code to
name each one. Raising all fifteen to 400 was empirical. On the test unit it restored
visible output on a roll the printer had already marked exhausted, and it did not change
the result on a healthy roll at density 5.

Because the original values differ per slot, the patch overwrites the slots rather than
scaling them. If your image has different anchors the script refuses to run.

### The delay byte

`0x7d` (125) to `0x28` (40) is a per-line wait in the slow profile. The ratio is 3.125,
and the measured print phase went from 7.68 to 22.97 mm/s, about 3.0x. That is the
evidence tying this byte to the slowdown.

The slow profile is entered when the app re-sends a density setting before a job. The same
image sent without that command runs at 39.65 mm/s, so the fast path is untouched by this
patch.

## Getting a 3.08 image

Use one you pull from your own printer, or an official 3.08 update file. The community
archive at `fw.niim.blue` collects links that the vendor app hands out. This repository
does not host any firmware image.

Check that the file is 125,016 bytes before running the patch script.

## Flashing and rollback

`tools/flash_b1.py` implements the USB upgrade sequence: start, CRC, chunk transfer,
verify, commit. It refuses to run without `--confirm-flash` and refuses a printer whose
reported version is not 3.08.

Keep an unmodified copy of the image. To roll back, flash the unmodified image the same
way. A failed or interrupted transfer can leave the printer unable to boot, and recovery
is not covered here.

## What this patch does not do

- It does not disable the RFID reader, blank the tag, or reset the roll counter.
- It does not change the printer's serial number, region, or Bluetooth identity.
- It does not make the official app accept third-party rolls. The app can still warn
  about unrecognised consumables.

## 中文摘要

补丁只改 16 处数据：15 个打印能量系数（改成 400.0）和 1 个慢速模式的每行等待字节
（0x7d → 0x28）。不改指令、不关 RFID、不动纸芯计数。

用法是先拿到自己的 3.08 固件（125,016 字节），再运行
`python patch/b1_308_patch.py --input 原版.bin --output 修改版.bin`。
脚本会先核对 15 个原始浮点值和那个字节，对不上就拒绝执行。

刷写用 `tools/flash_b1.py`，必须显式加 `--confirm-flash`。刷坏可能无法开机，
回退办法是再刷一次原版固件。
