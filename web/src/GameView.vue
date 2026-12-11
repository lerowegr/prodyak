<script setup>
import {computed,ref,watch} from 'vue'
const props = defineProps({s:Object, host:Boolean, broadcast:Boolean, video:Boolean, selected:String, viewRound:Number})
defineEmits(['pick'])
const round = computed(()=>props.viewRound || props.s.round)
const cards = computed(()=>props.s.questions.filter(q=>q.round===round.value))
const themes = computed(()=>[...new Set(cards.value.map(q=>q.theme))])
const board = computed(()=>themes.value.map(theme=>{
  const all=cards.value.filter(q=>q.theme===theme)
  return {theme, cards:all.map((q,col)=>({q,col})).filter(({q})=>!props.s.played.includes(q.id))}
}).filter(row=>row.cards.length))
const done = computed(()=>cards.value.filter(q=>props.s.played.includes(q.id)).length)
const active = computed(()=>props.s.questions.find(q=>q.id===props.s.active))
const isUrl = v=>/^https?:\/\//i.test(v || '')
const localVideo = ref(true)
watch(()=>[active.value?.id, props.s.replay],()=>{localVideo.value=true})
const clipId=computed(()=>{
  if (active.value?.clip) return active.value.clip
  if (!isUrl(active.value?.answer)) return ''
  let u
  try { u=new URL(active.value.answer) } catch { return '' }
  const id=u.hostname==='youtu.be'?u.pathname.slice(1):['www.youtube.com','youtube.com'].includes(u.hostname)?u.searchParams.get('v'):''
  return /^[a-zA-Z0-9_-]{11}$/.test(id || '') ? id : ''
})
const portrait=computed(()=>Boolean(active.value?.vertical))
const clipEmbed=computed(()=>'https://www.youtube-nocookie.com/embed/'+clipId.value+'?autoplay=1&playsinline=1')
const clipQuestionEmbed=computed(()=>clipEmbed.value+'&mute=1&loop=1&playlist='+clipId.value+'&controls=0')
const subtitle = computed(()=>{
  const s=props.s
  if (s.phase==='speaking') return 'Отвечает · '+s.names[s.speaker]
  if (s.phase==='judged') return 'Верно · '+s.names[s.speaker]
  return {reading: s.attempted.length ? 'Неверно · слово соперникам' : 'Ведущая читает вопрос',open:'Можно отвечать',reveal:'Правильный ответ'}[s.phase]
})
</script>
<template>
<section class="gameview" :class="{'no-motion':!s.motion}">
  <div v-if="broadcast" class="broadcast-head">
    <h1>{{s.phase==='board'?'Игровое поле':s.phase==='finished'?'Итоги игры':s.phase==='reveal'?'Ответ':'Вопрос'}}</h1>
    <div><small v-if="s.phase==='board'">{{done}} / {{cards.length}} сыграно</small>
      <span class="roundtag">{{cards[0]?.id.startsWith('extra-')?'Дополнительная игра':'Раунд '+String(round).padStart(2,'0')}}</span></div>
  </div>
  <div v-else class="game-head"><div class="identity"><img src="/brand/logo.webp" alt="PRODяк"><b>Своя игра</b></div><span class="roundtag">{{ active?.extra || cards[0]?.id.startsWith('extra-') ? 'Дополнительная игра' : 'Раунд '+String(round).padStart(2,'0') }}</span></div>
  <div v-if="s.phase==='board'" class="boardview">
    <div v-if="!broadcast" class="boardtitle"><h1>Игровое поле</h1><div class="count"><b>{{done}} / {{cards.length}}</b><span>сыграно</span></div></div>
    <div class="matrix">
      <div v-for="(rowData,row) in board" :key="rowData.theme" class="themerow" :style="{'--row':row}">
        <h3>{{rowData.theme}}</h3>
        <component :is="host?'button':'div'" v-for="entry in rowData.cards" :key="entry.q.id" class="tile"
          :class="['tile-v'+(entry.col%3), {chosen:selected===entry.q.id,draft:host&&!entry.q.ready}]"
          :style="{gridColumn:entry.col+2,'--row':row,'--col':entry.col}"
          :aria-label="rowData.theme+' за '+entry.q.value" @click="host && $emit('pick',entry.q)">
          {{entry.q.value}}
        </component>
      </div>
    </div>
  </div>
  <div v-else-if="s.phase==='finished'" class="winner"><span class="roundtag">Победитель</span><h1>{{s.names[s.winner]}}</h1><strong>{{s.scores[s.winner]}} очков</strong></div>
  <article v-else-if="active" :key="active.id+'-'+(s.phase==='reveal')+'-'+s.replay" class="question" :class="'phase-'+s.phase">
    <div class="questionmeta"><b>{{active.theme}}</b><span>{{active.value}} очков</span></div>
    <div v-if="s.phase==='reveal'" class="answerbody"><small>Правильный ответ</small>
      <template v-if="video && s.playing && clipId">
        <video v-if="localVideo" :class="['clip',{portrait}]" :src="'/clips/'+clipId+'.mp4'" autoplay controls playsinline @error="localVideo=false"/>
        <iframe v-else :class="['clip',{portrait}]" :src="clipEmbed" title="Видеоответ" allow="autoplay; encrypted-media" allowfullscreen/>
      </template>
      <h2 v-else>{{isUrl(active.answer)?'Видеоответ':active.answer}}</h2>
      <a v-if="host && isUrl(active.answer)" :href="active.answer" target="_blank" rel="noopener noreferrer">Открыть ролик ↗</a>
    </div>
    <div v-else class="promptbody" :class="{illustrated:active.image && !(video && clipId),clipquestion:video && clipId}">
      <template v-if="video && clipId">
        <video v-if="localVideo" :class="['clip','question-clip',{portrait}]" :src="'/clips/'+clipId+'.mp4'"
          :poster="active.image ? '/media/'+active.image : null" autoplay muted loop playsinline
          @error="localVideo=false"/>
        <iframe v-else :class="['clip','question-clip',{portrait}]" :src="clipQuestionEmbed" title="Видеовопрос"
          allow="autoplay; encrypted-media" allowfullscreen/>
      </template>
      <img v-if="active.image && !(video && clipId)" :src="'/media/'+active.image" alt="Иллюстрация к вопросу">
      <h2 v-if="active.prompt">{{active.prompt}}</h2>
    </div>
    <div class="signal" aria-live="polite">{{subtitle}}</div>
  </article>
  <div v-if="!broadcast" class="scores">
    <div v-for="(name,i) in s.names" :key="i" class="score" :class="{speaking:s.speaker===i}">
      <small>Игрок 0{{i+1}}</small><b>{{name}}</b><strong :key="s.scores[i]">{{s.scores[i]}}</strong>
    </div>
  </div>
</section>
</template>
