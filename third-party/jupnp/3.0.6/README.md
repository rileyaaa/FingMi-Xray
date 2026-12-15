# jUPnP 3.0.6: separate upstream CI build input

The standalone Maven artifact in
[m2/org/jupnp/org.jupnp/3.0.6](../../../m2/org/jupnp/org.jupnp/3.0.6)
is the unmodified upstream **org.jupnp:org.jupnp:3.0.6** JAR distributed
by Maven Central. It is 709,750 bytes with SHA-256
0067d10854ddb0027b6cfa61ce960229093e5ea6f7f1699e1bf853f0d1b442ab.
The checkout copy avoids an unnecessary download of those same locked
bytes in CI; it does not change the dependency version, publisher, or
digest.

## Corresponding source

The corresponding upstream core source and build files are supplied
under [source/](source/), with exact paths and hashes listed in
[SOURCE-PROJECTION.json](SOURCE-PROJECTION.json). They were taken without
modification from [the upstream 3.0.6 release commit](https://github.com/jupnp/jupnp/tree/c7e1a0cb71adc1712d3ebff2c9b665fb5995f9e5).
The projection includes the entire core module's src/main, the root
files, Maven wrapper/configuration and module POMs, build tooling, and
bnd configuration. The linked upstream commit provides the full
repository, including other modules, tests, and site sources.
The core source uses the exact same module POM as the publisher's JAR.
Every class in that JAR maps to a Java source file in the supplied tree.
This is a source correspondence check, not a claim of a reproducible
binary build.

## Licenses and original notices

This separately supplied upstream component remains under
[CDDL 1.0](LICENSE-CDDL-1.0.txt); it is not relicensed under the main
project license. The upstream [license file](source/LICENSE.txt) and all
file notices are unchanged. The Apache-licensed material in the
[original HexBin.java source](source/bundles/org.jupnp/src/main/java/org/jupnp/util/io/HexBin.java)
retains its original CDDL and Apache notices; the
[Apache License 2.0 text](LICENSE-Apache-2.0.txt) is also provided.
No combined APK is included in this distribution; this notice does not
grant permission to distribute such an APK.
