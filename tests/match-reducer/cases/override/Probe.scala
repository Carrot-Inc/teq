trait Parent { type M[X] = X match { case List[a] => a }; def get: M[List[String]] }; class Child extends Parent { override def get: String = "ok" }
