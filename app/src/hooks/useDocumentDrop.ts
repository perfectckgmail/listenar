import { getCurrentWebview } from '@tauri-apps/api/webview';
import { useEffect, useState } from 'react';
import { isDocumentPath } from '@/lib/constants/documents';
import { usePlatform } from '@/platform/PlatformContext';
import { router } from '@/router';
import { useDocumentDropStore } from '@/stores/documentDropStore';

/**
 * Open a document that was dropped on the app window.
 *
 * Dropping a file on the window is the shortest way to get a document into
 * the reader: the app switches to the document page and opens the file there.
 * The path is handed over through the store because the drop can happen on
 * any page, and the reader only exists on the document page.
 *
 * @returns True while a file is hovering over the window.
 */
export function useDocumentDrop(): { dragging: boolean } {
  const platform = usePlatform();
  const setPendingPath = useDocumentDropStore((state) => state.setPendingPath);
  const [dragging, setDragging] = useState(false);

  useEffect(() => {
    if (!platform.metadata.isTauri) return;

    let unlisten: (() => void) | undefined;
    let disposed = false;

    getCurrentWebview()
      .onDragDropEvent((event) => {
        const payload = event.payload;

        if (payload.type === 'enter') {
          setDragging(payload.paths.some(isDocumentPath));
          return;
        }
        if (payload.type === 'over') {
          return;
        }

        setDragging(false);
        if (payload.type !== 'drop') return;

        const path = payload.paths.find(isDocumentPath);
        if (!path) return;

        setPendingPath(path);
        void router.navigate({ to: '/documents' });
      })
      .then((stop) => {
        if (disposed) {
          stop();
          return;
        }
        unlisten = stop;
      })
      .catch(() => {
        // The webview does not deliver drag events on every platform; the
        // reader simply keeps working without them.
      });

    return () => {
      disposed = true;
      unlisten?.();
    };
  }, [platform.metadata.isTauri, setPendingPath]);

  return { dragging };
}
