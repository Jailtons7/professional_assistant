<script setup lang="ts">
import { nextTick, onMounted, ref, watch } from "vue";
import ChatMessageBubble from "./components/ChatMessageBubble.vue";
import SuggestedQuestionChip from "./components/SuggestedQuestionChip.vue";
import { useChat } from "./composables/useChat";

const STARTER_PROMPTS = [
  "Who is Jailton Silva?",
  "What back-end technologies and databases does he work with?",
  "Quem é Jailton Silva?",
];

const {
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
} = useChat();

const draft = ref("");
const messagesContainer = ref<HTMLElement | null>(null);

async function scrollToBottom(): Promise<void> {
  await nextTick();
  if (messagesContainer.value) {
    messagesContainer.value.scrollTop = messagesContainer.value.scrollHeight;
  }
}

watch(
  () => [messages.value.length, messages.value[messages.value.length - 1]?.content],
  () => {
    void scrollToBottom();
  }
);

onMounted(() => {
  void checkHealth();
});

async function handleSubmit(): Promise<void> {
  const text = draft.value.trim();
  if (!text || isStreaming.value) {
    return;
  }
  draft.value = "";
  await sendMessage(text);
}

function handleKeydown(event: KeyboardEvent): void {
  if (event.key === "Enter" && !event.shiftKey) {
    event.preventDefault();
    void handleSubmit();
  }
}
</script>

<template>
  <div class="app-shell">
    <header class="app-header">
      <div class="brand-group">
        <div class="brand-badge" aria-hidden="true">JS</div>
        <div>
          <h1 class="brand-title">Jailton Silva — Career Assistant</h1>
          <p class="brand-subtitle">
            Ask about back-end engineering, architecture, and technical experience
          </p>
        </div>
      </div>

      <div class="header-actions">
        <span
          v-if="healthStatus"
          class="status-pill"
          :class="healthStatus.status === 'ok' ? 'status-pill--ok' : 'status-pill--degraded'"
          :title="
            healthStatus.status === 'ok'
              ? 'API, PostgreSQL, Chroma, and Ollama connected'
              : 'One or more local dependencies are unavailable'
          "
        >
          {{ healthStatus.status === "ok" ? "Ready" : "Degraded" }}
        </span>

        <button
          type="button"
          class="new-chat-button"
          data-testid="new-chat-button"
          @click="startNewChat"
        >
          New chat
        </button>
      </div>
    </header>

    <main ref="messagesContainer" class="chat-feed">
      <section v-if="messages.length === 0" class="empty-state" data-testid="empty-state">
        <h2>Explore Jailton's professional profile</h2>
        <p>
          Answers are grounded strictly in Jailton's resume with source excerpts and
          follow-up suggestions in English or Portuguese.
        </p>
        <div class="starter-grid">
          <button
            v-for="starter in STARTER_PROMPTS"
            :key="starter"
            type="button"
            class="starter-chip"
            :disabled="isStreaming"
            @click="sendMessage(starter)"
          >
            {{ starter }}
          </button>
        </div>
      </section>

      <div v-else class="messages-stack">
        <ChatMessageBubble
          v-for="message in messages"
          :key="message.id"
          :message="message"
        />
      </div>

      <SuggestedQuestionChip
        v-if="suggestedQuestion && !isStreaming"
        :question="suggestedQuestion"
        :disabled="isStreaming"
        @select="submitSuggestion"
      />

      <div
        v-if="errorState"
        class="error-banner"
        role="alert"
        data-testid="error-banner"
      >
        <div class="error-copy">
          <strong>Request could not be completed</strong>
          <span>{{ errorState.message }}</span>
        </div>
        <div class="error-actions">
          <button
            v-if="errorState.retryQuestion"
            type="button"
            class="retry-button"
            data-testid="retry-button"
            @click="retryLastQuestion"
          >
            Retry
          </button>
        </div>
      </div>
    </main>

    <footer class="composer-shell">
      <form class="composer-form" @submit.prevent="handleSubmit">
        <textarea
          v-model="draft"
          class="composer-input"
          data-testid="chat-input"
          rows="1"
          placeholder="Ask a question about Jailton's experience..."
          :disabled="isStreaming"
          @keydown="handleKeydown"
        ></textarea>
        <button
          type="submit"
          class="send-button"
          data-testid="send-button"
          :disabled="isStreaming || !draft.trim()"
        >
          {{ isStreaming ? "Streaming..." : "Send" }}
        </button>
      </form>
      <div class="composer-footer">
        <span v-if="sessionId" class="session-hint">Session: {{ sessionId.slice(0, 8) }}</span>
        <span v-else class="session-hint">New conversation</span>
        <span class="session-hint">24h temporary history</span>
      </div>
    </footer>
  </div>
</template>
