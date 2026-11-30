public class Parent implements View {
    @Override public String toString() { return "Parent.toString"; }
    @Override public boolean equals(Object value) {
        System.out.println("Parent.equals");
        return true;
    }
    @Override public int hashCode() {
        System.out.println("Parent.hashCode");
        return 17;
    }
}
