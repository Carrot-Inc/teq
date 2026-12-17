// A method whose parameter is by-name, its own type fully defined, expanded against a function type
// that is not: the expansion declares the method's parameter types, the by-name one as it is (dotty's
// `adaptNoArgs` gives it the arity 0, Typer.scala 4915 to 4919; EtaExpansion.scala 303 to 305), so it
// is a `(=> String) => Option[String]` where a function of a `String` is required. scalac 3.8.4
// rejects each of the three (E007, at the method's name); against the fully defined
// `String => Option[String]` and with a type parameter of its own to infer the method is expanded
// (tests/cases/eta_by_name_inferred.scala, tests/cases/overload_pretyped_method_reference.scala).
def mono(a: => String): Option[String] = Some(a)
@main def run(): Unit =
  println(List("a").map(mono)) // expect: Found:    (=> String) => Option[String]
  val f: Int => String = _.toString
  println(f.andThen(mono)(1)) // expect: Found:    (=> String) => Option[String]
  // The alternatives of `PartialFunction.andThen` agree on a function of a `String`, which the
  // method is expanded against before one is chosen (`pretypeArgs`): a `String => ?`, not fully defined.
  val recover: PartialFunction[Int, String] = { case 1 => "one" }
  println(recover.andThen(mono)(1)) // expect: Found:    (=> String) => Option[String]
// expect: 3 errors found
