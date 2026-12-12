<script setup>
import {ref,onMounted,watch} from 'vue'
import {useSession} from './session.js'
import Host from './Host.vue'
import GameView from './GameView.vue'
import Studio from './Studio.vue'
const path=location.pathname.replace(/\/$/,'') || '/', home=path==='/', host=path==='/host'
const player=path.startsWith('/player/'),studio=path.startsWith('/studio/')
const {state:s,error,online,busy,locked,login,act}=useSession(path)
const key=ref(''),seat=Number(path.split('/')[2])-1
const betDraft=ref('')
watch(() => s.value?.supergame?.session, () => {
  betDraft.value = s.value?.supergame?.own_bet ?? ''
})
async function fullscreen() {
  try {
    if (document.fullscreenElement) await document.exitFullscreen()
    else await document.documentElement.requestFullscreen()
  } catch {
    error.value = 'Полноэкранный режим недоступен. Используйте полноэкранный режим браузера.'
  }
}
function submitBet(form) {
  const bet = Number(new FormData(form).get('bet'))
  act('final_bet',{bet,session:s.value.supergame.session})
}
onMounted(()=>{if(studio)document.body.classList.add('transparent')})
</script>
<template>
<main v-if="home" class="landing">
  <header class="mast"><div class="identity"><img src="/brand/logo.webp" alt="PRODяк"><b>Игровая студия</b></div><a href="/screen">Экран зала <span>↗</span></a></header>
  <section class="cover">
    <div class="poster"><div class="poster-art" aria-hidden="true"><img class="poster-star" src="/brand/star.webp" alt=""><img class="poster-mic" src="/brand/mic.webp" alt=""></div>
      <img class="poster-logo" src="/brand/logo.webp" alt="PRODяк"><div class="poster-label">Своя игра</div></div>
    <div class="entrance"><p class="eyebrow">Три председателя × одна ведущая</p><h1>Игровая<br><em>студия</em></h1>
      <div class="entrylinks"><a class="entry" href="/host"><span><small>Управление игрой</small><strong>Пульт ведущей</strong></span><i>↗</i></a>
      <a class="entry" href="/screen"><span><small>Показ и запись</small><strong>Экран зала</strong></span><i>↗</i></a></div>
      <p class="muted">Участники входят по личным ссылкам из пульта ведущей.</p>
    </div>
  </section>
  <details class="production"><summary>Кадры для записи <span>＋</span></summary><div class="framegrid"><a v-for="(label,i) in ['Композиция 4 + игра','Кадр ведущей','Игрок 1','Игрок 2','Игрок 3','Общий план']" :href="'/studio/'+['mix','host','1','2','3','wide'][i]">{{label}} ↗</a></div></details>
</main>
<main v-else-if="locked" class="lockscreen"><form class="door" @submit.prevent="login(key)">
  <a href="/">← Игровая студия</a><img src="/brand/logo.webp" alt="PRODяк"><h1>{{host?'Пульт Ксюши':'Место игрока'}}</h1>
  <label>{{host?'Код ведущей':'Код места'}}<input v-model="key" type="password" autocomplete="current-password" required></label>
  <p v-if="player" class="muted">Откройте личную ссылку, которую выдала ведущая.</p>
  <p v-if="error" role="alert">{{error}}</p><button class="primary">Войти →</button></form></main>
<template v-else-if="s">
  <Host v-if="host" :s="s" :act="act" :busy="busy"/>
  <Studio v-else-if="studio" :s="s" :layout="path.split('/')[2]"/>
  <main v-else class="stage" :class="{participant:player, 'game-opening':s.phase==='game_intro'}"><GameView :s="s" video/>
    <button v-if="!player || s.phase==='game_intro'" class="fullscreen-button" @click="fullscreen" title="Полноэкранный режим" aria-label="Полноэкранный режим">⛶</button>
    <section v-if="player && s.phase!=='game_intro'" class="player-status"><div><small>Ваше место</small><b>{{s.names[seat]}}</b></div>
      <span v-if="s.supergame?.stage==='bets' && s.supergame.bet_locked" aria-live="polite">
        Ставка зафиксирована: {{s.supergame.own_bet}}
      </span>
      <form v-else-if="s.supergame?.stage==='bets'" class="final-bet" @submit.prevent="submitBet($event.currentTarget)">
        <label>Ваша ставка<input v-model.number="betDraft" name="bet" type="number" min="0" :max="Math.max(s.scores[seat],0)" step="1" required></label>
        <button class="primary" :disabled="busy">Отправить ставку</button>
        <small v-if="s.supergame.own_bet!==null" aria-live="polite">Принято: {{s.supergame.own_bet}}</small>
      </form>
      <span v-else-if="s.phase!=='supergame'">{{s.phase==='speaking' && s.speaker===seat?'Вы отвечаете':'Физическая кнопка на площадке'}}</span>
      <button class="fullscreen-button" @click="fullscreen" title="Полноэкранный режим" aria-label="Полноэкранный режим">⛶</button>
    </section>
  </main>
  <div v-if="!online" class="toast">Восстанавливаем связь…</div>
  <div v-else-if="error" class="toast" role="alert">{{error}} <button @click="error=''">Закрыть</button></div>
</template>
<div v-else class="loading" role="status">{{error || 'Подключение к игре…'}}</div>
</template>
