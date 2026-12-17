import { defineConfig } from "orval";

export default defineConfig({
  smartfix: {
    input: {
      target: "./openapi.json",
    },
    output: {
      mode: "tags-split",
      target: "./src/api/generated/endpoints.ts",
      schemas: "./src/api/generated/models",
      client: "axios-functions",
      httpClient: "axios",
      override: {
        mutator: {
          path: "./src/api/client/axios-instance.ts",
          name: "customInstance",
        },
      },
    },
  },
});
