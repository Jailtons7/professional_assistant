import { ref } from "vue";
import type {
  ChatErrorState,
  ChatMessage,
  HealthStatus,
  SourceExcerpt,
} from "../types/chat";

const SESSION_STORAGE_KEY = "professional_assistant_session_id";

function createMessageId(): string {
  if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") {
    return crypto.randomUUID();
  }
  return `msg-${Date.now()}-${Math.random().toString(36).slice(2, 9)}`;
}

function readStoredSessionId(): string | null {
  try {
    return window.sessionStorage.getItem(SESSION_STORAGE_KEY);
  } catch {
    return null;
  }
}

function writeStoredSessionId(sessionId: string | null): void {
  try {
    if (sessionId) {
      window.sessionStorage.setItem(SESSION_STORAGE_KEY, sessionId);
    } else {
      window.sessionStorage.removeItem(SESSION_STORAGE_KEY);
    }
  } catch {
    // Ignore storage unavailability in restricted contexts.
  }
}

export interface ParsedSseEvent {
  event: string;
  data: Record<string, unknown>;
}

export function parseSseBlock(rawBlock: string): ParsedSseEvent | null {
  const normalized = rawBlock.replace(/\r\n/g, "\n").trim();
  if (!normalized) {
    return null;
  }

  let eventName = "message";
  const dataLines: string[] = [];

  for (const line of normalized.split("\n")) {
    if (line.startsWith("event:")) {
      eventName = line.slice(6).trim();
    } else if (line.startsWith("data:")) {
      dataLines.push(line.slice(5).trimStart());
    }
  }

  if (dataLines.length === 0) {
    return null;
  }

  const joined = dataLines.join("\n");
  try {
    const parsed = JSON.parse(joined) as Record<string, unknown>;
    return { event: eventName, data: parsed };
  } catch {
    return null;
  }
}

