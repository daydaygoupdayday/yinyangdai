import { defineConfig } from "vite";
import vue from "@vitejs/plugin-vue";

const proxy = {
  "/api": {
    target: process.env.YINYANGDAI_DEV_ENGINE_URL || "http://127.0.0.1:5175",
    rewrite: (path: string) => path.replace(/^\/api(?=\/)/, ""),
    headers: process.env.YINYANGDAI_DEV_ENGINE_TOKEN ? { "X-Engine-Token": process.env.YINYANGDAI_DEV_ENGINE_TOKEN } : undefined,
  },
};

export default defineConfig({
  plugins: [vue()],
  clearScreen: false,
  server: {
    port: 5174,
    strictPort: true,
    proxy,
  },
  preview: { proxy },
  build: {
    target: ["es2021", "chrome100", "safari13"],
    minify: "esbuild",
    sourcemap: false,
  },
});
