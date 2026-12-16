import { beforeEach, describe, expect, it, vi } from "vitest";
import { useChat } from "../composables/useChat";

function makeSseResponse(chunks: string[], status = 200): Response {
  const encoder = new TextEncoder();
  const stream = new ReadableStream({
    start(controller) {
      for (const chunk of chunks) {
        controller.enqueue(encoder.encode(chunk));
      }
      controller.close();
    },
  });
  return new Response(stream, {
    status,
    headers: { "Content-Type": "text/event-stream" },
  });
}

describe("useChat", () => {
  beforeEach(() => {
    window.sessionStorage.clear();
    vi.restoreAllMocks();
  });

  it("streams SSE deltas, stores session ID, sources, and follow-up suggestion", async () => {
    const fetchMock = vi.fn().mockResolvedValueOnce(
      makeSseResponse([
        'event: start\ndata: {"session_id": "11111111-1111-1111-1111-111111111111"}\n\n',
        'event: delta\ndata: {"text": "Jailton Silva "}\n\n',
        'event: delta\ndata: {"text": "is a developer."}\n\n',
        'event: complete\ndata: {"session_id": "11111111-1111-1111-1111-111111111111", "suggested_question": "Ask about Python?", "sources": [{"content": "Python dev", "score": 0.9, "source": "context/resume-english.txt", "start_index": 0}]}\n\n',
      ])
    );
    vi.stubGlobal("fetch", fetchMock);

    const chat = useChat("");
    await chat.sendMessage("Who is Jailton Silva?");

    expect(chat.sessionId.value).toBe("11111111-1111-1111-1111-111111111111");
    expect(chat.messages.value).toHaveLength(2);
    expect(chat.messages.value[1].content).toBe("Jailton Silva is a developer.");
    expect(chat.messages.value[1].sources).toHaveLength(1);
    expect(chat.suggestedQuestion.value).toBe("Ask about Python?");
    expect(chat.isStreaming.value).toBe(false);
  });

  it("submits suggestion with the active session ID and resets on startNewChat", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(
        makeSseResponse([
          'event: start\ndata: {"session_id": "22222222-2222-2222-2222-222222222222"}\n\n',
          'event: delta\ndata: {"text": "First answer"}\n\n',
          'event: complete\ndata: {"session_id": "22222222-2222-2222-2222-222222222222", "suggested_question": "What about PostgreSQL?", "sources": []}\n\n',
        ])
      )
      .mockResolvedValueOnce(
        makeSseResponse([
          'event: start\ndata: {"session_id": "22222222-2222-2222-2222-222222222222"}\n\n',
          'event: delta\ndata: {"text": "Second answer"}\n\n',
          'event: complete\ndata: {"session_id": "22222222-2222-2222-2222-222222222222", "suggested_question": null, "sources": []}\n\n',
        ])
      );
    vi.stubGlobal("fetch", fetchMock);

    const chat = useChat("");
    await chat.sendMessage("Who is Jailton?");
    await chat.submitSuggestion("What about PostgreSQL?");

    const secondCallBody = JSON.parse(fetchMock.mock.calls[1][1].body as string);
    expect(secondCallBody.session_id).toBe("22222222-2222-2222-2222-222222222222");
    expect(secondCallBody.message).toBe("What about PostgreSQL?");

    chat.startNewChat();
    expect(chat.sessionId.value).toBeNull();
    expect(chat.messages.value).toHaveLength(0);
    expect(chat.suggestedQuestion.value).toBeNull();
  });

  it("clears expired session on HTTP 404 and exposes retryable error state", async () => {
    window.sessionStorage.setItem("professional_assistant_session_id", "expired-id");
    const fetchMock = vi.fn().mockResolvedValueOnce(
      new Response(JSON.stringify({ detail: "Expired", code: "session_expired" }), {
        status: 404,
        headers: { "Content-Type": "application/json" },
      })
    );
    vi.stubGlobal("fetch", fetchMock);

    const chat = useChat("");
    await chat.sendMessage("Still there?");

    expect(chat.sessionId.value).toBeNull();
    expect(chat.errorState.value?.code).toBe("session_expired");
    expect(chat.errorState.value?.retryQuestion).toBe("Still there?");
  });

  it("handles SSE error event cleanly", async () => {
    const fetchMock = vi.fn().mockResolvedValueOnce(
      makeSseResponse([
        'event: start\ndata: {"session_id": "33333333-3333-3333-3333-333333333333"}\n\n',
        'event: error\ndata: {"code": "chat_stream_error", "message": "Ollama failed"}\n\n',
      ])
    );
    vi.stubGlobal("fetch", fetchMock);

    const chat = useChat("");
    await chat.sendMessage("Tell me more");

    expect(chat.errorState.value?.message).toBe("Ollama failed");
    expect(chat.messages.value).toHaveLength(1);
  });
});
