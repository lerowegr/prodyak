<script setup>
import {ref,computed,watch,nextTick} from 'vue'
import GameView from './GameView.vue'
import FinalControls from './FinalControls.vue'
import ModifierControls from './ModifierControls.vue'
import {trackName} from './track.js'
const p=defineProps({s:Object,act:Function,busy:Boolean})
const selected=ref(null), viewRound=ref(p.s.round), prompt=ref(''), answer=ref('')
const tab=ref('game'), deltas=ref([0,0,0]), names=ref([...p.s.names]), copied=ref('')
const extra=ref({theme:'Суперигра',prompt:'',answer:'',value:100}), tie=ref(false)
const panelEl=ref(null), boardEl=ref(null)
const canShare=typeof navigator!=='undefined' && typeof navigator.share==='function'
const narrow=()=>window.matchMedia('(max-width: 850px)').matches
const rounds=computed(()=>[...new Set(p.s.questions.map(q=>q.round))])
const active=computed(()=>p.s.questions.find(q=>q.id===p.s.active))
const choice=computed(()=>p.s.questions.find(q=>q.id===selected.value))
const pregame=computed(()=>p.s.phase==='game_intro')
const editingBoard=computed(()=>pregame.value || p.s.phase==='board')
const complete=computed(()=>p.s.questions.filter(q=>q.round===p.s.round).every(q=>p.s.played.includes(q.id)))
const leaders=computed(()=>p.s.scores.filter(v=>v===Math.max(...p.s.scores)).length)
function pick(q){selected.value=q.id;prompt.value=q.prompt;answer.value=q.answer;if(narrow())nextTick(()=>panelEl.value?.scrollIntoView({behavior:'smooth',block:'start'}))}
function clear(){selected.value=null}
async function resetGame() {
  if (!window.confirm('Начать игру заново? Счёт обнулится, все вопросы снова откроются.')) return
  if (!window.confirm('Точно сбросить текущую игру?')) return
  if (await p.act('reset')) {
    clear()
    viewRound.value = p.s.round
    tab.value = 'game'
  }
}
watch(()=>p.s.round, r=>{viewRound.value=r;clear()})
watch(()=>p.s.phase, (phase, previous)=>{
  if (phase!=='board' || previous==='game_intro') {
    tab.value='game'
    clear()
  }
  if (phase==='board' && previous==='game_intro') viewRound.value=p.s.round
  if (phase==='board' && narrow()) nextTick(()=>boardEl.value?.scrollIntoView({behavior:'smooth',block:'start'}))
})
watch(()=>p.s.names.join('|'),()=>names.value=[...p.s.names])
const dirty=computed(()=>choice.value && (prompt.value!==choice.value.prompt || answer.value!==choice.value.answer))
const link=(i)=>location.origin+'/player/'+(i+1)+'#key='+p.s.seats[i]
async function copy(i){try {await navigator.clipboard.writeText(link(i));copied.value='Скопировано'}catch{copied.value='Выделите ссылку и скопируйте вручную'}}
async function share(i){if(!canShare)return copy(i);try{await navigator.share({title:'PRODяк · ваше место',text:'Личная ссылка игрока',url:link(i)});copied.value='Ссылка отправлена'}catch(e){if(e?.name!=='AbortError')copied.value='Не удалось поделиться'}}
async function save(){await p.act('edit',{id:selected.value,prompt:prompt.value,answer:answer.value})}
function eligible(i){return !p.s.attempted.includes(i) && (!active.value?.eligible || active.value.eligible.includes(i))}
function fillFinal(theme) {
  const preset = p.s.finals.find(card => card.theme === theme)
  if (!preset) return

  extra.value.prompt = preset.prompt || ''
  extra.value.answer = preset.answer || ''
}
</script>
<template>
<nav class="toolbar"><a href="/">← Студия</a><b>Пульт Ксюши</b><a href="/screen" target="_blank">Экран зала ↗</a></nav>
<div class="hostlayout" :class="{'has-choice':choice}">
  <div ref="boardEl" class="hostboard">
    <GameView :s="s" host video silent :selected="selected" :view-round="editingBoard?viewRound:s.round" @pick="q=>{tab='game';pick(q)}"/>
  </div>
  <aside ref="panelEl" class="panel">
    <div class="tabs"><button :class="{on:tab==='game'}" @click="tab='game'">Игра</button><button :class="{on:tab==='seats'}" @click="tab='seats'">Участники</button></div>
    <button v-if="pregame" class="primary game-start" :disabled="busy" @click="act('game_start')">Начать игру →</button>
    <template v-if="tab==='seats'">
      <h2>Игровые места</h2>
      <form v-for="(n,i) in names" :key="i" class="seatline" @submit.prevent="act('rename',{seat:i,name:names[i]})">
        <label>Игрок 0{{i+1}}<input v-model="names[i]" maxlength="64" required></label>
        <div class="btns"><button :disabled="busy || !editingBoard || names[i]===s.names[i]">Сохранить имя</button><button type="button" @click="copy(i)">Копировать ссылку</button><button v-if="canShare" type="button" @click="share(i)">Поделиться</button></div>
        <input :value="link(i)" readonly :aria-label="'Ссылка игрока '+(i+1)" @focus="$event.target.select()">
        <div class="btns"><label>Поправка к счёту<input type="number" v-model.number="deltas[i]" step="1"></label>
          <button type="button" :disabled="busy || !editingBoard || !deltas[i]" @click="act('adjust',{seat:i,delta:deltas[i]}).then(ok=>{if(ok)deltas[i]=0})">Применить поправку</button></div>
        <a :href="link(i)" target="_blank">Открыть место ↗</a>
      </form><p aria-live="polite">{{copied}}</p>
    </template>
    <FinalControls v-else-if="s.phase==='supergame'" :s="s" :act="act" :busy="busy"/>
    <ModifierControls v-else-if="s.phase==='modifier'" :key="s.active" :s="s" :act="act" :busy="busy"/>
    <template v-else-if="s.phase==='round_intro'">
      <h2>Раунд {{s.round}}</h2>
      <button class="primary" :disabled="busy" @click="act('round_open')">Открыть поле раунда</button>
    </template>
    <template v-else-if="editingBoard">
      <div class="panelhead"><h2>Карточки</h2><select aria-label="Раунд для просмотра" v-model="viewRound" @change="clear"><option v-for="r in rounds" :value="r">Раунд {{r}}</option></select></div>
      <template v-if="choice">
        <p class="eyebrow">{{choice.theme}} · {{choice.value}}</p>
        <img v-if="choice.image" class="preview" :src="'/media/'+choice.image" alt="Изображение карточки">
        <p v-if="choice.note" class="muted">{{choice.note}}</p>
        <label>Вопрос<textarea v-model="prompt" rows="3" maxlength="2400"/></label>
        <label>{{choice.play_question_clip ? 'Название трека' : 'Ответ для ведущей'}}
          <textarea v-model="answer" rows="3" maxlength="2400" :placeholder="choice.play_question_clip ? 'Исполнитель — название трека' : null"/>
        </label>
        <button v-if="dirty" class="primary inlinecardaction" :disabled="busy" @click="save">Сохранить карточку</button>
        <button v-else-if="!pregame" class="primary inlinecardaction" :disabled="busy || !choice.ready || choice.round!==s.round" @click="act('select',{id:choice.id})">Вывести вопрос в зал</button>
      </template>
      <p v-else class="hint">Выберите стоимость на поле, чтобы проверить карточку и вывести её в зал.</p>
      <p class="legend"><i/> Требует заполнения</p>
      <p v-if="s.chooser!==null" class="hint">Выбирает {{s.names[s.chooser]}}</p>
      <template v-if="!pregame && complete">
        <h2>Раунд завершён</h2>
        <button v-if="rounds.some(r=>r>s.round)" class="primary" :disabled="busy" @click="act('advance')">Следующий раунд →</button>
        <button v-else-if="s.finals.length===5 && !s.bonus" class="primary" :disabled="busy" @click="act('final_start')">Начать суперигру</button>
        <template v-else>
          <button :disabled="leaders!==1 || busy" class="primary" @click="act('finish')">Объявить победителя</button>
          <details><summary>Суперигра / вопрос при ничьей</summary>
            <label v-if="leaders>1"><input type="checkbox" v-model="tie"> Только лидеры</label>
            <label>Тема<input v-model="extra.theme" list="final-themes" @input="fillFinal($event.target.value)"><datalist id="final-themes"><option v-for="f in s.finals" :key="f.theme" :value="f.theme"/></datalist></label>
            <label>Вопрос<textarea v-model="extra.prompt"/></label><label>Ответ<textarea v-model="extra.answer"/></label>
            <label>Стоимость<input type="number" v-model.number="extra.value" min="1"></label>
            <button :disabled="busy || !extra.prompt || !extra.answer || (s.bonus && !tie)" @click="act('extra',{...extra,tie:leaders>1 && tie})">Открыть вопрос</button>
          </details>
        </template>
      </template>
    </template>
    <template v-else-if="active">
      <h2>Ведение вопроса</h2><p class="eyebrow">{{active.theme}} · {{active.value}}</p>
      <div class="privateanswer">
        <template v-if="active.play_question_clip">
          <small>Трек · только для ведущей</small>
          <p>{{trackName(active) || 'Название трека не указано'}}</p>
        </template>
        <template v-else>
          <small>Ответ для ведущей</small>
        <a v-if="active.clip" :href="'/clips/'+active.clip+'.mp4'" target="_blank" rel="noopener noreferrer">Открыть MP4 ↗</a>
        <a v-else-if="/^https?:\/\//i.test(active.answer)" :href="active.answer" target="_blank" rel="noopener noreferrer">Открыть видеоответ ↗</a>
          <p v-else>{{active.answer}}</p>
        </template>
      </div>
      <div v-if="!s.modifier && ['reading','open','speaking'].includes(s.phase)">
        <small>Кто первым нажал физическую кнопку?</small><div class="assign"><button v-for="(n,i) in s.names" :disabled="!eligible(i) || busy || s.speaker===i" @click="act('assign',{seat:i})">{{n}}</button></div>
      </div>
      <div v-if="s.phase==='speaking'" class="btns"><button class="primary" :disabled="busy" @click="act('correct')">Верно +{{active.value}}</button><button :disabled="busy" @click="act('wrong')">Неверно −{{active.value}}</button></div>
      <button v-if="['reading','open','judged'].includes(s.phase)" :disabled="busy" @click="act('reveal')">Показать ответ</button>
      <button v-if="s.phase==='reveal' && active.clip" :disabled="busy" @click="act('play')">{{s.playing?'Скрыть ролик':'Воспроизвести на экране'}}</button>
      <button v-if="s.motion" :disabled="busy" @click="act('replay')">Повторить показ</button>
      <button v-if="s.phase==='reveal'" class="primary" :disabled="busy" @click="act('close')">Вернуться на поле →</button>
      <button v-if="!s.modifier && !s.attempted.length && !active.extra && ['reading','open','speaking'].includes(s.phase)" :disabled="busy" @click="act('defer')">Отложить вопрос</button>
    </template>
    <h2 v-else>Игра завершена</h2>
    <div v-if="choice && (s.phase==='board' || (pregame && dirty))" class="mobilecardbar" aria-label="Действия с карточкой">
      <span>{{choice.theme}} · {{choice.value}}</span>
      <button v-if="dirty" class="primary" :disabled="busy" @click="save">Сохранить карточку</button>
      <button v-else class="primary" :disabled="busy || !choice.ready || choice.round!==s.round" @click="act('select',{id:choice.id})">Вывести вопрос в зал</button>
    </div>
    <footer><button :disabled="!s.undo || busy" @click="act('undo')">↶ Отменить действие</button><button :aria-pressed="s.motion" :disabled="busy" @click="act('motion')">Анимации · {{s.motion?'вкл':'выкл'}}</button><button class="reset-game" :disabled="busy" @click="resetGame">Сбросить игру</button></footer>
  </aside>
</div>
</template>
