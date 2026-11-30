import dotty.tools.dotc.Main;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.Executors;
import java.util.concurrent.TimeUnit;

/** One compiler invocation per source, with the board's reporter and Driver.main's exit status. */
public class Capture {
    public static void main(String[] args) throws Exception {
        Path raw = Path.of(args[1]);
        int seconds = Integer.parseInt(args[2]);
        var worker = Executors.newSingleThreadExecutor(r -> {
            Thread thread = new Thread(r);
            thread.setDaemon(true);
            return thread;
        });
        try {
            for (String row : Files.readAllLines(Path.of(args[0]))) {
                String[] fields = row.split("\t", 2);
                String cell = fields[0];
                String[] options = fields[1].split("\u001f");
                List<String> diagnostics = new ArrayList<>();
                var reporter = new OracleCapture.Recorder(0, diagnostics);
                try {
                    boolean errors = worker.submit(() -> Main.process(options, reporter, null).hasErrors())
                            .get(seconds, TimeUnit.SECONDS);
                    Files.writeString(raw.resolve(cell + ".exit"), errors ? "1" : "0");
                    Files.write(raw.resolve(cell + ".jsonl"), diagnostics);
                } catch (Exception ex) {
                    throw new IllegalStateException("scalac failed compiling " + cell, ex);
                }
            }
        } finally {
            worker.shutdownNow();
        }
    }
}