export function useChat(apiBaseUrl = import.meta.env.VITE_API_BASE_URL ?? "") {
  const sessionId = ref<string | null>(readStoredSessionId());
  const messages = ref<ChatMessage[]>([]);
  const isStreaming = ref(false);
  const suggestedQuestion = ref<string | null>(null);
  const errorState = ref<ChatErrorState | null>(null);
  const healthStatus = ref<HealthStatus | null>(null);

  let activeAbortController: AbortController | null = null;

  function setSessionId(nextId: string | null): void {
    sessionId.value = nextId;
    writeStoredSessionId(nextId);
  }

  async function checkHealth(): Promise<void> {
    try {
      const response = await fetch(`${apiBaseUrl}/api/health`);
      const data = (await response.json()) as HealthStatus;
      healthStatus.value = data;
    } catch {
      healthStatus.value = {
        status: "degraded",
        database: false,
        vector_store: false,
        ollama: false,
      };
    }
  }

  function startNewChat(): void {
    if (activeAbortController) {
      activeAbortController.abort();
      activeAbortController = null;
    }
    isStreaming.value = false;
    setSessionId(null);
    messages.value = [];
    suggestedQuestion.value = null;
    errorState.value = null;
  }

  async function sendMessage(rawText: string): Promise<void> {
    const trimmed = rawText.trim();
    if (!trimmed || isStreaming.value) {
      return;
    }

    errorState.value = null;
    suggestedQuestion.value = null;

    const userMessage: ChatMessage = {
      id: createMessageId(),
      role: "user",
      content: trimmed,
    };
    const assistantMessageId = createMessageId();
    const assistantMessage: ChatMessage = {
      id: assistantMessageId,
      role: "assistant",
      content: "",
      sources: [],
      isStreaming: true,
    };

    messages.value = [...messages.value, userMessage, assistantMessage];
    isStreaming.value = true;
    activeAbortController = new AbortController();

    const updateAssistant = (updater: (msg: ChatMessage) => ChatMessage): void => {
      messages.value = messages.value.map((msg) =>
        msg.id === assistantMessageId ? updater(msg) : msg
      );
    };

    const removeEmptyAssistantPlaceholder = (): void => {
      messages.value = messages.value.filter(
        (msg) => !(msg.id === assistantMessageId && !msg.content.trim())
      );
    };

    try {
      const response = await fetch(`${apiBaseUrl}/api/chat`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Accept: "text/event-stream",
        },
        body: JSON.stringify({
          session_id: sessionId.value,
          message: trimmed,
        }),
        signal: activeAbortController.signal,
      });

      if (!response.ok) {
        let detail = "Unable to reach the assistant right now.";
        let code = `http_${response.status}`;
        try {
          const errJson = (await response.json()) as {
            detail?: string;
            code?: string;
          };
          if (errJson.detail) detail = errJson.detail;
          if (errJson.code) code = errJson.code;
        } catch {
          // Keep generic message when body is not JSON.
        }

        if (response.status === 404 || response.status === 410 || code === "session_expired") {
          setSessionId(null);
          detail =
            "Your previous session expired or is no longer available. Retry to start a fresh conversation.";
          code = "session_expired";
        }

        removeEmptyAssistantPlaceholder();
        errorState.value = {
          message: detail,
          code,
          retryQuestion: trimmed,
        };
        return;
      }

      if (!response.body) {
        throw new Error("Streaming response body is unavailable.");
      }

      const reader = response.body.getReader();
      const decoder = new TextDecoder("utf-8");
      let buffer = "";

      const handleEvent = (parsed: ParsedSseEvent): void => {
        if (parsed.event === "start") {
          const incomingId = parsed.data.session_id;
          if (typeof incomingId === "string" && incomingId) {
            setSessionId(incomingId);
          }
          return;
        }

        if (parsed.event === "delta") {
          const text = parsed.data.text;
          if (typeof text === "string" && text.length > 0) {
            updateAssistant((msg) => ({
              ...msg,
              content: msg.content + text,
            }));
          }
          return;
        }

        if (parsed.event === "complete") {
          const incomingId = parsed.data.session_id;
          if (typeof incomingId === "string" && incomingId) {
            setSessionId(incomingId);
          }
          const rawSources = Array.isArray(parsed.data.sources)
            ? (parsed.data.sources as SourceExcerpt[])
            : [];
          const suggestion =
            typeof parsed.data.suggested_question === "string"
              ? parsed.data.suggested_question
              : null;

          updateAssistant((msg) => ({
            ...msg,
            sources: rawSources,
            isStreaming: false,
          }));
          suggestedQuestion.value = suggestion;
          return;
        }

        if (parsed.event === "error") {
          const message =
            typeof parsed.data.message === "string"
              ? parsed.data.message
              : "An error occurred while generating the answer.";
          const code =
            typeof parsed.data.code === "string"
              ? parsed.data.code
              : "stream_error";
          removeEmptyAssistantPlaceholder();
          errorState.value = {
            message,
            code,
            retryQuestion: trimmed,
          };
        }
      };

      while (true) {
        const { value, done } = await reader.read();
        if (done) {
          break;
        }
        buffer += decoder.decode(value, { stream: true });
        buffer = buffer.replace(/\r\n/g, "\n");

        let boundary = buffer.indexOf("\n\n");
        while (boundary !== -1) {
          const block = buffer.slice(0, boundary);
          buffer = buffer.slice(boundary + 2);
          const parsed = parseSseBlock(block);
          if (parsed) {
            handleEvent(parsed);
          }
          boundary = buffer.indexOf("\n\n");
        }
      }

      const trailing = parseSseBlock(buffer);
      if (trailing) {
        handleEvent(trailing);
      }

      updateAssistant((msg) => ({
        ...msg,
        isStreaming: false,
      }));
    } catch (err) {
      if (err instanceof DOMException && err.name === "AbortError") {
        return;
      }
      removeEmptyAssistantPlaceholder();
      errorState.value = {
        message: "Connection lost while streaming the response. Please try again.",
        code: "network_error",
        retryQuestion: trimmed,
      };
    } finally {
      updateAssistant((msg) => ({ ...msg, isStreaming: false }));
      isStreaming.value = false;
      activeAbortController = null;
    }
  }

  async function submitSuggestion(question: string): Promise<void> {
    await sendMessage(question);
  }

  async function retryLastQuestion(): Promise<void> {
    const question = errorState.value?.retryQuestion;
    if (!question) {
      return;
    }
    // Drop the trailing user turn that failed so retrying does not duplicate it.
    const last = messages.value[messages.value.length - 1];
    if (last && last.role === "user" && last.content === question) {
      messages.value = messages.value.slice(0, -1);
    }
    await sendMessage(question);
  }

  return {
    sessionId,
    messages,
    isStreaming,
    suggestedQuestion,
    errorState,
    healthStatus,
    checkHealth,
    sendMessage,
    submitSuggestion,
    retryLastQuestion,
    startNewChat,
  };
}
