// Copies the shared rules into the JavaScript package. Run after editing rules.json.
import { readFileSync, writeFileSync } from "node:fs";

const source = new URL("../python/llmsafeguard/rules.json", import.meta.url);
const target = new URL("../js/rules.js", import.meta.url);
const text = `// Generated from python/llmsafeguard/rules.json by scripts/sync-rules.mjs.\nexport default ${readFileSync(source, "utf8").trim()};\n`;

if (process.argv.includes("--check")) {
  if (readFileSync(target, "utf8").replaceAll("\r\n", "\n") !== text.replaceAll("\r\n", "\n")) {
    console.error("js/rules.js is out of date. Run: npm run sync-rules");
    process.exit(1);
  }
} else {
  writeFileSync(target, text);
}
