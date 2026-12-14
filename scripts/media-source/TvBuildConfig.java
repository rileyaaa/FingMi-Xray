// SPDX-License-Identifier: GPL-3.0-only
import com.android.build.gradle.internal.generators.BuildConfigData;
import com.android.build.gradle.internal.generators.BuildConfigGenerator;
import java.io.IOException;
import java.nio.file.Path;

/** Run the project's own AGP source generator outside the Gradle task graph. */
public final class TvBuildConfig {
    public static void main(String[] args) throws IOException {
        // AGP 9.5.3 GenerateBuildConfig: a single device dimension, application, no custom fields.
        var data = new BuildConfigData.Builder()
            .setOutputPath(Path.of(args[0])).setNamespace(args[1])
            .addBooleanField("DEBUG", args[5].equals("debug"))
            .addStringField("APPLICATION_ID", args[2])
            .addStringField("BUILD_TYPE", args[5])
            .addStringField("FLAVOR", args[6])
            .addStringField("FLAVOR_" + args[7], args[6])
            .addIntField("VERSION_CODE", Integer.parseInt(args[3]))
            .addStringField("VERSION_NAME", args[4])
            .build();
        new BuildConfigGenerator(data).generate();
    }
}
