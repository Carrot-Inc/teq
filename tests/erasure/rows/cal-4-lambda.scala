// observe members pvarbottom.Probe focus
package pvarbottom
class Probe {
  def value[A](f: () => A): A = f()
  def focus = value(() => null)
}
