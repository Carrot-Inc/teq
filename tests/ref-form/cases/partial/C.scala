package p.q { object O }
package p {
 import p.q
 class C { val a = q.O; val b = p.q.O }
}
