// Allure 3 reads the categories from here.  Allure 2 takes config/categories.json
// itself, from the results folder, where tests/conftest.py copies it.
import { existsSync, readFileSync } from "node:fs";

const file = new URL("config/categories.json", import.meta.url);
export default existsSync(file) ? { categories: JSON.parse(readFileSync(file, "utf-8")) } : {};
