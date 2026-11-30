import java.lang.instrument.ClassFileTransformer;
import java.lang.instrument.Instrumentation;
import java.security.ProtectionDomain;
import jdk.internal.org.objectweb.asm.*;

public class Bodies {
    private static final java.util.Set<String> members = java.util.Set.of(
        "$eq$eq", "$bang$eq", "$hash$hash", "equals", "hashCode", "toString", "getClass",
        "isInstanceOf", "asInstanceOf", "$isInstanceOf$", "$asInstanceOf$", "eq", "ne",
        "synchronized", "clone", "finalize", "notify", "notifyAll", "wait");

    public static void premain(String ignored, Instrumentation vm) {
        vm.addTransformer(new ClassFileTransformer() {
            @Override public byte[] transform(ClassLoader loader, String name, Class<?> old,
                                              ProtectionDomain domain, byte[] bytes) {
                if (loader == null || name == null || name.contains("/") || name.startsWith("Bodies"))
                    return null;
                ClassReader reader = new ClassReader(bytes);
                ClassWriter writer = new ClassWriter(reader, ClassWriter.COMPUTE_MAXS);
                reader.accept(new ClassVisitor(Opcodes.ASM8, writer) {
                    @Override public MethodVisitor visitMethod(int access, String method, String desc,
                                                              String signature, String[] exceptions) {
                        MethodVisitor body = super.visitMethod(access, method, desc, signature, exceptions);
                        String base = method.replaceFirst("\\$extension$|\\$$", "").replaceFirst("^.*\\$\\$super\\$", "");
                        if (!members.contains(base)) return body;
                        return new MethodVisitor(Opcodes.ASM8, body) {
                            @Override public void visitCode() {
                                super.visitCode();
                                super.visitFieldInsn(Opcodes.GETSTATIC, "java/lang/System", "err", "Ljava/io/PrintStream;");
                                super.visitLdcInsn("@body " + name + "." + method + desc);
                                super.visitMethodInsn(Opcodes.INVOKEVIRTUAL, "java/io/PrintStream", "println",
                                                      "(Ljava/lang/String;)V", false);
                            }
                        };
                    }
                }, 0);
                return writer.toByteArray();
            }
        });
    }
}
