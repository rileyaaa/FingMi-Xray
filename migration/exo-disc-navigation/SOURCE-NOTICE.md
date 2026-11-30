# Source and license record

New component, fixture generator, tests and documentation: GPL-3.0-only.
This is a source-only work bundle; no binary is redistributed.

## Existing fixed project sources examined via the GitHub connector

Repository base: rileyaaa/FingMi-Xray@aa246b2df8c05f6d3f5bc5bbc37baf20f5093328.

- `migration/mpv-disc-menu-command/project.py`: a5d1bde884b7e76fb5bc8caf852b9cc1e8a2a5ec.
- `migration/mpv-disc-menu-command/MpvDiscMenuState.java`: e3ca4ab7a0fc4fedb7b457c8a11f68ad34938365.
- `migration/iso-motion-playback/iso-row.json`: 6b2eb5ea3499fbf6fde740b57c9539cc4d9bab8c.
- `migration/iso-disc-preparation/IsoDiscPreparation.java`: ac036d0026df065ab343161fd1cda8c9fc70f94a.
- Existing native dependency manifest: 785f1fd46ac29203dba8fea21c98cfa45d2ccc9d.

These remain unchanged. Existing common/MPV implementation is not replaced.

## Media3 production interface

FongMi/media@3c2cbe8ac742c2fe15eff52f03eeb3b1b648848d, Apache-2.0:

- `libraries/datasource/src/main/java/androidx/media3/datasource/BaseDataSource.java`:
  e5d7fd4e779e1f6729012ef8b1ffd56ac41f9224. Exact original included in the local
  compilation fixture; copyright and license header preserved.
- `DataSource.java`: fc93269055c2a260549ed348b50c18cdb0879c4d. Interface checked;
  minimal other API declarations are explicitly test-only, not copies of runtime
  implementations.
- `IsoMediaSource.java`: e126d2897a460eb5ad92bdd6696430993cddb8f9.
- `IsoParseLoadable.java`: 12c3a1c2a79aab85b04988108c17cedf2a46bfc8.
- `IsoParsedMedia.java`: abde0776b7627f8faca09adc569a40e567909234.

The ordinary title/edition path above is not an interactive disc VM and is not
silently substituted for one.

## Native libbluray API and test authoring reference

The project's already recorded source mirror is
NoMercy-CI-Mirrors/libbluray@7d94f2660af5bfc16015291a03539329135c18f1.
The pinned source archive is libbluray 1.4.1, SHA-256
76b5dc40097f28dca4ebb009c98ed51321b2927453f75cc72cf74acd09b9f449.
License: LGPL-2.1-or-later; upstream COPYING blob
20fb9c7da21cb5a29e10f614a03661a935181652.

- `src/libbluray/bluray.h`: 19c0f05d3f690618e6a52fa608f03af467ac22de.
- `src/libbluray/keys.h`: 477c95d99d9291c4596c3ac1f2cf8c6086ae3c1c.
- `src/libbluray/bdnav/index_parse.c`: 3d90c8b7494a7b17073b41bb9d978629e377e7f9.
- `src/libbluray/hdmv/mobj_parse.c`: e33f7e7d59f582808af654d943573ba768842d65.

The test header files contain only the used public ABI declarations/constants,
with upstream attribution. The native implementation remains in the genuine
installed libbluray runtime. The independently authored local NOP disc was
constructed from these parser layouts, not copied from a movie or protected disc.

The **local tested runtime version is 1.3.4**, not the pinned Android version.
Its Debian package identity and file hash are in `local-environment.json`.
No claim about equivalent ARM ABI, Android behavior or target integration follows.

## BD-J source discovery, not adoption

FongMi/bdj-runtime@6b4bed40fc8c65480f4e1bedffbfa3be63dd99c0:
README blob 0d7f31604a8d9506922f11eb9501664a6617b271 describes OpenJDK 8u482
Zero sources and independent ARM32/ARM64 runtime candidates. New build utilities
there are GPL-2.0-only unless otherwise specified; OpenJDK and dependency files
retain individual licenses/exceptions. No files, runtime binary, build utility,
or signature are imported from that repository by this bundle.

Fixed FongMi/TV@d3a0b84b24cf6628d72a4dbc2be453875b005536 RuntimeModule.java
(blob db7608c986c22d0a5031827c3eb80c2853d405ad) requires runtime compatibility
`libbluray-1.4.1-openjdk8-zero-v1` and a signer matching the host. A public probe
or runtime ZIP is not evidence of a correctly signed/validated product module.

## License texts

The `licenses` directory contains complete standard license texts from the local
system license collection. They are not claimed to be byte-identical to each
upstream COPYING file. Original source attribution is retained above and in files.


### HDMV IG and source-clock extension

New GPL-3.0-only project sources use the existing LGPL-2.1-or-later public libbluray API. Fixed reference: NoMercy-CI-Mirrors/libbluray@7d94f2660af5bfc16015291a03539329135c18f1; `src/libbluray/decoders/overlay.h` blob 394bf80ee09e5f4a25ed9652e50bc3cd2f141d48, `graphics_controller.c` c837da3ab8ace0472e822de34daa691250b7b29b, `pg_decode.c` 5ccc1fa6c8b372da15586778e82d5afd7a12129a, `src/libbluray/bluray.c` d52dadfdc12e9a8d58ef1ae2b9e38164b8c34568. Existing FongMi/mpv@f964d1495355d5c6626df3de1d3eeb90ddee2aba `stream/stream_bluray.c` blob 7656f9fd733cc40bcfd92abff6c508f4a7052ad0 is a semantics reference only; no MPV substitution. Local public header excerpt and Android graphics fixtures are test-only. No new dependency or binary. Production verifies the actual installed overlay.h against the fixed source.


### HDMV VM ownership and checked seek extension

New GPL-3.0-only source, no dependency added. Target uses existing FongMi/mpv-android@1bf892e3271e73d8649f2d209027f1fb17515d15 `buildscripts/patches/libbluray-1.4.1-checked-seek.patch` blob 1c2b51cc29b6d3b4d60d7cdbeee72eb9aec80478, already pinned in native-media-dependencies.json. Checked API preserves upstream UO handling; no bypass or ambiguous legacy fallback. Existing Linux libbluray 1.3.4 lacks checked export; non-Android branch explicitly rejects, Android branch hard-links. Fixed FongMi/media@3c2cbe8ac742c2fe15eff52f03eeb3b1b648848d references: ProgressiveMediaSource 87aaee8e097eefdca900131c58df0255af173c56, ProgressiveMediaPeriod 6c73c4a3544c068e41cb2c484fa2e4b315778dc6, WrappingMediaSource 9fc3f37093a9401912273a0485dca5a73a976a71, CompositeMediaSource 2640a7fce0e4fc4883b81ed476938a1851c6500d, TsExtractor f46133cc3f6127f683955c04adf5e4560368143f, TimestampAdjuster a63159575c7e3510a758c067c39c774501179829, MediaCodecVideoRenderer 1243860787935d7ce47ab68df3137f2e588e00f2 and DecoderVideoRenderer a0c75a2c9d555deb2a5d5ed4632c26d58694f140 (metadata stream-relative timestamps). These are API/source references; no actual wrapper compilation or renderer binding inferred. No changes to existing license or relink distribution requirements.
