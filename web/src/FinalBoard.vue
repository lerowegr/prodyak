<script setup>
import {computed} from 'vue'

const props = defineProps({s:Object})
const final = computed(() => props.s.supergame)
const theme = computed(() => final.value.theme || final.value.topics?.[final.value.remaining?.[0]])
</script>

<template>
  <article :key="final.stage" class="final-board">
    <template v-if="final.stage==='topics'">
      <h2>Исключение тем</h2>
      <p class="signal" aria-live="polite">Исключает {{s.names[final.turn ?? (5-final.remaining.length)%3]}}</p>
      <ul class="final-topics">
        <li v-for="(topic,i) in final.topics" :key="topic" :class="{excluded:!final.remaining.includes(i)}">
          {{topic}} <small v-if="!final.remaining.includes(i)">Исключена</small>
        </li>
      </ul>
    </template>
    <h2 v-else-if="final.stage==='topic'">Осталась одна тема</h2>
    <template v-else>
      <p class="signal">{{theme}}</p>
      <h2 v-if="final.stage==='bets'">Сделайте ставки</h2>
      <h2 v-else-if="final.stage==='question'">{{final.prompt}}</h2>
      <div v-else class="answerbody">
        <small>Правильный ответ</small>
        <h2>{{final.answer}}</h2>
        <img v-if="final.answer_image" class="answer-image" :src="'/media/'+final.answer_image" alt="Иллюстрация к ответу">
      </div>
    </template>
  </article>
</template>
