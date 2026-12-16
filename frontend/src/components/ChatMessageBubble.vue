<script setup lang="ts">
import { computed, ref } from "vue";
import type { ChatMessage } from "../types/chat";

const props = defineProps<{
  message: ChatMessage;
}>();

const showSources = ref(false);

const sourceCount = computed(() => props.message.sources?.length ?? 0);

function formatSourceLabel(source: string | null): string {
  if (!source) return "Profile excerpt";
  const parts = source.split(/[\\/]/);
  return parts[parts.length - 1] || source;
}
</script>

<template>
  <article
    class="message-row"
    :class="message.role === 'user' ? 'message-row--user' : 'message-row--assistant'"
    :data-testid="`message-${message.role}`"
  >
    <div class="message-bubble">
      <div class="message-meta">
        <span class="message-role">
          {{ message.role === "user" ? "Recruiter" : "Jailton's Assistant" }}
        </span>
      </div>

      <p v-if="message.content" class="message-text">{{ message.content }}</p>
      <p v-else-if="message.isStreaming" class="message-loading" data-testid="streaming-indicator">
        Thinking<span class="typing-dots">...</span>
      </p>

      <span
        v-if="message.content && message.isStreaming"
        class="stream-cursor"
        aria-hidden="true"
      ></span>

      <div v-if="message.role === 'assistant' && sourceCount > 0" class="sources-block">
        <button
          type="button"
          class="sources-toggle"
          data-testid="sources-toggle"
          @click="showSources = !showSources"
        >
          {{ showSources ? "Hide" : "View" }} {{ sourceCount }}
          {{ sourceCount === 1 ? "source excerpt" : "source excerpts" }}
        </button>

        <ul v-if="showSources" class="sources-list" data-testid="sources-list">
          <li
            v-for="(excerpt, index) in message.sources"
            :key="`${message.id}-src-${index}`"
            class="source-item"
          >
            <div class="source-header">
              <span class="source-name">{{ formatSourceLabel(excerpt.source) }}</span>
              <span class="source-score">Relevance {{ Math.round(excerpt.score * 100) }}%</span>
            </div>
            <p class="source-content">{{ excerpt.content }}</p>
          </li>
        </ul>
      </div>
    </div>
  </article>
</template>
