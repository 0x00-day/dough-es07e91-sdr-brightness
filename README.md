# Dough Spectrum Black 32 · SDR brightness patch

**R1 targets a 25% peak brightness boost in SDR** on the **ES07E91** running scaler firmware **1.0.19**. The goal is to make bright, full-screen content such as white webpages look closer in brightness to a smaller white window.

At slider 100, the eight brightness commands average **25.2% higher**. The actual change in light output is unknown. One owner reported that the screen looked brighter and dimmed less when expanding a white window. There are no calibrated before-and-after readings confirming a 25% gain or 350 nits full-screen.

> [!WARNING]
> This is an unofficial, experimental firmware modification. Flashing it could make the monitor unusable. Increased output may raise power consumption, heat and OLED wear. No verified recovery procedure is available here for a monitor that loses its on-screen menu. **Keep the original firmware installed if you cannot independently restore the monitor.**

## What changes

The patch replaces the brightness calculation for profile 9. It selects the new curve only in **SDR · Standard · Limit brightness off**, for slider values 0 through 100. It affects small highlights and large bright areas alike. It does not measure screen area or change the panel's power or temperature protection routines.

| At brightness 100 | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | Mean |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Stock | 222 | 184 | 179 | 136 | 118 | 109 | 102 | 102 | 144.00 |
| R1 | 255 | 235 | 228 | 174 | 151 | 139 | 130 | 130 | 180.25 |

The columns follow transmission order. Each value is an 8-bit command. The first reaches 255. Their relative effects on luminance are unknown, so the arithmetic mean describes only the code change. At slider zero both curves produce eight values of 2.

The tested HDR, Tempered, Uniform and brightness-limited cases produced the same command bytes as stock. [Dough's manual, page 30](https://cdn.shopify.com/s/files/1/0919/4202/7635/files/spectrum_black_32_user_manual.pdf?v=1747336191#page=30) explains how automatic brightness limiting responds to the image.

## Reproduce the patch offline

Use Python 3.10 or newer. No packages, network connection or monitor connection are required once you have the source and the original firmware. This repository contains no vendor firmware or prebuilt image.

1. Confirm the model on the rear label is **ES07E91**. Other Spectrum Black variants, including ES07EFE, are unsupported.
2. Get the **ES07E91 scaler 1.0.19** archive from [Dough's downloads](https://dough.tech/products/spectrum-black). Keep an untouched copy. The builder accepts the exact vendor ZIP or its original extracted BIN.
3. Run this command from the source folder, adjusting the path to your download. It generates R1 in memory and runs the checks without saving a firmware file.

```sh
python build.py spectrum_black_es07e91_scaler_fw_1019.zip
```

To save the verified image for independent evaluation, specify a new output file. Existing files are never overwritten. The second command compares a saved image byte for byte against a fresh build.

```sh
python build.py spectrum_black_es07e91_scaler_fw_1019.zip --output ES07E91-R1-experimental.bin
python build.py spectrum_black_es07e91_scaler_fw_1019.zip --compare ES07E91-R1-experimental.bin
```

Neither command installs firmware. Both images retain the version string **V1.0.19**. The monitor's Information screen alone cannot identify the build.

### File identities

| File | SHA-256 |
|---|---|
| Original ZIP | `1e51bd2ade0f3e6ae800f52de3d63710cfbf1f31e1e7cd7ead402c7ba8560e58` |
| Original BIN | `c54e56344cf286648603514900ec63fdddad20409a931e5886f09e5b67fdcb5f` |
| R1 BIN | `91ce0bf1e92aa845efbb96db2d9d5b045a42b5885c8ed41eb209166591bb7872` |

## How verification works

[build.py](build.py) assembles a 100-byte replacement block at file offsets `0xC83AC` through `0xC840F`. For each endpoint, the command is `2 + floor(slider × (endpoint − 2) / 100)`. The original and R1 files are each 1,638,400 bytes. Exactly 93 bytes in the block and the final CRC-8 byte differ.

[verify.py](verify.py) checks the hashes and byte differences, then interprets the relevant instructions from both images. It verifies the selected curve, output bytes, calls, stack restoration and writes in the replacement block.

| Offline comparisons | Cases |
|---|---:|
| All 101 slider settings across mode, SDR/HDR, limit, settings bank and menu states | 6,464 |
| Direct checks across 13 profiles | 312 |
| Out-of-range input checks | 620 |
| **Total** | **7,396** |

R1 is selected in 410 cases. Five of these use slider zero, leaving 405 changed outputs. The emulator assumes a steady input and fixed responses from hardware-dependent functions. It stops before panel I/O. These checks cannot establish boot reliability, sustained brightness, power draw or thermal safety.

## Comparing readings

Open [patterns.html](patterns.html) locally in a browser. The center window covers 25% of the display and the full-screen pattern covers 100%. Each test ends after five seconds. Press **Esc** to stop sooner. The page also works with stock firmware.

Use a calibrated luminance meter at the center. Keep SDR mode, brightness, white point, ambient light and elapsed time consistent. Record the two areas separately. A brief reading cannot establish sustained output. Stop if there is flicker, instability or unusual heating.

## Recovery limits

The [documented USB update](https://cdn.shopify.com/s/files/1/0919/4202/7635/files/spectrum_black_32_user_manual.pdf?v=1747336191#page=50) depends on the on-screen menu. A settings reset leaves the installed firmware in place. The stock ZIP alone cannot guarantee recovery, and a same-version reinstall may be refused. Never interrupt an update or force a rejected image. Contact [Dough support](https://dough.tech/pages/contact) for model-specific recovery or service.

This project is independent of Dough. The [limited warranty, page 2](https://cdn.shopify.com/s/files/1/0919/4202/7635/files/spectrum_limited_warranty.pdf?v=1747336191#page=2) excludes damage resulting from unauthorized modifications.
