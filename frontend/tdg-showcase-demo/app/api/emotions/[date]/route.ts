import { NextRequest, NextResponse } from "next/server";

const BACKEND_URL = (process.env.BACKEND_API_URL || "http://127.0.0.1:8000").replace(/\/$/, "");

function getAuthCookie(request: NextRequest): string | null {
  const token = request.cookies.get("mywellbeing_session")?.value;
  return token ? `mywellbeing_session=${token}` : null;
}

interface RouteParams {
  params: Promise<{ date: string }>;
}

export async function DELETE(request: NextRequest, { params }: RouteParams) {
  try {
    const authCookie = getAuthCookie(request);
    if (!authCookie) {
      return NextResponse.json({ detail: "Not authenticated" }, { status: 401 });
    }

    const { date } = await params;

    const response = await fetch(`${BACKEND_URL}/emotions/${date}`, {
      method: "DELETE",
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
    console.error("Error deleting emotion:", error);
    return NextResponse.json({ detail: "Internal server error" }, { status: 500 });
  }
}