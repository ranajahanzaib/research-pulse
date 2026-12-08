import { create } from "zustand";

export const workspaceViews = ["map", "trends", "field-mix", "growth", "papers", "openalex", "concepts", "citations", "interdisciplinarity", "comparison"] as const;
export type WorkspaceView = (typeof workspaceViews)[number];
export function isWorkspaceView(value: string | null): value is WorkspaceView {
  return workspaceViews.some((view) => view === value);
}

type AtlasState = {
  selectedTopicId: string | null;
  activeFields: string[];
  view: WorkspaceView;
  query: string;
  selectTopic: (id: string | null) => void;
  toggleField: (field: string) => void;
  setActiveFields: (fields: string[]) => void;
  setView: (view: AtlasState["view"]) => void;
  setQuery: (query: string) => void;
};
export const useAtlasStore = create<AtlasState>((set) => ({
  selectedTopicId: null,
  activeFields: [],
  view: "map",
  query: "",
  selectTopic: (selectedTopicId) => set({ selectedTopicId }),
  toggleField: (field) =>
    set((state) => ({
      activeFields: state.activeFields.includes(field)
        ? state.activeFields.filter((item) => item !== field)
        : [...state.activeFields, field],
    })),
  setActiveFields: (activeFields) => set({ activeFields }),
  setView: (view) => set({ view }),
  setQuery: (query) => set({ query }),
}));

if (typeof window !== "undefined") {
  (window as unknown as { __atlasStore: typeof useAtlasStore }).__atlasStore =
    useAtlasStore;
}
