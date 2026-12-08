"use client";

import React from "react";
import { useParams } from "next/navigation";
import { PlayerShell } from "@/components/lms/player/PlayerShell";

export default function AttemptPlayerPage() {
  const params = useParams<{ courseId: string; attemptId: string }>();
  // Session A3: keyed by the attempt, so the diagnostic's next block (router.replace) starts a fresh player
  return <PlayerShell key={params.attemptId} courseId={params.courseId} attemptId={params.attemptId} />;
}
