import java.util.*;
public class Inspect {
 public static void main(String[] args) throws Exception {
  for (String c : args) {
   TreeSet<String> names = new TreeSet<>();
   for (var m : Class.forName(c).getDeclaredMethods())
    if (Set.of("copy", "apply", "fromProduct", "hidden").contains(m.getName())) names.add(m.getName());
   System.out.println(c+": "+names);
  }
 }
}
