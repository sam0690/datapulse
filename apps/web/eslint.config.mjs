import { dirname } from "path";
import { fileURLToPath } from "url";
import { FlatCompat } from "@eslint/eslintrc";

const __filename = fileURLToPath(import.meta.url);
const __dirname = dirname(__filename);

const compat = new FlatCompat({
  baseDirectory: __dirname,
});

const eslintConfig = [
  ...compat.extends("next/core-web-vitals", "next/typescript"),
  {
    ignores: [
      "node_modules/**",
      ".next/**",
      "out/**",
      "build/**",
      "next-env.d.ts",
    ],
  },
  // Requests live in features/<area>/service.ts and paths in lib/api/paths.ts (see README.md).
  {
    files: ["{app,components,features,lib}/**/*.{ts,tsx}"],
    ignores: ["features/*/service.ts", "lib/api/**", "**/*.test.*"],
    rules: {
      "no-restricted-imports": ["error", { paths: [{ name: "@/lib/api/client", message: "Call the API from features/<area>/service.ts." }] }],
    },
  },
  {
    files: ["{app,components,features,lib}/**/*.{ts,tsx}"],
    ignores: ["lib/api/**", "**/*.test.*"],
    rules: {
      "no-restricted-syntax": [
        "error",
        { selector: "Literal[value=/\\u002Fapi\\u002Fv1/]", message: "Add the path to lib/api/paths.ts and use apiPaths." },
        { selector: "TemplateElement[value.raw=/\\u002Fapi\\u002Fv1/]", message: "Add the path to lib/api/paths.ts and use apiPaths." },
      ],
    },
  },
];

export default eslintConfig;
