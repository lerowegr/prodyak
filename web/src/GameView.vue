<script setup>
import {computed, watch} from 'vue'
import {backupClip, clipUrl, preloadClips} from './clip-cache.js'
import {trackName} from './track.js'
import FinalBoard from './FinalBoard.vue'
import StageVideo from './StageVideo.vue'
const props = defineProps({s:Object, host:Boolean, broadcast:Boolean, video:Boolean, silent:Boolean, selected:String, viewRound:Number})
defineEmits(['pick'])
const round = computed(()=>props.viewRound || props.s.round)
const cards = computed(()=>props.s.questions.filter(q=>q.round===round.value))
const themes = computed(()=>[...new Set(cards.value.map(q=>q.theme))])
const board = computed(()=>themes.value.map(theme=>{
  const all=cards.value.filter(q=>q.theme===theme)
  return {theme, cards:all.map((q,col)=>({q,col})).filter(({q})=>!props.s.played.includes(q.id))}
}))
const done = computed(()=>cards.value.filter(q=>props.s.played.includes(q.id)).length)
const active = computed(()=>props.s.questions.find(q=>q.id===props.s.active))
const modifierTitle = computed(() => {
  const modifier = props.s.modifier
  return modifier?.kind === 'penalty' && !modifier.targets.length ? 'Модификатор' : modifier?.title
})
const finalIntro = computed(() => props.s.supergame?.stage === 'intro')
const gameIntro = computed(() => props.s.phase === 'game_intro')
const roundLabel = computed(() => {
  if (props.s.phase === 'supergame') return 'Суперигра'
  if (props.s.phase === 'finished') return 'Итоги'
  if (active.value?.extra || cards.value[0]?.id.startsWith('extra-')) return 'Дополнительная игра'
  return 'Раунд ' + String(round.value).padStart(2, '0')
})
const isUrl = v=>/^https?:\/\//i.test(v || '')
const clipId = computed(() => active.value?.clip)
const revealing = computed(() => props.s.phase === 'reveal')
const showingClip = computed(() => props.video && clipId.value &&
  (!revealing.value || props.s.playing))
const sourceStill = computed(() => !revealing.value && !active.value?.play_question_clip
  ? active.value?.image : null)
