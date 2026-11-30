// Node's bundled parser reads nested calls and the expressions lowered to operators.
const fs = require("node:fs");
const acorn = require("internal/deps/acorn/acorn/dist/acorn");
const [file, instrumented, ...names] = process.argv.slice(2);
const code = fs.readFileSync(file, "utf8");
const ast = acorn.parse(code, {ecmaVersion: "latest"});
const calls = [];
const insertions = [];
const source = n => code.slice(n.start, n.end);
const own = name => names.some(n => name === n || name.startsWith(n + "$") ||
  name.includes("_L" + n + "__") || name.endsWith("_L" + n) ||
  name.includes("_L" + n + ".") || name.includes("_L" + n + "$"));
const member = /(?:^|__|\$\$super\$)(?:equals|hashCode|toString|getClass|isInstanceOf|asInstanceOf|eq|ne|synchronized|clone|finalize|notifyAll|notify|wait|\$eq\$eq|\$bang\$eq|\$hash\$hash)(?:__|\$|$)/;
const helper = /^\$(?:(?:identityHash|hashCode|hash|eq|equals|toStr|str|anyStr|cloneObject|getClass|objectClassName|objectClone|classOf|asS|doubleEquals|doubleHash|longHash|longHashCode|strHash)$|(?:as|is)(?:ArrayOf)?(?:_|$)|dp_(?:equals|hashCode|toString)__)/;

function lowered(n) {
  const target = source(n);
  if (n.type === "Identifier") return helper.test(target) || member.test(target);
  if (n.type !== "MemberExpression") return false;
  const name = n.property.name || "";
  return member.test(name) || target === "Object.is" || name === "getClassOf" ||
    (/^\$m_sr_Statics\$\(\)\./.test(target) && /^(anyHash|mix|mixLast|finalizeHash|longHash|doubleHash|floatHash)__/.test(name)) ||
    /^\$m_sr_ScalaRunTime\$\(\)\._toString__/.test(target);
}

const reflective = /^(?:applyDynamic|selectDynamic)(?:__|\$|$)/;

function reflectiveArgument(call) {
  const callee = call.callee;
  if (callee.type === "MemberExpression") {
    const name = callee.computed ? callee.property.value : callee.property.name;
    if (reflective.test(name)) return call.arguments[0];
    if (name === "call" && callee.object.type === "MemberExpression" && reflective.test(callee.object.property.name))
      return call.arguments[1];
  } else if (callee.type === "Identifier") {
    if (reflective.test(callee.name)) return call.arguments[0];
    const method = /^\$(f|p|s|ps)_.+?__(applyDynamic|selectDynamic)__/.exec(callee.name);
    if (method) return call.arguments[method[1] === "f" || method[1] === "p" ? 1 : 0];
  }
}

function walk(n, scope, active, parent) {
  if (n.type === "ClassDeclaration") {
    scope = n.id.name;
    active = own(scope);
  }
  if (n.type === "AssignmentExpression" && n.right.type === "FunctionExpression") {
    scope = source(n.left);
    active = own(scope);
    if (active && lowered(n.left)) insertions.push([n.right.body.start + 1, scope]);
  }
  if (n.type === "MethodDefinition" || n.type === "FunctionDeclaration") {
    const method = n.type === "MethodDefinition";
    const name = method ? source(n.key) : n.id.name;
    scope = method ? scope + "." + name : name;
    active = method ? active : own(name) && !helper.test(name);
    if (active && member.test(name)) {
      const body = method ? n.value.body : n.body;
      insertions.push([body.start + 1, scope]);
    }
  }
  if (active) {
    const arg = n.type === "CallExpression" && reflectiveArgument(n);
    if (arg) {
      calls.push([scope, "reflective", source(n.callee), arg.type === "Literal" ? arg.value : source(arg)]);
    } else if (n.type === "CallExpression" && lowered(n.callee)) {
      const target = source(n.callee);
      const kind = n.callee.type === "MemberExpression" ? "method" : "function";
      calls.push([scope, kind, target]);
    } else if (n.type === "BinaryExpression" && ["===", "!==", "instanceof"].includes(n.operator)) {
      calls.push(n.operator === "instanceof" ? [scope, "operator", n.operator, source(n.right)] : [scope, "operator", n.operator]);
    } else if (n.type === "MemberExpression" && n.property.name === "toString" && parent.callee !== n) {
      calls.push([scope, "property", source(n)]);
    }
  }
  for (const value of Object.values(n)) {
    if (value && value.type) walk(value, scope, active, n);
    else if (Array.isArray(value)) for (const child of value) if (child && child.type) walk(child, scope, active, n);
  }
}

walk(ast, "", false, {});
let marked = code;
for (const [at, name] of insertions.sort((a, b) => b[0] - a[0])) {
  marked = marked.slice(0, at) + "$rootMemberBody(" + JSON.stringify(name) + ");" + marked.slice(at);
}
function $rootMemberBody(target) {
  process.stderr.write("@body " + target + "\n");
}
fs.writeFileSync(instrumented, marked + "\n" + $rootMemberBody.toString() + "\n");
process.stdout.write(JSON.stringify(calls));
