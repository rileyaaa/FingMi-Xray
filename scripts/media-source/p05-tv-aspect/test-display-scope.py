"""Run the shared exact Android11 display contract without rewriting tests."""
from pathlib import Path
import hashlib,runpy,sys,unittest

root=Path(__file__).resolve().parents[1]
source=root/"p08-dual/test-display-preflight.py"
if (len(sys.argv)!=2 or Path(sys.argv[1]).resolve()!=source.parent or
        source.parent.is_symlink() or source.is_symlink() or not source.is_file()):
    raise SystemExit("P05_DISPLAY_TEST_SCOPE")
body=source.read_bytes()
if hashlib.sha1(b"blob "+str(len(body)).encode()+b"\0"+body).hexdigest()!="6e66f83fee64514a2a72eff432ea95c9095998e0":
    raise SystemExit("P05_DISPLAY_TEST_IDENTITY")
ns=runpy.run_path(str(source))
suite=unittest.TestSuite(unittest.defaultTestLoader.loadTestsFromTestCase(ns[name])
                        for name in ("Display","Hooks"))
result=unittest.TextTestRunner(verbosity=2).run(suite)
if not result.wasSuccessful() or result.testsRun!=8:sys.exit(1)
