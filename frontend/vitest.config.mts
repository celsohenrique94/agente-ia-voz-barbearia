import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

export default defineConfig({
  plugins: [react()],
  resolve: { tsconfigPaths: true },
  // globals ligado para a Testing Library limpar a tela entre um teste e outro
  test: { environment: "jsdom", globals: true },
});
