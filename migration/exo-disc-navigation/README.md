# FingMi disc-navigation component: independently verified source, NOT adopted

Base repository: `rileyaaa/FingMi-Xray`
Allowed branch: `dev/fingmi-5.9-clean`
Read-back base: `aa246b2df8c05f6d3f5bc5bbc37baf20f5093328`

## Delivery status

The original Pro session produced this component locally but lacked commit actions.
This follow-up lands the source, tests and notices on the allowed development branch.
The original evidence files describe that earlier local-only session. All production
source and test code are byte-identical to the verified local source bundle; the
same offline test suite was rerun in the follow-up (89 assertions and four
independent mutation rejections). No production entrypoint, workflow, or trigger
is changed. See `docs/evidence/exo-disc-navigation-source-landing.json` in the
repository for the follow-up evidence.

This bundle is a real, independently compiled **HDMV native-session / JNI /
Exo DataSource transport component**. It is **not** the requested completed
`IsoNavigationPlayerController`, and must not be described as closing the last
21 DiscMenu or 3 interactive-ISO Javac diagnostics. It is intentionally not
silently installed in place of the existing ordinary IsoMediaSource.

## Implemented source

- `native/disc_jni.cpp`: actual public libbluray calls, independent handle registry,
  reference-counted in-flight ownership, serialized native operations, bounded
  reads, retired-handle rejection, and idempotent closing. No decode/render player
  is created. Menu-call/key acceptance is not a claim that a menu was displayed.
- `java/HdmvNavigationSession.java`: actual JNI owner, UTF-8 local paths,
  atomic retirement, interruption-aware idle wait, true native event pairs and
  overflow-safe presentation-time conversion.
- `java/M2tsPacketReader.java`: incremental 192-to-188 byte framing with exact
  payload preservation, invalid-sync rejection, and partial-packet rejection.
- `java/HdmvNavigationDataSource.java`: explicit one-shot Exo transport owner,
  real BaseDataSource transfer lifecycle, event delivery, terminal error latch,
  and an explicit demux-reset exception for upstream seek/discontinuity/stop.

No key material, decryption support, content-protection alteration, UO override,
external player switch, old AAR, or binary payload is included.

## Actually tested here

Run from this directory:

```sh
python3 tests/run_local.py
```

Requirements: an existing local JDK 11+ (tested 21.0.12.1), a C++17 compiler
(tested GCC 14.2.0), and the existing Linux `libbluray.so.2` (tested 1.3.4).
The command does not download anything, access GitHub, or invoke Actions.

Actual results: 70 session/JNI/framing assertions + 19 DataSource assertions;
four independently compiled mutations are rejected. The normal native component
is real JNI linked to the installed libbluray, not a fake native implementation.

The local test uses a **public ABI declaration excerpt** from pinned libbluray
1.4.1, because the container has the runtime library but not its developer header.
That excerpt contains no mock function implementation. The test binary is linked
to **Linux libbluray 1.3.4**, not the required Android libbluray 1.4.1.

The exact fixed upstream `BaseDataSource.java` is compiled and Git-blob checked.
Other Android/Media3/Guava types in `tests/api-fixtures` are **test-only API
fixtures**. This is not an Android SDK/AGP/AAR compilation.

`tests/author_disc.py` authors its own unencrypted BDMV index/MovieObject with a
legal HDMV NOP instruction. It contains **no movie playlist or copyrighted media**.
The real VM produces title events; the later real no-playlist read error is
expected and checked, not treated as successful playback. Packet-conversion
checks separately use locally generated synthetic M2TS packets.

## Product gaps: still open

1. **Same-run Android producer and strict packaging**: bind the existing pinned
   libbluray 1.4.1 prefix and complete upstream headers, compile this JNI for both
   Android ABIs, resolve exact transitive dependencies, and extend the existing
   same-run AAR/native inventory with source/license/hash proofs. No candidate
   Android library was built or packed here. Existing ABI/ELF/16 KiB gates stay.
2. **Exo control and timeline handoff**: the fixed TV expects
   `androidx.media3.exoplayer.iso.IsoNavigationPlayerController`. It still needs
   actual event-to-player timeline/period resets, seek/retry semantics, clock
   feedback, current-source generation binding and correct media ownership.
   The transport deliberately rejects arbitrary byte seeks instead of pretending
   they are equivalent to a navigation-VM seek. It must not be installed as a
   drop-in stock progressive source before this handoff is implemented.
3. **Menus and shared state**: connect actual HDMV overlay callbacks and presentation
   to the view, then publish the existing common DiscMenuState and open completion
   only from the correct current native session. The current component does not
   claim visible-menu, pointer, subtitle, end-trim, or A/V playback correctness.
4. **BD-J**: author runtime sources are publicly available, so it is incorrect to
   say there is no legal source. A compatible same-source 1.4.1/OpenJDK runtime,
   verified payloads, actual host-signed runtime module, VM lifecycle and Exo/native
   integration still need binding. This component rejects BD-J activation rather
   than returning a fabricated ready status.
5. **DVD and all product verification**: DVD navigation, actual UDF ISO reads,
   actual audiovisual fixtures, full Android host compilation, device input/menu
   rendering, both ARM APKs, install/update and signature checks are not tested.

No deduction is made from the last actual 44 independent host diagnostics.
The last run's apt failure does not prove any host Javac result.

## Files and provenance

`local-evidence.json` and `local-test-output.txt` record this session's actual tests.
`SOURCE-NOTICE.md` lists source identities and licenses. `SHA256SUMS` records the
text bundle. `repository-additions.patch` adds the component/evidence only; it does
not edit existing source, workflow, pins, triggers, signing or protected-content
code. Landing its files does **not** activate this component or complete integration.
