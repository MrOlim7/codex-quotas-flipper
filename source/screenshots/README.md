# Reproduce the screenshots

The previews use the app's C draw code and U8g2 fonts with simulated readings. They are not photos or hardware captures. Use a standard C compiler, Python 3, ImageMagick 7, and the U8g2 source:

    python3 source/screenshots/render.py /path/to/u8g2/csrc /tmp/codex-quotas-screens

The files named `catalog-*` are simulated previews only. The PNG files under `source/flipper/catalog/` are separate, unmodified qFlipper captures.
