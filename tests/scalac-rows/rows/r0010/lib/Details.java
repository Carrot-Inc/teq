import java.util.*;import java.lang.reflect.*;
public class Details {public static void main(String[] a) throws Exception {
 for (String c:a) {TreeSet<String> out=new TreeSet<>();for(var m:Class.forName(c).getDeclaredMethods())
 if(Set.of("copy","apply","copy$default$1").contains(m.getName()))out.add(Modifier.toString(m.getModifiers())+" "+m.getName()+Arrays.toString(m.getParameterTypes()));
 System.out.println(c+": "+out);}}}
