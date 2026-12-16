import { flushPromises, mount } from "@vue/test-utils";
import { beforeEach, describe, expect, it, vi } from "vitest";
import App from "../App.vue";

function makeSseResponse(chunks: string[]): Response {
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
    status: 200,
    headers: { "Content-Type": "text/event-stream" },
  });
}

describe("App.vue", () => {
  beforeEach(() => {
    window.sessionStorage.clear();
    vi.restoreAllMocks();
  });

  it("renders streamed answer, toggles sources, submits suggestion, and starts new chat", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith("/api/health")) {
        return new Response(
          JSON.stringify({ status: "ok", database: true, vector_store: true, ollama: true }),
          { status: 200, headers: { "Content-Type": "application/json" } }
        );
      }
      if (fetchMock.mock.calls.filter((c) => String(c[0]).endsWith("/api/chat")).length === 1) {
        return makeSseResponse([
          'event: start\ndata: {"session_id": "aaaa1111-1111-1111-1111-111111111111"}\n\n',
          'event: delta\ndata: {"text": "Jailton has over 7 years of experience."}\n\n',
          'event: complete\ndata: {"session_id": "aaaa1111-1111-1111-1111-111111111111", "suggested_question": "Ask about Docker?", "sources": [{"content": "Docker and Kubernetes", "score": 0.88, "source": "context/resume-english.txt", "start_index": 200}]}\n\n',
        ]);
      }
      return makeSseResponse([
        'event: start\ndata: {"session_id": "aaaa1111-1111-1111-1111-111111111111"}\n\n',
        'event: delta\ndata: {"text": "Yes, he works with Docker."}\n\n',
        'event: complete\ndata: {"session_id": "aaaa1111-1111-1111-1111-111111111111", "suggested_question": null, "sources": []}\n\n',
      ]);
    });
    vi.stubGlobal("fetch", fetchMock);

    const wrapper = mount(App);
    await flushPromises();

    const input = wrapper.get('[data-testid="chat-input"]');
    await input.setValue("Who is Jailton Silva?");
    await wrapper.get("form").trigger("submit");
    await flushPromises();

    expect(wrapper.text()).toContain("Jailton has over 7 years of experience.");
    await wrapper.get('[data-testid="sources-toggle"]').trigger("click");
    expect(wrapper.get('[data-testid="sources-list"]').text()).toContain("Docker and Kubernetes");

    await wrapper.get('[data-testid="suggested-question-button"]').trigger("click");
    await flushPromises();
    expect(wrapper.text()).toContain("Yes, he works with Docker.");

    await wrapper.get('[data-testid="new-chat-button"]').trigger("click");
    expect(wrapper.find('[data-testid="empty-state"]').exists()).toBe(true);
  });

  it("displays an error banner on network failure", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      if (String(input).endsWith("/api/health")) {
        return new Response(
          JSON.stringify({ status: "ok", database: true, vector_store: true, ollama: true }),
          { status: 200 }
        );
      }
      throw new Error("Network down");
    });
    vi.stubGlobal("fetch", fetchMock);

    const wrapper = mount(App);
    await flushPromises();

    await wrapper.get('[data-testid="chat-input"]').setValue("Who is Jailton?");
    await wrapper.get("form").trigger("submit");
    await flushPromises();

    expect(wrapper.find('[data-testid="error-banner"]').exists()).toBe(true);
    expect(wrapper.find('[data-testid="retry-button"]').exists()).toBe(true);
  });
});
