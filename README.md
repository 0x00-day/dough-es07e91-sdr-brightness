# Dough Spectrum Black 32 · SDR Brightness Boost R1

**[Download R1 firmware (update.bin)](https://github.com/0x00-day/dough-es07e91-sdr-brightness/releases/download/r1/update.bin)** · [Release notes](https://github.com/0x00-day/dough-es07e91-sdr-brightness/releases/tag/r1) · **ES07E91 only** · Based on scaler **1.0.19**

R1 targets a **25% peak brightness boost in SDR**. On the ES07E91 tested, the owner confirmed the monitor restarted with a working picture and menu. Full-screen white looked brighter, with less dimming when expanding a small white window to fill the screen.

> [!WARNING]
> This is unofficial firmware. Flashing can leave the monitor unusable, and higher brightness may increase OLED wear. The normal USB restore requires a working on-screen menu.

## Install

1. Check the rear label for **ES07E91**. Download [**update.bin**](https://github.com/0x00-day/dough-es07e91-sdr-brightness/releases/download/r1/update.bin) from the release assets.
2. Copy `update.bin` to the root of a FAT32 USB drive. If you downloaded the earlier `ES07E91-1.0.19-SDR-R1.bin` or your browser added a number, rename the file to exactly `update.bin`.
3. Follow [Dough’s USB update procedure](https://cdn.shopify.com/s/files/1/0919/4202/7635/files/spectrum_black_32_user_manual.pdf?v=1747336191#page=50) using the port marked **Update** and **Maintenance → Initiate firmware update**. Keep power and USB connected until the monitor finishes and restarts.
4. For the R1 curve, use **SDR**, **Picture → Brightness control → Standard** and **Maintenance → Limit brightness → Off**.

The version screen still displays **V1.0.19**.

| R1 file | Value |
|---|---|
| Size | 1,638,400 bytes |
| SHA-256 | `91ce0bf1e92aa845efbb96db2d9d5b045a42b5885c8ed41eb209166591bb7872` |

## Check the result

Open [patterns.html](patterns.html) locally in a browser. Compare a 25% white window with full-screen white. Each test lasts five seconds. Press **Esc** to exit early.

## Technical details

At brightness 100, the eight SDR control values average **25.2% higher**. This percentage describes the firmware commands. The patch adjusts the whole slider range.

| Profile | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Stock | 222 | 184 | 179 | 136 | 118 | 109 | 102 | 102 |
| R1 | 255 | 235 | 228 | 174 | 151 | 139 | 130 | 130 |

All **7,396 paired offline checks** passed. The tested HDR, Tempered, Uniform and brightness-limited cases retained their stock control values.

### Optional source verification

Use Python 3.10 or newer, the [original ES07E91 1.0.19 ZIP from Dough](https://dough.tech/products/spectrum-black), and the R1 download. From the source folder, run

```sh
python build.py spectrum_black_es07e91_scaler_fw_1019.zip --compare update.bin
```

[build.py](build.py) compares the downloaded BIN to a fresh build byte for byte. [verify.py](verify.py) checks the file hashes, changed offsets and simulated panel commands. To build your own copy, replace `--compare update.bin` with `--output my-R1.bin`.
