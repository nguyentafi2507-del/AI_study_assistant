import { create } from "zustand";
import { DocumentListItem } from "@/types/document";

interface DocumentState {
  documents: DocumentListItem[];
  setDocuments: (docs: DocumentListItem[]) => void;
  addDocument: (doc: DocumentListItem) => void;
  removeDocument: (id: string) => void;
  updateDocument: (id: string, updates: Partial<DocumentListItem>) => void;
}

export const useDocumentStore = create<DocumentState>((set) => ({
  documents: [],
  setDocuments: (documents) => set({ documents }),
  addDocument: (doc) =>
    set((state) => ({ documents: [doc, ...state.documents] })),
  removeDocument: (id) =>
    set((state) => ({ documents: state.documents.filter((d) => d.id !== id) })),
  updateDocument: (id, updates) =>
    set((state) => ({
      documents: state.documents.map((d) =>
        d.id === id ? { ...d, ...updates } : d
      ),
    })),
}));
