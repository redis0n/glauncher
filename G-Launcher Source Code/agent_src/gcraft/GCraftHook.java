package gcraft;

import java.io.File;
import java.io.FileInputStream;
import java.io.InputStream;
import java.nio.file.Path;

public final class GCraftHook {
    private static volatile String customSplashPath = System.getProperty("gcraft.splash.png", "");

    public static boolean allowFlag(Object flag) {
        if (flag == null) return false;
        String name = flag.toString();
        return "SERVERS_ALLOWED".equals(name) || "CHAT_ALLOWED".equals(name);
    }

    public static InputStream tryOpenPath(Path path) {
        if (path == null) return null;
        return tryOpenName(path.toString());
    }

    public static InputStream tryOpenName(String name) {
        if (name == null) return null;
        String norm = name.replace('\\', '/');
        if (norm.endsWith("assets/minecraft/textures/gui/title/mojangstudios.png")) {
            String target = customSplashPath;
            if (target == null || target.isEmpty()) {
                target = System.getProperty("gcraft.splash.png", "");
            }
            if (target != null && !target.isEmpty()) {
                File f = new File(target);
                if (f.isFile()) {
                    try {
                        return new FileInputStream(f);
                    } catch (Throwable ignored) {
                    }
                }
            }
        }
        return null;
    }
}
