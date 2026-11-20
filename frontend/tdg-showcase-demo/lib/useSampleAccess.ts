"use client";

import { useEffect, useState } from "react";
import { ApiError, fetchCurrentUser } from "@/lib/api-client";

const sampleAccessEmail = "tdg@polyu.edu.hk";

export function useSampleAccess() {
  const [canUseSamples, setCanUseSamples] = useState(false);

  useEffect(() => {
    let active = true;

    fetchCurrentUser()
      .then((user) => {
        if (active) {
          setCanUseSamples(user.email.trim().toLowerCase() === sampleAccessEmail);
        }
      })
      .catch((error: unknown) => {
        if (!active) return;
        if (!(error instanceof ApiError && error.status === 401)) {
          console.error("Unable to verify sample access:", error);
        }
        setCanUseSamples(false);
      });

    return () => {
      active = false;
    };
  }, []);

  return canUseSamples;
}
