# Z6 Enhancements

[简体中文](README_CN.md) · [Source and attribution](NOTICE.md)

Photo enhancements for the **first-generation Nikon Z6, C3.80**. Build the camera features on their own or opt into the rear-screen focus wheel for the TTArtisan AF 85mm F1.8 Neo.

| Build | What changes |
| --- | --- |
| Core (default) | Keeps full V5: 4:3 and 2.39:1 photo areas, movie-only N-Log and quick access to focus shift shooting. Repairs joystick AF in the cinema area. |
| Core + `--lens ttartisan-85` | Adds the photo-page wheel, relative lens drive, half-press focus hold and a local detail indicator. Reproduces the camera-tested RC11 image byte for byte. |

**Source only.** No Nikon firmware, update packages or baseline images are distributed. The builder requires one of two specific **already modified** MAIN images. An official C3.80 download, an arbitrary file named EG162080.BIN, and RC11 itself are not valid inputs. If you don't have a matching baseline, you can run the source tests but cannot build a usable image from this repository alone.

## Build locally

Use Python 3.10+ and a new output filename. For the wheel or the earlier frozen baseline, use [LLVM-MinGW 20261215](https://github.com/mstorsjo/llvm-mingw/releases/tag/20261215) (tested on Windows x64, UCRT). Run from the repository root:

```sh
python build.py --input V5.BIN --output core.BIN
python build.py --input V5.BIN --output wheel.BIN --lens ttartisan-85 --llvm-bin "D:/llvm/bin"
```

With the earlier frozen MAIN instead, use `--input frozen.BIN --frozen --llvm-bin "D:/llvm/bin"`. This rebuilds and verifies V5 first. Do not run with Python optimization enabled. The builder rejects unknown inputs, mismatched outputs and existing destinations. It does not flash a camera. Modified firmware can prevent startup; menu recovery is not guaranteed. The core-only build was checked offline, not separately camera-tested.

## Use the wheel

In normal photo live view select **AF-S, single point**. Disable touch shutter for the first test. Tap the lower tab, drag horizontally and lift before the next step (512 units per gesture). A second finger or leaving the control stops new requests. Half-press holds focus while open; collapse to resume autofocus. AF-ON is independent. Body MF does not drive the wheel.

Two green marks mean sustained detail near the selected point, not guaranteed focus. White means inconclusive. The indicator supports FX, 4:3, 2.39:1, 16:9 and 1:1, not DX.

## Develop and verify

- [V5 reconstruction](core/v5.py) and [cinema correction](core/cinema.py) work without the lens module.
- [Z6 host](core/z6) and [wheel](modules/touch_focus) are only linked on request. The [lens profile](lenses/ttartisan_85.h) supplies the exact model and step. Adding a lens requires independent validation and a new reference output.
- Run `python -m unittest -v`. Set `Z6_V5` and `Z6_RC11` to local image paths and `LLVM_BIN` to the tool directory for the two integration tests. These compare the core changes against the allowed records and the full wheel build against RC11.

Please submit source changes and test results only. Do not attach firmware, dumps or personal camera files to issues or pull requests.

GPL-2.0-or-later. Independent project, not affiliated with Nikon or TTArtisan.
