import { create } from 'zustand';

/** Coarse stage a running generation is in. */
export type GenerationStage = 'loading_model' | 'generating' | 'finalizing';

export interface GenerationProgress {
  /** Overall completion, 0-100. */
  percent: number;
  stage: GenerationStage;
  /** Chunks of the text already synthesized. */
  chunkIndex: number;
  /** Number of chunks the text was split into. */
  chunkTotal: number;
}

interface GenerationState {
  /** IDs of generations currently in progress */
  pendingGenerationIds: Set<string>;
  /** Whether any generation is in progress (derived from pendingGenerationIds) */
  isGenerating: boolean;
  /** Map of generationId → storyId for deferred story additions */
  pendingStoryAdds: Map<string, string>;
  /** Map of generationId → live progress, pushed over the status stream */
  progress: Map<string, GenerationProgress>;
  addPendingGeneration: (id: string) => void;
  removePendingGeneration: (id: string) => void;
  addPendingStoryAdd: (generationId: string, storyId: string) => void;
  removePendingStoryAdd: (generationId: string) => string | undefined;
  setProgress: (id: string, progress: GenerationProgress) => void;
  setActiveGenerationId: (id: string | null) => void;
  activeGenerationId: string | null;
}

export const useGenerationStore = create<GenerationState>((set, get) => ({
  pendingGenerationIds: new Set(),
  isGenerating: false,
  activeGenerationId: null,
  pendingStoryAdds: new Map(),
  progress: new Map(),

  addPendingGeneration: (id) =>
    set((state) => {
      const next = new Set(state.pendingGenerationIds);
      next.add(id);
      return { pendingGenerationIds: next, isGenerating: true };
    }),

  removePendingGeneration: (id) =>
    set((state) => {
      const next = new Set(state.pendingGenerationIds);
      next.delete(id);
      // The progress of a finished generation is dead weight — drop it with
      // the pending id so the map cannot grow without bound.
      const nextProgress = new Map(state.progress);
      nextProgress.delete(id);
      return { pendingGenerationIds: next, isGenerating: next.size > 0, progress: nextProgress };
    }),

  addPendingStoryAdd: (generationId, storyId) =>
    set((state) => {
      const next = new Map(state.pendingStoryAdds);
      next.set(generationId, storyId);
      return { pendingStoryAdds: next };
    }),

  removePendingStoryAdd: (generationId) => {
    const storyId = get().pendingStoryAdds.get(generationId);
    if (storyId) {
      set((state) => {
        const next = new Map(state.pendingStoryAdds);
        next.delete(generationId);
        return { pendingStoryAdds: next };
      });
    }
    return storyId;
  },

  setProgress: (id, progress) =>
    set((state) => {
      const next = new Map(state.progress);
      next.set(id, progress);
      return { progress: next };
    }),

  setActiveGenerationId: (id) => set({ activeGenerationId: id }),
}));
