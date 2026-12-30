import { useEffect, useState } from 'react';
import { Image as ImageIcon } from 'lucide-react';
import type { GraphicAsset } from '../types';

export function GraphicsTab() {
  const [graphics, setGraphics] = useState<GraphicAsset[]>([]);
  const [selected, setSelected] = useState<GraphicAsset | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    fetch('/api/graphics')
      .then((r) => r.json())
      .then((res: { graphics: GraphicAsset[] }) => setGraphics(res.graphics ?? []))
      .finally(() => setLoading(false));
  }, []);

  if (loading) {
    return <div className="py-12 text-center text-sm text-slate-400">Loading generated graphics...</div>;
  }

  return (
    <div className="space-y-4">
      <div className="rounded-2xl border border-white/10 bg-[#101F32] p-4">
        <div className="flex items-center gap-2">
          <ImageIcon className="h-5 w-5 text-[#F5C542]" />
          <h2 className="text-lg font-bold text-white">Exported Broadcast Graphics & Captions</h2>
        </div>
        <p className="mt-1 text-xs text-[#CBD5E1]">
          Pre-rendered visual artifacts from the repository export directory ({graphics.length} slides).
        </p>
      </div>

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {graphics.map((g) => (
          <div
            key={g.id}
            onClick={() => setSelected(g)}
            className="cursor-pointer overflow-hidden rounded-2xl border border-white/10 bg-[#101F32] transition-transform hover:-translate-y-0.5 hover:border-[#22D3EE]/50"
          >
            <div className="aspect-video w-full overflow-hidden bg-[#070D1F]">
              <img
                src={g.imageUrl}
                alt={g.title}
                className="h-full w-full object-cover"
                loading="lazy"
              />
            </div>
            <div className="p-4">
              <h3 className="font-bold text-white">{g.title}</h3>
              {g.caption && (
                <p className="mt-1 line-clamp-2 text-xs text-[#CBD5E1]">{g.caption}</p>
              )}
              {g.hashtags && (
                <p className="mt-2 truncate text-[11px] text-[#22D3EE]">{g.hashtags}</p>
              )}
            </div>
          </div>
        ))}
      </div>

      {selected && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/80 p-4"
          onClick={() => setSelected(null)}
        >
          <div
            className="max-h-[90vh] w-full max-w-4xl overflow-y-auto rounded-2xl border border-white/15 bg-[#0D182B] p-5"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-center justify-between pb-3">
              <h3 className="text-lg font-bold text-white">{selected.title}</h3>
              <button
                onClick={() => setSelected(null)}
                className="rounded-lg border border-white/15 px-3 py-1 text-xs text-slate-300 hover:bg-white/10"
              >
                Close
              </button>
            </div>
            <img src={selected.imageUrl} alt={selected.title} className="w-full rounded-xl" />
            {(selected.post || selected.caption) && (
              <pre className="mt-3 whitespace-pre-wrap rounded-xl bg-[#070D1F] p-3 text-xs text-[#CBD5E1]">
                {selected.post || selected.caption}
              </pre>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
