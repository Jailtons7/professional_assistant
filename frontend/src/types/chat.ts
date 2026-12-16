export interface SourceExcerpt {
  content: string;
  score: number;
  source: string | null;
  start_index: number | null;
}

export interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  sources?: SourceExcerpt[];
  isStreaming?: boolean;
}

export interface ChatErrorState {
  message: string;
  code: string;
  retryQuestion?: string;
}

export interface HealthStatus {
  status: "ok" | "degraded";
  database: boolean;
  vector_store: boolean;
  ollama: boolean;
}
