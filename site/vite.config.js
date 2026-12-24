import { fileURLToPath } from "node:url";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

const root = fileURLToPath(new URL("..", import.meta.url));

export default defineConfig({
  base: "./", // works at any address, such as username.github.io/LLMsafeguard/
  plugins: [react()],
  resolve: { alias: { llmsafeguard: `${root}/js/index.js` } },
  server: { port: 3000, fs: { allow: [root] } },
});
