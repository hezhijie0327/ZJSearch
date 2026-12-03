// The family dependency gate: @hezhijie0327/zjdesign must follow the
// `latest` dist-tag — the package publishes on every main push and the
// family consumes the newest build. A pinned version silently freezes the
// family design; this gate fails the lint until the spec reads "latest".
import { readFileSync } from "node:fs";
import process from "node:process";

const pkg = JSON.parse(readFileSync(new URL("../package.json", import.meta.url), "utf8"));
const spec = pkg.dependencies?.["@hezhijie0327/zjdesign"] ?? pkg.devDependencies?.["@hezhijie0327/zjdesign"];

if (spec !== "latest") {
  console.error(
    `audit-zjdesign: "@hezhijie0327/zjdesign" is "${spec}" — must be "latest" (the family consumes the newest release)`,
  );
  process.exit(1);
}
console.log('audit-zjdesign: ok — @hezhijie0327/zjdesign follows "latest"');
