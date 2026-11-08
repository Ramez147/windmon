// CI guard: src/lib/api-types.ts must match openapi/openapi.json.
import { execFileSync } from "node:child_process";
import { mkdtempSync, readFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

const output = join(mkdtempSync(join(tmpdir(), "api-types-")), "api-types.ts");
execFileSync("npx", ["openapi-typescript", "openapi/openapi.json", "-o", output], { stdio: "ignore" });
if (readFileSync(output, "utf8") !== readFileSync("src/lib/api-types.ts", "utf8")) {
  console.error("src/lib/api-types.ts is out of date. Run: npm run gen:api");
  process.exit(1);
}
console.log("API types are up to date.");
