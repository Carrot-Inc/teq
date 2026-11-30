class Parent { val v: AnyRef = new Object }
class Child extends Parent { def result: super.v.type = new Object }
