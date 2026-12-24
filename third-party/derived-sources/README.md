# Pinned source inputs for the TV test build

These are **unmodified public source bytes**, not prebuilt AARs/JARs or new dependency versions. The files are selected by the existing source-build recipes and locks. The ordinary TV test build verifies the SHA-256 and Git blob ID of every file (plus locked sizes where recorded) before any network fetch and passes each tree to its existing builder. The builders independently reverify the inputs. No upstream wrapper, publishing script, or test is executed as part of this checkout.

| Input | Original public revision | Existing lock | Files |
| --- | --- | --- | --- |
| RTMP Android | [mcxinyu/LibRtmp-Client-for-Android, f0f713a1c88f72f62f177d035c38cc88a27be8c5](https://github.com/mcxinyu/LibRtmp-Client-for-Android/tree/f0f713a1c88f72f62f177d035c38cc88a27be8c5) | `scripts/media-source/app-rtmp.lock` | 29 |
| Sardine Android | [thegrizzlylabs/sardine-android, d0af7ae8e7ee0654a763c4c6f638a5e98b1782e9](https://github.com/thegrizzlylabs/sardine-android/tree/d0af7ae8e7ee0654a763c4c6f638a5e98b1782e9) | `scripts/media-source/sardine-source.lock` | 93 |
| NanoJSON | [TeamNewPipe/nanojson, e9d656ddb49a412a5a0a5d5ef20ca7ef09549996](https://github.com/TeamNewPipe/nanojson/tree/e9d656ddb49a412a5a0a5d5ef20ca7ef09549996) | `scripts/media-source/nanojson-source.lock` | 14 |

The RTMP source includes its upstream Apache-2.0 LICENSE and embedded librtmp LGPL-2.1-or-later COPYING and build inputs. Sardine includes the original Apache-2.0 LICENSE and retains all source notices; the adjacent attribution is the same as the existing independent source recipe. NanoJSON's 14 implementation files retain their original Apache-2.0 headers; the adjacent LICENSE is the exact Apache-2.0 text already pinned by the existing recipe. As before, its unlicensed documentation-only `package-info.java` is not a build input.

Each `source/` subtree is exactly its original lock inventory, copied as non-executable source data. These are selected corresponding build sources, not a claim to mirror the entire upstream repositories. The TV-specific build recipes remain in `scripts/media-source/`; bundled-source attribution and redistribution requirements continue to apply to generated artifacts.
