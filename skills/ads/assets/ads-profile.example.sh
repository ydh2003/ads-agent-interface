# Copy into a private shell file for the selected ADS installation.
# Source any site-provided license/runtime setup before these exports.
export HPEESOF_DIR='/opt/keysight/ADS2025'
export HPEESOF_HOME="$HPEESOF_DIR/bin"
export PATH="$HPEESOF_DIR/bin:$PATH"
export LD_LIBRARY_PATH="$HPEESOF_DIR/lib/linux_x86_64${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"

# For an installation with a bundled Design Environment Python SDK:
# export ADS_PYTHON="$HPEESOF_DIR/tools/python/bin/python3.12"
# export PYTHONPATH="$HPEESOF_DIR/tools/python/packages${PYTHONPATH:+:$PYTHONPATH}"
# export LD_LIBRARY_PATH="$HPEESOF_DIR/tools/python/lib:$LD_LIBRARY_PATH"