const autoplayClip = computed(() => revealing.value || !!active.value?.play_question_clip)
const preloadOrder = computed(() => {
  if (!props.video || (showingClip.value && autoplayClip.value)) return ''
  const clips = new Set([clipId.value, ...(props.s.clip_preloads || [])])
  return [...clips].filter(Boolean).join(',')
})
watch(preloadOrder, (order, _, cleanup) => {
  if (!order) return
  const request = new AbortController()
  cleanup(() => request.abort())
  preloadClips(order.split(','), request.signal)
}, {immediate:true})
const revealedTrack = computed(() => revealing.value ? trackName(active.value) : '')
const subtitle = computed(()=>{
  const s=props.s
  if (s.phase==='speaking') return 'Отвечает · '+s.names[s.speaker]
  if (s.phase==='judged') return 'Верно · '+s.names[s.speaker]
  if (s.phase==='reading' && s.attempted.length) return s.modifier ? 'Неверно' : 'Неверно · слово соперникам'
  return s.phase==='reveal' ? 'Правильный ответ' : ''
})
</script>
<template>
<section class="gameview" :class="{'no-motion':!s.motion,'final-intro':finalIntro}">
  <div v-if="gameIntro && !host" class="round-intro game-intro">
    <img src="/brand/logo.webp" alt="PRODяк">
    <h1>Своя игра</h1>
  </div>
  <div v-else-if="finalIntro" class="round-intro"><h1>Суперигра</h1></div>
  <template v-else>
  <div v-if="broadcast" class="broadcast-head">
    <h1>{{s.phase==='board'?'Игровое поле':s.phase==='finished'?'Итоги игры':s.phase==='round_intro'?'Следующий раунд':s.phase==='supergame'?'Финал':s.phase==='reveal'?'Ответ':'Вопрос'}}</h1>
    <div><small v-if="s.phase==='board'">{{done}} / {{cards.length}} сыграно</small>
      <span class="roundtag">{{roundLabel}}</span></div>
  </div>
  <div v-else class="game-head"><div class="identity"><img src="/brand/logo.webp" alt="PRODяк"><b>Своя игра</b></div><span class="roundtag">{{roundLabel}}</span></div>
  <div v-if="s.phase==='board' || gameIntro" class="boardview">
    <div v-if="!broadcast" class="boardtitle"><h1>Игровое поле</h1><div class="count"><b>{{done}} / {{cards.length}}</b><span>сыграно</span></div></div>
    <div class="matrix">
      <div v-for="(rowData,row) in board" :key="rowData.theme" class="themerow" :style="{'--row':row}">
        <h3>{{rowData.theme}}</h3>
        <div v-if="rowData.cards.length" class="tiles">
          <component :is="host?'button':'div'" v-for="entry in rowData.cards" :key="entry.q.id" class="tile"
            :class="['tile-v'+(entry.col%3), {chosen:selected===entry.q.id,draft:host&&!entry.q.ready}]"
            :style="{'--row':row,'--col':entry.col,'--slot':entry.col+1}"
            :aria-label="rowData.theme+' за '+entry.q.value" @click="host && $emit('pick',entry.q)">
            {{entry.q.value}}
          </component>
        </div>
      </div>
    </div>
  </div>
  <div v-else-if="s.phase==='round_intro'" class="round-intro"><h1>Раунд {{s.round}}</h1></div>
  <article v-else-if="s.phase==='modifier'" class="modifier-board"
    :key="s.active+'-'+s.modifier.targets.join(',')">
    <span v-if="modifierTitle!=='Модификатор'" class="modifier-tag">Модификатор</span>
    <h1>{{modifierTitle}}</h1>
    <p v-if="s.modifier.targets.length">{{s.modifier.targets.map(i=>s.names[i]).join(' ↔ ')}}</p>
  </article>
  <FinalBoard v-else-if="s.phase==='supergame'" :s="s"/>
  <div v-else-if="s.phase==='finished'" class="winner">
    <span class="roundtag">Победитель</span><h1>{{s.names[s.winner]}}</h1><strong>{{s.scores[s.winner]}} очков</strong>
  </div>
  <article v-else-if="active" :key="active.id+'-'+revealing+'-'+s.replay" class="question" :class="['phase-'+s.phase, {'has-clip':showingClip}]">
    <div class="questionmeta"><b>{{active.theme}}</b><span>{{active.value}} очков</span></div>
    <div v-if="showingClip" class="clipframe">
      <img v-if="sourceStill" class="clip" :src="'/media/'+sourceStill" alt="Кадр из задания">
      <StageVideo v-else :src="clipUrl(clipId)" :backup="backupClip(clipId)" :youtube="active.youtube"
        :poster="active.image ? '/media/'+active.image : null" :autoplay="autoplayClip" :sound="revealing && !silent"/>
    </div>
    <div v-else-if="s.phase==='reveal'" class="answerbody">
      <img v-if="active.answer_image || (!clipId && active.image)" class="answer-image"
        :src="'/media/'+(active.answer_image || active.image)" alt="Иллюстрация к ответу">
      <h2>{{revealedTrack || (clipId ? 'Видеоответ' : active.answer)}}</h2>
      <a v-if="host && clipId" :href="'/clips/'+clipId+'.mp4'" target="_blank" rel="noopener noreferrer">Открыть MP4 ↗</a>
      <a v-else-if="host && isUrl(active.answer)" :href="active.answer" target="_blank" rel="noopener noreferrer">Открыть ролик ↗</a>
    </div>
    <div v-else class="promptbody" :class="{illustrated:active.image}">
      <img v-if="active.image" :src="'/media/'+active.image" alt="Иллюстрация к вопросу">
      <h2 v-if="active.prompt && s.modifier?.kind!=='pass'" :class="{'long-question':active.prompt.length>320}">{{active.prompt}}</h2>
    </div>
    <div v-if="subtitle || (showingClip && revealedTrack)" class="signal" aria-live="polite">
      {{subtitle}}<strong v-if="showingClip && revealedTrack" class="track-title">{{revealedTrack}}</strong>
    </div>
  </article>
  <div v-if="!broadcast" class="scores">
    <div v-for="(name,i) in s.names" :key="i" class="score" :class="{speaking:s.speaker===i}">
      <small>Игрок 0{{i+1}}</small><b>{{name}}</b><strong :key="s.scores[i]">{{s.scores[i]}}</strong>
    </div>
  </div>
  </template>
</section>
</template>
