// The running JDK's class path, including JDK images distributed without jmods.
import java.io.*;
import java.lang.module.*;
import java.nio.charset.StandardCharsets;
import java.util.spi.ToolProvider;
import java.util.*;

class JdkClasses {
    public static void main(String[] args) throws IOException {
        var owners = new HashMap<String, ModuleReader>();
        var output = new BufferedWriter(new OutputStreamWriter(System.out));
        for (var module : ModuleFinder.ofSystem().findAll()) {
            var reader = module.open();
            var exported = new HashSet<String>();
            for (var e : module.descriptor().exports())
                if (!e.isQualified()) exported.add(e.source());
            try (var entries = reader.list()) {
                for (var it = entries.iterator(); it.hasNext();) {
                    String file = it.next();
                    if (file.endsWith(".class") && !file.equals("module-info.class")) {
                        if (owners.put(file, reader) != null)
                            throw new IOException("duplicate JDK class " + file);
                        output.write(file.substring(0, file.length() - 6));
                        var pkg = file.substring(0, file.lastIndexOf('/')).replace('/', '.');
                        output.write(exported.contains(pkg) ? "\tpublic" : "\tinternal");
                        output.newLine();
                    }
                }
            }
        }
        output.newLine();
        output.flush();
        var input = new BufferedReader(new InputStreamReader(System.in));
        var javap = ToolProvider.findFirst("javap").orElseThrow();
        String request;
        while ((request = input.readLine()) != null) {
            String[] parts = request.split("\\t");
            byte[] bytes;
            if (parts[0].equals("javap")) {
                var buffer = new ByteArrayOutputStream();
                var writer = new PrintWriter(buffer, true, StandardCharsets.UTF_8);
                int status = javap.run(writer, writer, Arrays.copyOfRange(parts, 1, parts.length));
                if (status != 0)
                    throw new IOException("javap exit " + status + ": " + buffer.toString(StandardCharsets.UTF_8));
                bytes = buffer.toByteArray();
            } else {
                String file = parts[1] + ".class";
                try (var entry = owners.get(file).open(file).orElseThrow()) {
                    bytes = entry.readAllBytes();
                }
            }
            output.write(Base64.getEncoder().encodeToString(bytes));
            output.newLine();
            output.flush();
        }
    }
}
