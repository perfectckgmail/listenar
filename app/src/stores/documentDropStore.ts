import { create } from 'zustand';

interface DocumentDropState {
  /**
   * The document that was dropped on the app and still has to be opened.
   *
   * The drop can land on any page, so the path is handed to the reader
   * through the store instead of through the component that received it.
   */
  pendingPath: string | null;
  setPendingPath: (path: string | null) => void;
}

export const useDocumentDropStore = create<DocumentDropState>()((set) => ({
  pendingPath: null,
  setPendingPath: (pendingPath) => set({ pendingPath }),
}));
