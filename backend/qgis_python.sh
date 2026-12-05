#!/bin/sh
set -eu
QGIS_ROOT="/Applications/QGIS.app/Contents"
PYTHON_BIN="/Library/Frameworks/Python.framework/Versions/3.12/bin/python3"
if [ ! -x "$PYTHON_BIN" ] || [ ! -d "$QGIS_ROOT" ]; then
  echo 'This launcher needs QGIS.app and Python 3.12 at the documented macOS paths.' >&2
  exit 1
fi
export DYLD_LIBRARY_PATH="$QGIS_ROOT/Frameworks${DYLD_LIBRARY_PATH:+:$DYLD_LIBRARY_PATH}"
export PYTHONPATH="$QGIS_ROOT/Resources/python3.11/site-packages${PYTHONPATH:+:$PYTHONPATH}"
export PROJ_DATA="$QGIS_ROOT/Resources/qgis/proj"
export GDAL_DATA="$QGIS_ROOT/Resources/qgis/gdal"
exec "$PYTHON_BIN" "$@"
