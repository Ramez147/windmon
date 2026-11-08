// Starts the standalone build with its static assets (next start does not support standalone).
import { cpSync, existsSync } from "node:fs";

cpSync(".next/static", ".next/standalone/.next/static", { recursive: true });
if (existsSync("public")) cpSync("public", ".next/standalone/public", { recursive: true });
process.env.PORT ??= "3000";
process.env.HOSTNAME = "0.0.0.0"; // Docker presets HOSTNAME to the container id
await import(new URL("../.next/standalone/server.js", import.meta.url).href);
