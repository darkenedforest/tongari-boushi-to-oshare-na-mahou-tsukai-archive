import { lazy, Suspense, useEffect, useState } from 'react';
import AssetGallery from './AssetGallery';

const ThreeViewer = lazy(() => import('./ThreeViewer'));

export default function ModelArchive({base, stamp}: {base: string; stamp: string}) {
  const [linked, setLinked] = useState<boolean | null>(null);
  useEffect(() => {
    const update = () => setLinked(new URLSearchParams(location.search).has('model'));
    update();
    window.addEventListener('popstate', update);
    return () => window.removeEventListener('popstate', update);
  }, []);
  if (linked === null) return <p role="status">Loading models…</p>;
  if (!linked) return <AssetGallery base={base} stamp={stamp} modelsOnly />;
  return <Suspense fallback={<p role="status">Opening model…</p>}>
    <ThreeViewer manifestUrl={base+'/data/3d-manifest.json'} texturesUrl={base+'/data/3d-textures.json'}
      onLinkedClose={() => setLinked(false)} />
  </Suspense>;
}
