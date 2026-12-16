# jUPnP 3.0.6: separate upstream CI build input

The standalone Maven artifact in
[m2/org/jupnp/org.jupnp/3.0.6](../../../m2/org/jupnp/org.jupnp/3.0.6)
is the unmodified upstream **org.jupnp:org.jupnp:3.0.6** JAR distributed
by Maven Central. It is 709,750 bytes with SHA-256
0067d10854ddb0027b6cfa61ce960229093e5ea6f7f1699e1bf853f0d1b442ab.
The checkout copy avoids an unnecessary download of those same locked
bytes in CI; it does not change the dependency version, publisher, or
digest.

The separate, unmodified **org.jupnp:org.jupnp.android:3.0.6** companion is at
[m2/org/jupnp/org.jupnp.android/3.0.6](../../../m2/org/jupnp/org.jupnp.android/3.0.6).
It is 17,506 bytes with SHA-256
cb83fa538cfe07908db5f53b45742dc8f61aed8c7432fb749ee994201d2bd9db.
It is the exact publisher-locked Android artifact, not a rebuild or an APK.

## Corresponding source

The corresponding upstream core and Android source and build files are supplied
under [source/](source/), with exact paths and hashes listed in
[SOURCE-PROJECTION.json](SOURCE-PROJECTION.json). They were taken without
modification from [the upstream 3.0.6 release commit](https://github.com/jupnp/jupnp/tree/c7e1a0cb71adc1712d3ebff2c9b665fb5995f9e5).
The projection includes both modules' complete src/main and POMs, the root
files, Maven wrapper/configuration and module POMs, build tooling, and
bnd configuration. The linked upstream commit provides the full
repository, including other modules, tests, and site sources.
Each module has the exact same POM as its publisher's JAR. Every class
maps to a supplied Java source file; the Android JAR also contains the
unmodified upstream ProGuard resource supplied here. These are source
correspondence checks, not claims of reproducible binary builds.

## Licenses and original notices

These separately supplied upstream components remain under
[CDDL 1.0](LICENSE-CDDL-1.0.txt); it is not relicensed under the main
project license. The upstream [license file](source/LICENSE.txt) and all
file notices are unchanged. The Apache-licensed material in the
[original HexBin.java source](source/bundles/org.jupnp/src/main/java/org/jupnp/util/io/HexBin.java)
retains its original CDDL and Apache notices; the
[Apache License 2.0 text](LICENSE-Apache-2.0.txt) is also provided.
No combined APK is included in this distribution; this notice does not
grant permission to distribute such an APK.
