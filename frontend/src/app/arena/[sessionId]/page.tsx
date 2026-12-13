import { ArenaView } from "@/components/ArenaView";

interface ArenaPageProps {
  params: Promise<{ sessionId: string }>;
}

export default async function ArenaPage({ params }: ArenaPageProps) {
  const { sessionId } = await params;
  return (
    <main>
      <ArenaView sessionId={sessionId} />
    </main>
  );
}
