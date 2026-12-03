// A comparison's state given back: the binders of a pattern's case (the comparer's `case_binders`) dropped at the
// case's end, so that a case binding a type of the name an earlier case of its match bound, which its body names,
// binds its own (kept, the earlier case's binder stands and the name is not found). Before it, expansions of an inline
// method inside and outside a case that binds a type; the binders set aside around an expansion and given back after
// are held by no program (tests/comparer-cells/README.md).
type Head[X] = X match
  case h *: t => h
  case EmptyTuple => Nothing

inline def firstOf[T <: Tuple](t: T): Head[T] = t.productElement(0).asInstanceOf[Head[T]]

@main def main(): Unit =
  val x: Int = firstOf((1, "a"))
  println(x)
  val r = (List(1, 2): Any) match
    case l: List[t] => firstOf((l.size, "n"))
    case _ => 0
  println(r)
  val s: String = firstOf(("s", 2))
  println(s)
  val d = (Some(1): Any) match
    case l: List[t] => "list of " + l.size
    case o: Option[t] =>
      val y: Option[t] = o
      "option " + y.isDefined
    case _ => "other"
  println(d)
