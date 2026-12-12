<script setup>
import {computed,ref,watch} from 'vue'

const props = defineProps({s:Object, act:Function, busy:Boolean})
const final = computed(() => props.s.supergame)
const prompt = ref('')
const answer = ref('')
const betDrafts = ref([])
const leaders = computed(() => props.s.scores.flatMap((score, i) =>
  score === Math.max(...props.s.scores) ? [i] : []))

watch(() => final.value.stage, stage => {
  if (stage !== 'topic') return
  const theme = final.value.topics[final.value.remaining[0]]
  const preset = props.s.finals.find(card => card.theme === theme)
  prompt.value = preset?.prompt || ''
  answer.value = preset?.answer || ''
}, {immediate:true})
watch(() => final.value.bets.join(','), (_, previous) => {
  const prior = previous?.split(',')
  final.value.bets.forEach((value,i) => {
    if (!prior || String(value ?? '') !== prior[i]) betDrafts.value[i] = value ?? ''
  })
}, {immediate:true})

function saveBet(seat, form) {
  props.act('final_bet', {seat, session:final.value.session, bet:Number(new FormData(form).get('bet'))})
}
</script>

<template>
  <h2>Суперигра</h2>
  <button v-if="final.stage==='intro'" class="primary" :disabled="busy" @click="act('final_open')">Показать темы</button>
  <template v-else-if="final.stage==='topics'">
    <p class="hint">Исключает {{s.names[(5-final.remaining.length)%3]}}</p>
    <div class="final-controls">
      <button v-for="i in final.remaining" :key="i" :disabled="busy" @click="act('final_exclude',{topic:i})">
        Исключить «{{final.topics[i]}}»
      </button>
    </div>
  </template>
  <form v-else-if="final.stage==='topic'" class="final-controls" @submit.prevent="act('final_topic',{prompt,answer})">
    <p>{{final.topics[final.remaining[0]]}}</p>
    <label>Финальный вопрос<textarea v-model="prompt" required maxlength="2400" rows="3"/></label>
    <label>Ответ для ведущей<textarea v-model="answer" required maxlength="2400" rows="3"/></label>
    <button class="primary" :disabled="busy || !prompt.trim() || !answer.trim()">Раскрыть тему и открыть ставки</button>
  </form>
  <template v-else-if="final.stage==='bets'">
    <p class="hint">Председатели вводят ставки по своим ссылкам. При необходимости внесите их здесь.</p>
    <form v-for="(name,i) in s.names" :key="i" class="final-bet" @submit.prevent="saveBet(i,$event.currentTarget)">
      <label>{{name}}<input v-model.number="betDrafts[i]" name="bet" type="number" min="0"
        :max="Math.max(s.scores[i],0)" step="1" :disabled="final.bet_locked?.[i]" required></label>
      <button :disabled="busy || final.bet_locked?.[i]">{{final.bet_locked?.[i]?'Зафиксировано':'Записать ставку'}}</button>
    </form>
    <button class="primary" :disabled="busy || final.bets.includes(null)" @click="act('final_confirm')">Подтвердить ставки и показать вопрос</button>
  </template>
  <template v-else-if="final.stage==='question'">
    <div class="privateanswer"><small>Ответ для ведущей</small><p>{{final.answer}}</p></div>
    <div v-for="(name,i) in s.names" :key="i" class="final-controls">
      <p>{{name}} · ставка {{final.bets[i]}}</p>
      <div class="btns">
        <button v-for="correct in [true,false]" :key="String(correct)" :aria-pressed="final.correct[i]===correct"
          :class="{primary:final.correct[i]===correct}" :disabled="busy" @click="act('final_judge',{seat:i,correct})">
          {{correct?'Верно':'Неверно'}}
        </button>
      </div>
    </div>
    <button class="primary" :disabled="busy || final.correct.includes(null)" @click="act('final_reveal')">Показать ответ и итоговый счёт</button>
  </template>
  <template v-else>
    <p v-if="leaders.length>1" class="hint">Ничья. Определите победителя среди лидеров на площадке, затем выберите его здесь.</p>
    <button v-for="i in leaders" :key="i" class="primary" :disabled="busy" @click="act('final_win',{seat:i})">
      Объявить победителя · {{s.names[i]}}
    </button>
  </template>
</template>
