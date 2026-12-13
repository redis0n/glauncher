package gcraft;

import java.io.File;
import java.lang.instrument.ClassFileTransformer;
import java.lang.instrument.Instrumentation;
import java.security.ProtectionDomain;
import java.util.jar.JarFile;
import org.objectweb.asm.ClassReader;
import org.objectweb.asm.ClassVisitor;
import org.objectweb.asm.ClassWriter;
import org.objectweb.asm.Label;
import org.objectweb.asm.MethodVisitor;
import org.objectweb.asm.Opcodes;

public final class GCraftAgent {
    public static void premain(String agentArgs, Instrumentation inst) {
        inst.addTransformer(new SplashTransformer(), true);
        try {
            inst.retransformClasses(java.nio.file.Files.class);
        } catch (Throwable ignored) {
        }
        try {
            inst.retransformClasses(java.lang.ClassLoader.class);
        } catch (Throwable ignored) {
        }
        try {
            inst.retransformClasses(java.lang.Class.class);
        } catch (Throwable ignored) {
        }
    }

    private static final class SplashTransformer implements ClassFileTransformer {
        @Override
        public byte[] transform(
                ClassLoader loader,
                String className,
                Class<?> classBeingRedefined,
                ProtectionDomain protectionDomain,
                byte[] classfileBuffer) {
            if (!"java/nio/file/Files".equals(className)
                    && !"java/lang/ClassLoader".equals(className)
                    && !"java/lang/Class".equals(className)
                    && !"com/mojang/authlib/minecraft/UserApiService$UserProperties".equals(className)
                    && !"com/mojang/authlib/minecraft/OfflineSocialInteractions".equals(className)
                    && !"com/mojang/authlib/yggdrasil/YggdrasilSocialInteractionsService".equals(className)) {
                return null;
            }
            try {
                ClassReader cr = new ClassReader(classfileBuffer);
                ClassWriter cw = new ClassWriter(cr, ClassWriter.COMPUTE_FRAMES);
                ClassVisitor cv = new ClassVisitor(Opcodes.ASM9, cw) {
                    @Override
                    public MethodVisitor visitMethod(
                            int access, String name, String descriptor, String signature, String[] exceptions) {
                        MethodVisitor mv = super.visitMethod(access, name, descriptor, signature, exceptions);
                        if ("java/nio/file/Files".equals(className)
                                && "newInputStream".equals(name)
                                && "(Ljava/nio/file/Path;[Ljava/nio/file/OpenOption;)Ljava/io/InputStream;".equals(descriptor)) {
                            return new HookMethodVisitor(mv, true, true);
                        }
                        if (("java/lang/ClassLoader".equals(className) || "java/lang/Class".equals(className))
                                && "getResourceAsStream".equals(name)
                                && "(Ljava/lang/String;)Ljava/io/InputStream;".equals(descriptor)) {
                            return new HookMethodVisitor(mv, false, false);
                        }
                        if ("com/mojang/authlib/minecraft/UserApiService$UserProperties".equals(className)
                                && "flag".equals(name)
                                && "(Lcom/mojang/authlib/minecraft/UserApiService$UserFlag;)Z".equals(descriptor)) {
                            return new FlagHookMethodVisitor(mv);
                        }
                        if (("com/mojang/authlib/minecraft/OfflineSocialInteractions".equals(className)
                                || "com/mojang/authlib/yggdrasil/YggdrasilSocialInteractionsService".equals(className))
                                && ("serversAllowed".equals(name) || "chatAllowed".equals(name))
                                && "()Z".equals(descriptor)) {
                            return new ReturnTrueMethodVisitor(mv);
                        }
                        return mv;
                    }
                };
                cr.accept(cv, 0);
                return cw.toByteArray();
            } catch (Throwable t) {
                return null;
            }
        }
    }

    private static final class FlagHookMethodVisitor extends MethodVisitor {
        FlagHookMethodVisitor(MethodVisitor mv) {
            super(Opcodes.ASM9, mv);
        }

        @Override
        public void visitCode() {
            super.visitCode();
            mv.visitVarInsn(Opcodes.ALOAD, 1);
            mv.visitMethodInsn(
                    Opcodes.INVOKESTATIC,
                    "gcraft/GCraftHook",
                    "allowFlag",
                    "(Ljava/lang/Object;)Z",
                    false);
            Label continueLabel = new Label();
            mv.visitJumpInsn(Opcodes.IFEQ, continueLabel);
            mv.visitInsn(Opcodes.ICONST_1);
            mv.visitInsn(Opcodes.IRETURN);
            mv.visitLabel(continueLabel);
        }
    }

    private static final class ReturnTrueMethodVisitor extends MethodVisitor {
        ReturnTrueMethodVisitor(MethodVisitor mv) {
            super(Opcodes.ASM9, mv);
        }

        @Override
        public void visitCode() {
            super.visitCode();
            mv.visitInsn(Opcodes.ICONST_1);
            mv.visitInsn(Opcodes.IRETURN);
        }
    }

    private static final class HookMethodVisitor extends MethodVisitor {
        private final boolean isStatic;
        private final boolean isPath;

        HookMethodVisitor(MethodVisitor mv, boolean isStatic, boolean isPath) {
            super(Opcodes.ASM9, mv);
            this.isStatic = isStatic;
            this.isPath = isPath;
        }

        @Override
        public void visitCode() {
            super.visitCode();
            mv.visitVarInsn(Opcodes.ALOAD, isStatic ? 0 : 1);
            if (isPath) {
                mv.visitMethodInsn(
                        Opcodes.INVOKESTATIC,
                        "gcraft/GCraftHook",
                        "tryOpenPath",
                        "(Ljava/nio/file/Path;)Ljava/io/InputStream;",
                        false);
            } else {
                mv.visitMethodInsn(
                        Opcodes.INVOKESTATIC,
                        "gcraft/GCraftHook",
                        "tryOpenName",
                        "(Ljava/lang/String;)Ljava/io/InputStream;",
                        false);
            }
            mv.visitInsn(Opcodes.DUP);
            Label continueLabel = new Label();
            mv.visitJumpInsn(Opcodes.IFNULL, continueLabel);
            mv.visitInsn(Opcodes.ARETURN);
            mv.visitLabel(continueLabel);
            mv.visitInsn(Opcodes.POP);
        }
    }
}
