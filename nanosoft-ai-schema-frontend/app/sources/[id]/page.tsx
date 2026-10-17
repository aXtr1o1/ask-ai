import { SourceDetailScreen } from "../../screens/SourceDetailScreen";

export default async function SourceDetailPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return <SourceDetailScreen sourceId={id} />;
}
