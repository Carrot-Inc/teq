//> using options -Werror
// A warning both compilers give (a pure expression in statement position), refused under -Werror: the suite's check
// that the runner's --werror reaches teq (README.md, rule 4).
object Probe {
  def f: Int = { 1; 2 }
}
