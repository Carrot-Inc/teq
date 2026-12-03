public class JavaMain {
  public static void main(String[] args) {
    api.Api a = api.Api.make(20);
    System.out.println(a.twice() + a.n());
    System.out.println(a.pick().apply(1));
    System.out.println(new api.G().greet("java"));
    System.out.println(api.Api.class.getAnnotationsByType(j.R.class).length);
  }
}
