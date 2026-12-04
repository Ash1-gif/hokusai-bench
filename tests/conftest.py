import os
import tempfile

# Keep capability/tuning caches of the tests away from the real user data.
os.environ.setdefault("XDG_DATA_HOME", tempfile.mkdtemp(prefix="atelier-test-data-"))
os.environ.setdefault("XDG_CONFIG_HOME", tempfile.mkdtemp(prefix="atelier-test-cfg-"))
