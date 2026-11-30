import dotty.tools.dotc.Main;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.List;

public class RowCompiler {
    public static void main(String[] args) throws Exception {
        Path work = Path.of(args[0]);
        for (String job : Files.readAllLines(work.resolve("jobs"))) {
            String[] fields = job.split("\t", 2);
            String[] groups = fields[1].split("\u001e");
            List<String> diagnostics = new ArrayList<>();
            List<String> exits = new ArrayList<>();
            for (int i = 0; i < groups.length; i++) {
                var reporter = new OracleCapture.Recorder(i, diagnostics);
                var result = Main.process(groups[i].split("\u001f"), reporter, null);
                exits.add(result.hasErrors() ? "1" : "0");
                if (result.hasErrors()) break;
            }
            Files.write(work.resolve(fields[0] + ".jsonl"), diagnostics);
            Files.write(work.resolve(fields[0] + ".status"), exits);
        }
    }
}
