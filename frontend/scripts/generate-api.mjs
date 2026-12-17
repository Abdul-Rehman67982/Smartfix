import process from "node:process";

if (process.platform === "win32") {
  process.env.NAPI_RS_FORCE_WASI = "error";
}

await import("orval/bin/orval");
