import fs from "node:fs";
import path from "node:path";
import { NextResponse } from "next/server";
import { RULES_DIRECTORY } from "@/lib/endpoints";

export async function GET() {
  const files = fs
    .readdirSync(RULES_DIRECTORY)
    .filter((f) => f.endsWith(".cedar") || f.endsWith(".json"))
    .sort()
    .map((name) => ({
      name,
      content: fs.readFileSync(path.join(RULES_DIRECTORY, name), "utf-8"),
    }));
  return NextResponse.json({ files });
}
