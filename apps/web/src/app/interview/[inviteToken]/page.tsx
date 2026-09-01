import type { Metadata } from "next";

import { CandidateInterview } from "./candidate-interview";

export const metadata: Metadata = {
  title: "Sua entrevista | IA-RH",
  description: "Entrevista estruturada com IA e decisão final humana.",
  robots: { index: false, follow: false },
};

type InterviewPageProps = {
  params: Promise<{ inviteToken: string }>;
};

export default async function InterviewPage({ params }: InterviewPageProps) {
  const { inviteToken } = await params;
  return <CandidateInterview inviteToken={inviteToken} />;
}
