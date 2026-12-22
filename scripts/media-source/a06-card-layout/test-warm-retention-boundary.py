"""Exact real catalogue bytes with negative epoch and partial-fetch controls."""
from pathlib import Path
from runpy import run_path

C = run_path(str(Path(__file__).with_name("catalogue.py")))
expected_failure = "A06_LAYOUT_WARM_"
pid = "202201"


def deny(call, suffix):
    try:
        call()
    except ValueError as error:
        assert str(error) == expected_failure + suffix
    else:
        raise AssertionError("failed closed gate was not observed")


def owner():
    ledger = C["Ledger"](warm_offline=True)
    ledger.arm(0, 1.)
    ledger.record(C["Entry"]("CONFIG", "fixture", 2., 3.))
    complete = C["Entry"]("CARDS", C["PIN"], 4., 5.)
    ledger.record(complete)
    return ledger, complete


a, source = owner()
deny(lambda: a.arm(1, 6.), "SEED")
assert a.read(pid, 6.) == (0, source)
token, ok = a.begin("CARDS", 6.1)
assert ok
deny(lambda: a.arm(1, 7.), "SEED")
a.complete(token, None)
a.arm(1, 8.)
assert a.read("202202", 9.) is None and a.read(pid, 9.) == (1, source)
assert a.begin(None, 10.) == (None, True)
assert a.read(pid, 10.) == (1, source)
assert a.begin("CARDS", 11.) == (None, False)
deny(lambda: a.read(pid, 11.), "OFFLINE_REQUEST")
deny(lambda: a.arm(2, 12.), "OFFLINE_REQUEST")

b, source = owner()
assert b.read(pid, 6.) == (0, source)
b.arm(1, 7.)
assert b.read(pid, 8.) == (1, source)
assert b.begin("CONFIG", 9.) == (None, False)
deny(lambda: b.read(pid, 10.), "OFFLINE_REQUEST")

c, source = owner()
assert c.read(pid, 6.) == (0, source)
c.arm(1, 7.)
assert c.read(pid, 7.01) == (1, source)
c.arm(2, 8.)
assert c.read("202202", 9.) is None
fresh = C["Entry"]("CARDS", C["PIN"], 9., 10.)
tok, good = c.begin("CARDS", 9.)
assert good and tok is not None
c.complete(tok, fresh)
assert c.read("202202", 10.) == (2, fresh)
print("A06_WARM_RETENTION_BOUNDARY 7/7; explicit epochs, old PID, headers/body counted separately")
