import { NextResponse } from "next/server";
import { TREASURY_KEY, TREASURY_URL } from "@/lib/endpoints";

const ACCOUNTS = ["operating-cash", "accounts-payable", "vendor-expense"];

export async function GET() {
  const balances = await Promise.all(
    ACCOUNTS.map(async (code) => {
      const res = await fetch(`${TREASURY_URL}/v1/accounts/${code}/balance`, {
        headers: { Authorization: `Bearer ${TREASURY_KEY}` },
        cache: "no-store",
      });
      return res.ok ? res.json() : { account_code: code, error: res.status };
    })
  );
  return NextResponse.json({ balances });
}
