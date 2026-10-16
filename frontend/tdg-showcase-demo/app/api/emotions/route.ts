import { NextRequest, NextResponse } from "next/server";

const BACKEND_URL = (process.env.BACKEND_API_URL || "http://127.0.0.1:8000").replace(/\/$/, "");

function getAuthCookie(request: NextRequest): string | null {
  const token = request.cookies.get("mywellbeing_session")?.value;
  return token ? `mywellbeing_session=${token}` : null;
}

export async function GET(request: NextRequest) {
  try {
    const authCookie = getAuthCookie(request);
    if (!authCookie) {
      return NextResponse.json({ detail: "Not authenticated" }, { status: 401 });
    }

    const searchParams = request.nextUrl.searchParams;
    const start_date = searchParams.get("start_date");
    const end_date = searchParams.get("end_date");
    const limit = searchParams.get("limit") || "100";

    const params = new URLSearchParams();
    if (start_date) params.set("start_date", start_date);
    if (end_date) params.set("end_date", end_date);
    params.set("limit", limit);

    const response = await fetch(`${BACKEND_URL}/emotions?${params}`, {
      headers: {
        "Cookie": authCookie,
        "Content-Type": "application/json",
      },
    });

    if (!response.ok) {
      const error = await response.json();
      return NextResponse.json(error, { status: response.status });
    }

    const data = await response.json();
    return NextResponse.json(data);
  } catch (error) {
    console.error("Error fetching emotions:", error);
    return NextResponse.json({ detail: "Internal server error" }, { status: 500 });
  }
}

export async function POST(request: NextRequest) {
  try {
    const authCookie = getAuthCookie(request);
    if (!authCookie) {
      return NextResponse.json({ detail: "Not authenticated" }, { status: 401 });
    }

    const body = await request.json();

    const response = await fetch(`${BACKEND_URL}/emotions`, {
      method: "POST",
      headers: {
        "Cookie": authCookie,
        "Content-Type": "application/json",
        ...(request.headers.has("origin")
          ? { Origin: request.headers.get("origin")! }
          : {}),
      },
      body: JSON.stringify(body),
    });

    if (!response.ok) {
      const error = await response.json();
      return NextResponse.json(error, { status: response.status });
    }

    const data = await response.json();
    return NextResponse.json(data);
  } catch (error) {
    console.error("Error creating emotion:", error);
    return NextResponse.json({ detail: "Internal server error" }, { status: 500 });
  }
}