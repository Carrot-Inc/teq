package scala

// The companion declares none of the library's standard instances (`canEqualNumber`, `canEqualOptions`, ...):
// the typer decides `==` itself (typer/prims.rs `can_equal`), where dotty searches those givens.
trait CanEqual[-L, -R]

object CanEqual:
  private final class Derived extends CanEqual[Any, Any]
  private val instance: CanEqual[Any, Any] = new Derived
  def derived: CanEqual[Any, Any] = instance
