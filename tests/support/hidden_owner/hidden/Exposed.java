package surface;

interface Hidden {
  default int number() { return 17; }
}

public interface Exposed extends Hidden {
  static Exposed make() { return new Exposed() {}; }
}
