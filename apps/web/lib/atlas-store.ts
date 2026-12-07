import { create } from "zustand";

type AtlasState = {
  selectedTopicId: string | null;
  activeFields: string[];
  view: "map" | "trends" | "field-mix" | "growth" | "papers" | "openalex" | "concepts" | "citations";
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
