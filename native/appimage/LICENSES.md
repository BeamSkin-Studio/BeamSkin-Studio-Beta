# What is in this AppImage

BeamSkin Studio is in the folder `app`, with its license in `app/LICENSE`. Its source code is at https://github.com/BeamSkin-Studio.
The rest was made by others and is included unchanged:

| Part | Where its license is |
| --- | --- |
| Python, from https://github.com/astral-sh/python-build-standalone | `python/lib/python3.11/LICENSE.txt` |
| Packages for Python: Qt and PySide6 (LGPL-3.0), NumPy, Pillow, wgpu and others | in the folders `*.dist-info` in `python/lib/python3.11/site-packages` |
| Libraries of Debian 11, used only on systems that lack them | in this folder. Their source code: https://snapshot.debian.org/archive/debian/20240831T104109Z/ |
| Noto Color Emoji, from https://github.com/googlefonts/noto-emoji | SIL Open Font License 1.1, https://openfontlicense.org |
| The program in front that opens the AppImage, from https://github.com/AppImage/type2-runtime | MIT license |

`native/appimage/packages.json` in the source code names the exact version, address and checksum of every part.
