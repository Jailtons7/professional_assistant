<script setup lang="ts">
defineProps<{
  question: string;
  disabled?: boolean;
}>();

const emit = defineEmits<{
  select: [question: string];
}>();
</script>

<template>
  <div class="suggestion-bar" data-testid="suggested-question-bar">
    <span class="suggestion-label">Suggested next question</span>
    <button
      type="button"
      class="suggestion-button"
      data-testid="suggested-question-button"
      :disabled="disabled"
      @click="emit('select', question)"
    >
      {{ question }}
    </button>
  </div>
</template>
