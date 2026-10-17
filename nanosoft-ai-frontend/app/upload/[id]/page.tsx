import { SourceDetailScreen } from "../screens/SourceDetailScreen";

export default async function UploadSourcePage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return <SourceDetailScreen sourceId={id} />;
}
